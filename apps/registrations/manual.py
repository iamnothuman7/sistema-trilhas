"""Internal registration: real manual receipts, atomic capacity, personal consent later."""
from datetime import timedelta
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from apps.checkout.models import Order, OrderStatus, ReceivableDue
from apps.checkout.reservations import reserve_order
from apps.core.permissions import can_manage_event
from apps.core.utils import log_audit
from apps.events.models import Event
from apps.finance.models import FinancialEntry, FinancialEntryKind
from apps.identity.onboarding import provision_buyer_account
from apps.payments.models import ChargeState, ManualPaymentEvidence
from apps.payments.services import _commit_capacity, _activate_registrations
from .forms_manual import PAYMENT_METHODS
from .models import Registration, CommercialState, ManualRegistration


OPEN_STATES = ("reserved", "link")  # Guardam a vaga sem prazo.


def access_deadline(*, open_ended):
    """O link de uma reserva sem prazo acompanha o piloto por mais tempo; a equipe pode renovar na ficha."""
    return timezone.now() + timedelta(days=30 if open_ended else 7)


def can_receive_manually(order):
    """Reserva comum: só antes de qualquer cobrança. Sem prazo: também depois de cobranças recusadas ou canceladas."""
    if order.is_expired():
        return False
    if order.is_open_reservation:
        return not order.charge_attempts.exclude(state__in=[ChargeState.FAILED, ChargeState.CANCELED]).exists()
    return order.status == OrderStatus.RESERVED and not order.charge_attempts.exists()


@transaction.atomic
def confirm_manual_receipt(*, entry, actor, data, request=None):
    order = Order.objects.select_for_update().select_related("event").get(pk=entry.registration.source_order_line.order_id)
    if not can_manage_event(actor, order.event, "finance"):
        raise PermissionDenied
    if data.get("method") not in dict(PAYMENT_METHODS) or not data.get("received_confirmed") or not data.get("payment_notes"):
        raise ValidationError("Confirme a forma e a identificação do recebimento.")
    if data.get("amount") is None or data["amount"] * 100 != order.base_total_cents or order.base_total_cents <= 0:
        raise ValidationError(f"O recebimento deve corresponder ao valor integral do pedido: R$ {order.formatted_base_total}.")
    if order.status == OrderStatus.PAID and order.manual_evidences.exists():
        return order  # A repeated confirmation never posts revenue twice.
    receivable = can_receive_manually(order)
    if not receivable and order.charge_attempts.exists():
        raise ValidationError("Este pedido já iniciou uma cobrança no Mercado Pago. Acompanhe essa cobrança para evitar recebimento em duplicidade.")
    if not receivable:
        raise ValidationError("Esta reserva expirou ou não pode receber confirmação manual. Confira a situação e cadastre uma nova reserva, se necessário.")
    if Registration.objects.filter(source_order_line__order=order).exclude(commercial_state=CommercialState.RESERVED).exists():
        raise ValidationError("A inscrição foi alterada. Confira sua situação antes de confirmar o pagamento.")
    if not _commit_capacity(order, timezone.now()):
        raise ValidationError("Não foi possível confirmar a vaga. Nenhum recebimento foi registrado.")
    # A taxa de uma cobrança online cancelada não faz parte do recebimento direto.
    order.total_cents, order.payment_fee_cents, order.status = order.base_total_cents, 0, OrderStatus.PAID
    order.save(update_fields=["total_cents", "payment_fee_cents", "status", "updated_at"])
    evidence = ManualPaymentEvidence.objects.create(order=order, method=data["method"], amount_cents=order.total_cents,
        verified_by=actor, notes=data["payment_notes"])
    FinancialEntry.objects.create(event=order.event, order=order, kind=FinancialEntryKind.RECEITA_MANUAL,
        amount_cents_signed=order.total_cents, source_reference=f"MANUAL-{evidence.pk}", posted_by=actor,
        description=f"Inscrição manual — {dict(PAYMENT_METHODS)[data['method']]}")
    ReceivableDue.objects.filter(order=order, due_type="FULL").update(amount_cents=order.total_cents, allocated_paid_cents=order.total_cents, status="PAID")
    _activate_registrations(order)
    provision_buyer_account(order)
    log_audit(actor=actor, event_id=order.event_id, action="MANUAL_PAYMENT_CONFIRMED", entity_type="Order", entity_id=order.pk,
        diff={"method": data["method"], "amount_cents": order.total_cents}, reason=data["payment_notes"], request=request)
    return order


@transaction.atomic
def confirm_sponsor_registration(*, entry, actor, request=None):
    """Confirma a vaga do patrocinador: valor zerado, sem recebimento manual e sem lançamento no caixa."""
    order = Order.objects.select_for_update().select_related("event").get(pk=entry.registration.source_order_line.order_id)
    if not can_manage_event(actor, order.event, "finance"):
        raise PermissionDenied
    if not entry.sponsor_name or order.status != OrderStatus.RESERVED or order.charge_attempts.exists():
        raise ValidationError("Esta reserva não pode ser confirmada como inscrição de patrocinador.")
    if not _commit_capacity(order, timezone.now()):
        raise ValidationError("Não foi possível confirmar a vaga. Nenhuma inscrição foi criada.")
    # O valor cheio fica no histórico como desconto, do mesmo jeito do cupom que cobre tudo.
    for line in order.lines.all():
        line.allocated_discount_cents, line.net_cents = line.net_cents, 0
        line.save(update_fields=["allocated_discount_cents", "net_cents"])
    order.discount_cents, order.total_cents, order.status = order.gross_cents, 0, OrderStatus.PAID
    order.save(update_fields=["discount_cents", "total_cents", "status", "updated_at"])
    ReceivableDue.objects.filter(order=order, due_type="FULL").update(amount_cents=0, allocated_paid_cents=0, status="PAID")
    _activate_registrations(order)
    provision_buyer_account(order)
    log_audit(actor=actor, event_id=order.event_id, action="SPONSOR_REGISTRATION_CONFIRMED", entity_type="Order", entity_id=order.pk,
        diff={"sponsor": entry.sponsor_name, "waived_cents": order.discount_cents}, reason=entry.notes, request=request)
    return order


@transaction.atomic
def create_manual_registration(*, event, actor, data, request_key, request_hash, request=None):
    if not can_manage_event(actor, event, "registrations"):
        raise PermissionDenied
    event = Event.objects.select_for_update().get(pk=event.pk)
    existing = ManualRegistration.objects.filter(request_key=request_key).select_related("registration__source_order_line").first()
    if existing:
        if existing.created_by_id != actor.pk or existing.registration.event_id != event.pk or existing.request_hash != request_hash:
            raise ValidationError("Este formulário já foi utilizado com outros dados. Abra uma nova inscrição.")
        return existing
    lot = data["lot"]
    participant = {key: data[key] for key in ("name", "cpf", "email", "phone", "city", "state", "team", "shirt")}
    participant.update(product_id=str(lot.product_id), lot_id=str(lot.pk))
    participant["vehicle"] = data["vehicle"]
    order = reserve_order(event=event, participants=[participant], buyer={"name": data["name"], "email": data["email"],
        "phone": data["phone"], "document": data["cpf"]}, manual=True, open_ended=data["payment_state"] in OPEN_STATES)
    entry = ManualRegistration.objects.create(registration=Registration.objects.get(source_order_line__order=order),
        created_by=actor, request_key=request_key, request_hash=request_hash, notes=data["notes"], sponsor_name=data.get("sponsor_name", ""),
        access_expires_at=access_deadline(open_ended=data["payment_state"] in OPEN_STATES))
    if data["payment_state"] == "received":
        confirm_manual_receipt(entry=entry, actor=actor, data=data, request=request)
    elif data["payment_state"] == "sponsor":
        order = confirm_sponsor_registration(entry=entry, actor=actor, request=request)
    log_audit(actor=actor, event_id=event.pk, action="MANUAL_REGISTRATION_CREATED", entity_type="Registration", entity_id=entry.registration_id,
        diff={"order_id": str(order.pk), "payment_state": data["payment_state"], "price_cents": order.total_cents}, reason=data["notes"], request=request)
    return entry
