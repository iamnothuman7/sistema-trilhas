"""Authoritative, atomic reconciliation shared by checkout, webhooks and recovery."""
import base64
import hashlib
import io
import re
import uuid
from collections import defaultdict
from decimal import Decimal, InvalidOperation

import qrcode
from django.db import transaction
from django.db.models import Q,Sum
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.debug import sensitive_variables

from apps.catalog.models import CapacityHold, CapacityResource, HoldStatus, Lot
from apps.checkout.models import Order, OrderStatus, ReceivableDue
from apps.events.models import LegalDocumentVersion
from apps.finance.models import FinancialEntry, FinancialEntryKind
from apps.registrations.models import (
    Registration, CommercialState, OperationalState, RegistrationCredential,
    Entitlement, EntitlementState, BenefitType,
)
from .gateway import MercadoPagoGateway, GatewayError
from .models import ChargeAttempt, ChargeState, PaymentAllocation, PaymentMethod, PaymentTransaction, Refund, RefundState, RefundChannel


class PaymentValidationError(Exception):
    """An authenticated provider resource does not match the local obligation."""


def money_cents(value):
    try:
        amount = Decimal(str(value)) * 100
        if not amount.is_finite() or amount < 0 or amount != amount.to_integral_value():
            raise ValueError
        return int(amount)
    except (InvalidOperation, TypeError, ValueError, OverflowError) as exc:
        raise PaymentValidationError("invalid_amount") from exc


def provider_datetime(value):
    try:
        parsed = parse_datetime(str(value))
    except (TypeError, ValueError):
        parsed = None
    if parsed is None or timezone.is_naive(parsed):
        raise PaymentValidationError("invalid_provider_date")
    return parsed


def _validate(payment, charge, gateway):
    order = charge.order
    payment_id = str(payment.get("id", ""))
    metadata = payment.get("metadata") or {}
    if not re.fullmatch(r"[0-9]{1,30}", payment_id) or not isinstance(metadata, dict):
        raise PaymentValidationError("invalid_resource")
    if payment.get("external_reference") != order.merchant_reference:
        raise PaymentValidationError("reference_mismatch")
    if str(metadata.get("order_id")) != str(order.id) or str(metadata.get("charge_attempt_id")) != str(charge.id):
        raise PaymentValidationError("origin_mismatch")
    if str(payment.get("collector_id", "")) != gateway.collector_id:
        raise PaymentValidationError("collector_mismatch")
    if payment.get("live_mode") is not (gateway.environment == "production"):
        raise PaymentValidationError("environment_mismatch")
    if ("environment" in metadata and metadata["environment"] != gateway.environment) or ("collector_id" in metadata and str(metadata["collector_id"]) != gateway.collector_id):
        raise PaymentValidationError("metadata_account_mismatch")
    if payment.get("currency_id") != order.currency or order.currency != "BRL":
        raise PaymentValidationError("currency_mismatch")
    amount = money_cents(payment.get("transaction_amount"))
    if amount != charge.amount_cents or amount != order.base_total_cents + charge.passed_fee_cents or not amount:
        raise PaymentValidationError("amount_mismatch")
    if charge.provider_payment_ref and charge.provider_payment_ref != payment_id:
        raise PaymentValidationError("payment_id_mismatch")
    if charge.payment_method == PaymentMethod.PIX and payment.get("payment_method_id") != "pix":
        raise PaymentValidationError("method_mismatch")
    if charge.payment_method == PaymentMethod.CREDIT_CARD and payment.get("payment_type_id") != "credit_card":
        raise PaymentValidationError("method_mismatch")
    return payment_id, amount, provider_datetime(payment.get("date_last_updated"))


def _ledger(order, payment_id, kind, amount, suffix, description):
    if amount:
        # Tarifa só vai para o caixa do sorteio quando o pedido é apenas de números do sorteio.
        raffle_id=order.lines.filter(raffle__isnull=False).values_list('raffle_id',flat=True).first() if order.is_raffle_purchase else None
        FinancialEntry.objects.create(event=order.event, order=order, raffle_id=raffle_id, kind=kind,
            amount_cents_signed=amount, source_reference=f"MP-{payment_id}-{suffix}"[:150], description=description)


def _ledger_split(order, payment_id, amount, suffix, description, refund=False):
    """Separa o valor por tipo de item (inscrição, extra, sorteio), na proporção de cada linha.

    A tarifa repassada ao comprador fica junto da maior parte (normalmente a inscrição).
    """
    parts = split_by_item(order, amount, refund=refund)
    if not parts:
        if amount:
            _ledger(order, payment_id, FinancialEntryKind.REEMBOLSO if refund else FinancialEntryKind.RECEITA_INSCRICAO, amount, suffix, description)
        return
    for kind, raffle_id, tag, value in parts:
        FinancialEntry.objects.create(event=order.event, order=order, raffle_id=raffle_id, kind=kind, amount_cents_signed=value,
            source_reference=(f"MP-{payment_id}-{suffix}" if tag == "" else f"MP-{payment_id}-{suffix}-{tag}")[:150], description=description)


def split_by_item(order, amount, *, refund=False):
    """Divide um valor (com sinal) entre inscrição, extras e cada sorteio: [(tipo, sorteio, sufixo, valor)].

    O sufixo fica vazio quando o pedido tem um único tipo de item.
    """
    if not amount:
        return []
    groups = {}
    for line in order.lines.all():
        if line.raffle_id:
            # Um grupo por sorteio (adulto/infantil); o código de referência leva o início do id para não repetir.
            key = (FinancialEntryKind.ESTORNO_SORTEIO if refund else FinancialEntryKind.RECEITA_SORTEIO, line.raffle_id,
                   "RAFFLE" if order.lines.filter(raffle__isnull=False).values("raffle_id").distinct().count() == 1 else f"RAFFLE-{str(line.raffle_id)[:8]}")
        elif line.addon_id:
            key = (FinancialEntryKind.REEMBOLSO if refund else FinancialEntryKind.RECEITA_ADICIONAL, None, "ADDON")
        else:
            key = (FinancialEntryKind.REEMBOLSO if refund else FinancialEntryKind.RECEITA_INSCRICAO, None, "REG")
        groups[key] = groups.get(key, 0) + line.net_cents
    base = sum(groups.values())
    if not groups or base <= 0:
        return []
    sign = -1 if amount < 0 else 1
    total = abs(amount)
    keys = sorted(groups, key=lambda k: groups[k], reverse=True)
    parts = {k: total * groups[k] // base if total <= base else groups[k] for k in keys}
    parts[keys[0]] += total - sum(parts.values())
    return [(kind, raffle_id, "" if len(keys) == 1 else tag, sign * parts[(kind, raffle_id, tag)])
            for (kind, raffle_id, tag) in keys if parts[(kind, raffle_id, tag)]]


def _holds_and_resources(order):
    holds = list(CapacityHold.objects.select_for_update().filter(order_id=order.id).order_by("resource_id", "pk"))
    resources = {item.pk: item for item in CapacityResource.objects.select_for_update().filter(
        pk__in={hold.resource_id for hold in holds}).order_by("pk")}
    return holds, resources


def _commit_capacity(order, approved_at):
    from apps.events.models import Event
    order.event=Event.objects.select_for_update().get(pk=order.event_id)
    if order.event.status in {"CANCELED", "ARCHIVED", "FINISHED"}:
        return False
    # Extra purchases and base cancellation share this lock. Take it before
    # inventory locks, matching reservation's Registration -> Resource order.
    linked_ids=set(order.lines.filter(Q(addon__isnull=False)|Q(raffle__isnull=False)).values_list('linked_registration_id',flat=True))
    if linked_ids:
        list(Registration.objects.select_for_update().filter(pk__in=linked_ids).order_by('pk').values_list('pk',flat=True))
    holds, resources = _holds_and_resources(order)
    if not holds or any(hold.status != HoldStatus.ACTIVE or approved_at > hold.expires_at for hold in holds):
        return False
    registration_lines = set(order.lines.filter(registration__isnull=False).values_list("pk", flat=True))
    # A configured size must have exactly one matching reservation. Do not
    # confirm an inscription whose stock hold was removed or reassigned.
    from apps.catalog.models import ProductVariant
    configured_sizes = {r.reference_id:r.pk for r in CapacityResource.objects.filter(event_id=order.event_id,type='SHIRT_SIZE')}
    for line in order.lines.filter(pk__in=registration_lines).select_related('registration'):
        variant_id = ProductVariant.objects.filter(product_id=line.product_id,kind='SHIRT_SIZE',code=line.registration.shirt_size).values_list('pk',flat=True).first()
        resource_id = configured_sizes.get(str(variant_id))
        shirt_holds = [h for h in holds if h.order_line_id==line.pk and resources[h.resource_id].type=='SHIRT_SIZE']
        if resource_id and (len(shirt_holds)!=1 or shirt_holds[0].resource_id!=resource_id or shirt_holds[0].quantity!=1):
            return False
    addon_lines = list(order.lines.filter(addon__isnull=False))
    raffle_lines = list(order.lines.filter(raffle__isnull=False))
    if raffle_lines:
        from apps.events.models_raffles import MotorcycleRaffle
        raffles = list(MotorcycleRaffle.objects.select_for_update().filter(pk__in=[line.raffle_id for line in raffle_lines]))
        if any(hasattr(raffle, "result") for raffle in raffles):
            return False
        registrations = {line.linked_registration_id for line in raffle_lines if line.linked_registration_id}
        if registrations:
            order_reg_ids = set(order.lines.filter(registration__isnull=False).values_list("registration__pk", flat=True))
            eligible = Registration.objects.filter(pk__in=registrations, event_id=order.event_id,
                commercial_state__in=[CommercialState.ACTIVE, CommercialState.RESERVED], archived_at__isnull=True).count()
            if eligible + len(registrations.intersection(order_reg_ids)) < len(registrations):
                return False
        raffle_holds = {hold.order_line_id: hold for hold in holds if resources[hold.resource_id].type == "RAFFLE_TOTAL"}
        if set(raffle_holds) != {line.pk for line in raffle_lines}:
            return False
        if any(raffle_holds[line.pk].quantity != line.quantity or resources[raffle_holds[line.pk].resource_id].reference_id != str(line.raffle_id) for line in raffle_lines):
            return False
    if addon_lines:
        registrations = {line.linked_registration_id for line in addon_lines if line.linked_registration_id}
        if registrations:
            order_reg_ids = set(order.lines.filter(registration__isnull=False).values_list("registration__pk", flat=True))
            eligible = Registration.objects.filter(pk__in=registrations, event_id=order.event_id,
                commercial_state__in=[CommercialState.ACTIVE, CommercialState.RESERVED], archived_at__isnull=True).count()
            if eligible + len(registrations.intersection(order_reg_ids)) < len(registrations):
                return False
        addon_holds = {hold.order_line_id: hold for hold in holds if resources[hold.resource_id].type == "ADDON_TOTAL"}
        if set(addon_holds) != {line.pk for line in addon_lines}:
            return False
        if any(addon_holds[line.pk].quantity != line.quantity or
            resources[addon_holds[line.pk].resource_id].reference_id != str(line.addon_id) for line in addon_lines):
            return False
    overall_holds = [hold for hold in holds if resources[hold.resource_id].type == "EVENT_OVERALL"]
    if {hold.order_line_id for hold in overall_holds} != registration_lines or sum(hold.quantity for hold in overall_holds) != len(registration_lines):
        return False
    lot_quantities = defaultdict(int)
    for line in order.lines.all():
        if line.lot_id:
            lot_quantities[line.lot_id] += line.quantity
    lots = {lot.pk: lot for lot in Lot.objects.select_for_update().filter(pk__in=lot_quantities).order_by("pk")}
    if any(lots[lot_id].current_sold + quantity > lots[lot_id].max_quantity for lot_id, quantity in lot_quantities.items()):
        return False
    required = defaultdict(int)
    for hold in holds:
        required[hold.resource_id] += hold.quantity
    for resource_id, quantity in required.items():
        resource = resources[resource_id]
        occupied=resource.confirmed_occupancy+quantity if resource.type in ('EVENT_OVERALL','LOT_TOTAL') else resource.reserved_count+resource.committed_count
        if resource.reserved_count < quantity or occupied > resource.capacity_total:
            return False
    for resource_id, quantity in required.items():
        resource = resources[resource_id]
        resource.reserved_count -= quantity
        resource.committed_count += quantity
        resource.save(update_fields=["reserved_count", "committed_count"])
    CapacityHold.objects.filter(pk__in=[hold.pk for hold in holds]).update(status=HoldStatus.COMMITTED)
    for lot_id, quantity in lot_quantities.items():
        lot = lots[lot_id]
        lot.current_sold += quantity
        lot.save(update_fields=["current_sold"])
    return True


def _release_capacity(order, *, include_committed=False, expired=False):
    from apps.events.models import Event
    Event.objects.select_for_update().get(pk=order.event_id)
    holds, resources = _holds_and_resources(order)
    released_committed = any(hold.status == HoldStatus.COMMITTED for hold in holds) and include_committed
    for hold in holds:
        resource = resources[hold.resource_id]
        if hold.status == HoldStatus.ACTIVE:
            resource.reserved_count = max(0, resource.reserved_count - hold.quantity)
        elif include_committed and hold.status in (HoldStatus.COMMITTED,HoldStatus.RETAINED):
            if hold.status==HoldStatus.RETAINED and not order.is_test:
                continue
            if resource.type=='SHIRT_SIZE' and not order.is_test and Entitlement.objects.filter(
                    registration__source_order_line_id=hold.order_line_id,benefit_type='CAMISETA',quantity_used__gt=0).exists():
                hold.status=HoldStatus.RETAINED
                hold.save(update_fields=['status'])
                continue
            resource.committed_count = max(0, resource.committed_count - hold.quantity)
        else:
            continue
        resource.save(update_fields=["reserved_count", "committed_count"])
        hold.status = HoldStatus.EXPIRED if expired else HoldStatus.RELEASED
        hold.save(update_fields=["status"])
    if released_committed:
        lot_quantities = defaultdict(int)
        for line in order.lines.all():
            if line.lot_id:
                lot_quantities[line.lot_id] += line.quantity
        for lot in Lot.objects.select_for_update().filter(pk__in=lot_quantities).order_by("pk"):
            lot.current_sold = max(0, lot.current_sold-lot_quantities[lot.pk])
            lot.save(update_fields=["current_sold"])
    if not include_committed:
        from apps.checkout.coupons import release_unpaid_coupon_usage
        release_unpaid_coupon_usage(order)


@transaction.atomic
def expire_order(order_id):
    order = Order.objects.select_for_update().get(pk=order_id)
    if order.is_expired():
        _release_capacity(order, expired=True)
        order.status = OrderStatus.EXPIRED
        order.save(update_fields=["status", "updated_at"])
        Registration.objects.filter(source_order_line__order=order, commercial_state=CommercialState.RESERVED).update(
            commercial_state=CommercialState.CANCELED, updated_at=timezone.now())
    return order


def expire_stale_orders(*, event_id=None, limit=100):
    """Release abandoned reservations, including orders that never created a charge."""
    orders = Order.objects.filter(status__in=[OrderStatus.RESERVED, OrderStatus.AWAITING_PAYMENT], expires_at__lt=timezone.now())
    if event_id:
        orders = orders.filter(event_id=event_id)
    count = 0
    for order_id in list(orders.order_by("expires_at").values_list("pk", flat=True)[:limit]):
        if expire_order(order_id).status == OrderStatus.EXPIRED:
            count += 1
    return count


def required_documents_for_registration(registration):
    """Latest published and effective version of each document kind for this event."""
    latest = {}
    now = timezone.now()
    for document in LegalDocumentVersion.objects.filter(event_id=registration.event_id,
            effective_at__lte=now, published_at__lte=now).order_by("kind", "-version_number"):
        latest.setdefault(document.kind, document)
    return list(latest.values())


@transaction.atomic
def activate_registration_if_eligible(registration):
    """Issue an admission credential after real personal acceptance; never accept terms here.

    Only Registration is locked, preserving Order -> Registration lock ordering when
    this helper is called by reconciliation or a participant's acceptance endpoint.
    """
    reg = Registration.objects.select_for_update(of=("self",)).select_related("source_order_line__order").get(
        pk=getattr(registration, "pk", registration))
    if reg.commercial_state != CommercialState.ACTIVE or reg.source_order_line.order.status != OrderStatus.PAID:
        return False
    required_documents = {document.pk for document in required_documents_for_registration(reg)}
    accepted = set(reg.terms_acceptances.filter(accepting_user__person_links__person_id=reg.person_id).values_list("document_version_id", flat=True))
    if not required_documents or not required_documents <= accepted:
        reg.operational_state = OperationalState.NOT_READY
        reg.save(update_fields=["operational_state", "updated_at"])
        return False
    credential = RegistrationCredential.objects.filter(registration=reg).first()
    if credential is not None and not credential.is_valid:
        # Personal acceptance cannot undo a staff revocation or renew an expired credential.
        reg.operational_state = OperationalState.NOT_READY
        reg.save(update_fields=["operational_state", "updated_at"])
        return False
    if reg.operational_state != OperationalState.CHECKED_IN:
        reg.operational_state = OperationalState.READY
        reg.save(update_fields=["operational_state", "updated_at"])
    if credential is None:
        token = uuid.uuid4().hex
        buffer = io.BytesIO()
        qrcode.make(token).save(buffer, format="PNG")
        values = {"raw_token": token, "token_digest": hashlib.sha256(token.encode()).hexdigest(),
                  "qr_code_image": base64.b64encode(buffer.getvalue()).decode("ascii"), "revoked_at": None,
                  "issued_at": timezone.now(), "version": 1}
        RegistrationCredential.objects.create(registration=reg, **values)
    return True


def _activate_registrations(order):
    from django.db.models import Max
    from apps.events.models import Event
    Event.objects.select_for_update().get(pk=order.event_id)
    next_number = (Registration.objects.filter(event_id=order.event_id).aggregate(n=Max("registration_number"))["n"] or 0) + 1
    # A conta do comprador nasce aqui (sem senha, com origem na compra) ANTES do vínculo por e-mail abaixo.
    # Se o vínculo criasse a conta primeiro, a compra não reconheceria a conta como sua e o comprador
    # ficaria sem o primeiro acesso (definir senha) e sem cair no editor do story.
    from apps.identity.onboarding import provision_buyer_account
    provision_buyer_account(order)
    # Payment never implies legal acceptance. The participant completes that separately.
    for reg in Registration.objects.select_for_update(of=("self",)).filter(source_order_line__order=order).select_related("source_order_line__product"):
        reg.commercial_state = CommercialState.ACTIVE
        reg.operational_state = OperationalState.NOT_READY
        if reg.registration_number is None:
            reg.registration_number = next_number
            next_number += 1
        reg.save(update_fields=["commercial_state", "operational_state", "registration_number", "updated_at"])
        product = reg.source_order_line.product
        benefits_snapshot = reg.source_order_line.item_snapshot_json
        benefits = [("ACESSO_PISTA", "Acesso ao evento")]
        if benefits_snapshot.get("includes_kit", product.includes_kit if product else False):
            benefits.append(("KIT", "Kit do participante"))
        if benefits_snapshot.get("includes_shirt", product.includes_shirt if product else False):
            benefits.append(("CAMISETA", f"Camiseta {reg.shirt_size}"))
        if benefits_snapshot.get("includes_meal", product.includes_meal if product else False):
            benefits.append(("REFEICAO", "Alimentação"))
        for kind, title in benefits:
            Entitlement.objects.get_or_create(registration=reg, benefit_type=kind,
                defaults={"title": title, "quantity_total": 1, "state": EntitlementState.AVAILABLE})

        # Aceite de termos inline na inscrição: cria o vínculo e aceites para emissão imediata da credencial
        from apps.identity.models import User, UserPersonLink
        from apps.registrations.models import TermsAcceptance
        p = reg.person
        user_email = (p.email or order.purchaser_email or (order.purchaser_user.email if order.purchaser_user_id else "")).strip().lower()
        if user_email:
            u, _ = User.objects.get_or_create(
                email=user_email,
                defaults={
                    "full_name": p.full_name or order.purchaser_name,
                    "phone": p.phone or order.purchaser_phone,
                    "is_active": True,
                }
            )
            UserPersonLink.objects.get_or_create(user=u, person=p, defaults={"method": "CHECKOUT_INLINE_TERMS"})
            for doc in required_documents_for_registration(reg):
                TermsAcceptance.objects.get_or_create(
                    registration=reg,
                    document_version=doc,
                    accepting_user=u,
                    defaults={
                        "evidence_hash": f"inline_checkout_{doc.pk}_{reg.pk}",
                        "ip_address": "127.0.0.1",
                        "user_agent": "Checkout Inline Acceptance",
                    }
                )

        activate_registration_if_eligible(reg)
        from apps.events.raffle_operations import issue_registration_ticket
        issue_registration_ticket(reg)

    # Entitlements para itens adicionais comprados junto ao pedido
    first_reg = Registration.objects.filter(source_order_line__order=order).first()
    for addon_line in order.lines.filter(addon__isnull=False).select_related("addon"):
        target_reg = None
        if addon_line.linked_registration_id:
            target_reg = Registration.objects.filter(pk=addon_line.linked_registration_id).first()
        if not target_reg:
            target_reg = first_reg
        if target_reg:
            label = f"{addon_line.addon.title}"
            if addon_line.intended_variant_code:
                label += f" ({addon_line.intended_variant_code})"
            Entitlement.objects.get_or_create(
                registration=target_reg,
                source_order_line=addon_line,
                benefit_type=BenefitType.ADICIONAL,
                defaults={
                    "title": label,
                    "quantity_total": addon_line.quantity,
                    "state": EntitlementState.AVAILABLE,
                }
            )


def _suspend_registrations(order, *, canceled=False):
    Entitlement.objects.filter(source_order_line__order=order).update(state=EntitlementState.REVOKED)
    registrations = Registration.objects.filter(source_order_line__order=order)
    from apps.events.models_raffles import RaffleTicket
    RaffleTicket.objects.filter(order_line__order=order).update(state='VOID')
    RaffleTicket.objects.filter(beneficiary_registration__in=registrations).update(state='VOID')
    RaffleTicket.objects.filter(registration__in=registrations).update(state='VOID')
    updates = {"operational_state": OperationalState.NOT_READY}
    if canceled:
        updates["commercial_state"] = CommercialState.CANCELED
    registrations.update(**updates)
    RegistrationCredential.objects.filter(registration__in=registrations, revoked_at__isnull=True).update(revoked_at=timezone.now())
    Entitlement.objects.filter(registration__in=registrations).update(state=EntitlementState.REVOKED)


@transaction.atomic
def reconcile_payment(payment, *, charge_id=None):
    """Only call with a response obtained through an authenticated MP API request."""
    metadata = payment.get("metadata") or {}
    try:
        attempt_id = uuid.UUID(str(charge_id or metadata.get("charge_attempt_id", "")))
        initial_charge = ChargeAttempt.objects.get(pk=attempt_id, provider="mercadopago")
    except (ValueError, TypeError, AttributeError, ChargeAttempt.DoesNotExist) as exc:
        raise PaymentValidationError("unknown_charge") from exc
    # All payments for one order serialize before touching transaction snapshots.
    order = Order.objects.select_for_update().select_related("event").get(pk=initial_charge.order_id)
    from apps.events.models import Event
    Event.objects.select_for_update().get(pk=order.event_id)
    charge = ChargeAttempt.objects.select_for_update().get(pk=attempt_id)
    charge.order = order
    from .gateway_config import charge_gateway
    gateway = charge_gateway(charge)
    gateway.require_configuration()
    payment_id, amount, updated_at = _validate(payment, charge, gateway)
    status = payment.get("status", "")
    if status not in {"approved", "pending", "in_process", "authorized", "rejected", "cancelled", "refunded", "charged_back", "in_mediation"}:
        raise PaymentValidationError("unknown_status")
    snapshot, created = PaymentTransaction.objects.select_for_update().get_or_create(
        provider_payment_id=payment_id, defaults={"charge_attempt": charge, "provider_status": status,
        "provider_updated_at": updated_at, "amount_cents": amount})
    if snapshot.charge_attempt_id != charge.pk:
        raise PaymentValidationError("payment_already_assigned")
    previously_received = bool(snapshot.posted_revenue_cents)
    if not created and updated_at < snapshot.provider_updated_at:
        return order
    # Terminal reversals and settled funds never regress to a pending/approved delivery.
    if snapshot.posted_refund_cents and status not in {"refunded", "charged_back", "approved"}:
        return order
    if snapshot.posted_revenue_cents and status in {"pending", "in_process", "authorized", "rejected", "cancelled"}:
        return order
    refund = money_cents(payment.get("transaction_amount_refunded", 0))
    if status in {"refunded", "charged_back"}:
        refund = amount
    if refund > amount or refund < snapshot.posted_refund_cents:
        raise PaymentValidationError("invalid_refund")
    settled = status in {"approved", "refunded", "charged_back"}
    if settled and not snapshot.posted_revenue_cents:
        _ledger_split(order, payment_id, amount, "REVENUE", "Pagamento confirmado pelo Mercado Pago")
        snapshot.posted_revenue_cents = amount
    fees = payment.get("fee_details")
    if settled and isinstance(fees, list):
        fee = sum(money_cents(item.get("amount", 0)) for item in fees if isinstance(item, dict) and item.get("fee_payer", "collector") == "collector")
        _ledger(order, payment_id, FinancialEntryKind.TAXA_MERCADO_PAGO, snapshot.posted_fee_cents - fee,
                f"FEE-{fee}-{updated_at.isoformat()}", "Tarifa real informada pelo Mercado Pago")
        snapshot.posted_fee_cents = fee
        if charge.fee_snapshot:
            from .models import FeeStatement
            FeeStatement.objects.update_or_create(provider_order_id=payment_id, fee_type='CHECKOUT_PASS_THROUGH', defaults={
                'expected_cents': charge.passed_fee_cents, 'actual_cents': fee, 'reconciled_at': timezone.now()})
    unknown_returns=list(order.refunds.filter(state=RefundState.MANUAL_COMPLETED,channel=RefundChannel.UNKNOWN).values_list('pk',flat=True))
    refund_channel_review=bool(refund>snapshot.posted_refund_cents and unknown_returns)
    if refund_channel_review:
        # The provider proves a refund, but does not prove whether an old manual
        # entry represents that same movement or an independent external return.
        # Preserve the existing ledger until an authorized person classifies it.
        from apps.core.utils import log_audit
        if charge.error_code!='REFUND_CHANNEL_REVIEW' or updated_at>snapshot.provider_updated_at:
            log_audit(event_id=order.event_id,action='REFUND_CHANNEL_REVIEW_REQUIRED',entity_type='Order',entity_id=order.pk,
                diff={'provider_payment_id':payment_id,'provider_refund_cents':refund,
                    'posted_provider_refund_cents':snapshot.posted_refund_cents,'unknown_refund_ids':[str(pk) for pk in unknown_returns]})
    if refund > snapshot.posted_refund_cents and not refund_channel_review:
        refund_delta = refund-snapshot.posted_refund_cents
        _ledger_split(order, payment_id, -(refund - snapshot.posted_refund_cents),
                f"REFUND-{refund}", "Devolução ou contestação confirmada pelo Mercado Pago", refund=True)
        snapshot.posted_refund_cents = refund
        Refund.objects.get_or_create(request_key=f"MP-{payment_id}-REFUND-{refund}", defaults={
            "order": order, "charge_attempt": charge, "amount_cents": refund_delta,
            "state": RefundState.SUCCEEDED, "channel":RefundChannel.MERCADO_PAGO, "provider_ref": payment_id,
            "reason_code": "CHARGEBACK" if status == "charged_back" else "PROVIDER_REFUND",
            "reason_notes": "Atualização autenticada do Mercado Pago; conferência por inscrição necessária para devolução parcial.",
            "completed_at": timezone.now()})

    charge.provider_payment_ref = payment_id
    charge.provider_order_id = str((payment.get("order") or {}).get("id") or payment_id)
    charge.error_code = ""
    charge.error_message = ""
    if status == "approved" and refund == 0:
        manually_refunded = order.refunds.filter(state=RefundState.MANUAL_COMPLETED).exists()
        if order.status != OrderStatus.REFUNDED and not manually_refunded and not order.is_test:
            Registration.objects.filter(source_order_line__order=order, archived_at__isnull=False).update(archived_at=None)
        charge.state = ChargeState.SUCCEEDED
        if manually_refunded and not snapshot.fulfilled_at and not previously_received:
            order.status=OrderStatus.PAID_NEEDS_REVIEW
            charge.error_code='FULFILLMENT_REVIEW'
            charge.error_message='Novo pagamento recebido em pedido já devolvido. Confira o recebimento antes de qualquer liberação.'
        if order.is_test:
            order.status=OrderStatus.PAID_NEEDS_REVIEW
            charge.error_code='TEST_PAYMENT_PRESERVED'
            charge.error_message='Recebimento real de teste preservado no caixa. Participação operacional desativada.'
        elif not snapshot.fulfilled_at and not manually_refunded:
            already_fulfilled = PaymentTransaction.objects.filter(charge_attempt__order=order, fulfilled_at__isnull=False).exclude(pk=snapshot.pk).exists()
            lines = list(order.lines.all())
            correct_lines = sum(line.net_cents for line in lines) + charge.passed_fee_cents == amount
            # Do not resurrect a canceled/transferred registration after its CPF was released.
            correct_lines = correct_lines and not Registration.objects.filter(source_order_line__order=order).exclude(
                commercial_state=CommercialState.RESERVED).exists()
            approved_at = provider_datetime(payment.get("date_approved"))
            if already_fulfilled or order.status not in {OrderStatus.RESERVED, OrderStatus.AWAITING_PAYMENT} or not correct_lines or not _commit_capacity(order, approved_at):
                order.status = OrderStatus.PAID_NEEDS_REVIEW
                charge.error_code = "FULFILLMENT_REVIEW"
                charge.error_message = "Pagamento recebido. A organização precisa conferir sua reserva antes de liberar a inscrição."
            else:
                order.status = OrderStatus.PAID
                order.total_cents, order.payment_fee_cents = amount, charge.passed_fee_cents
                order.save(update_fields=["status", "total_cents", "payment_fee_cents", "updated_at"])
                snapshot.fulfilled_at = timezone.now()
                for line in lines:
                    PaymentAllocation.objects.get_or_create(charge_attempt=charge, order_line=line, defaults={"amount_cents": line.net_cents})
                if charge.passed_fee_cents:
                    due = ReceivableDue.objects.filter(order=order, due_type='FULL').first()
                    PaymentAllocation.objects.get_or_create(charge_attempt=charge, order_line=None, receivable_due=due,
                        defaults={'amount_cents': charge.passed_fee_cents})
                ReceivableDue.objects.filter(order=order, due_type="FULL").update(allocated_paid_cents=amount, status="PAID")
                _activate_registrations(order)
                from apps.checkout.addons import activate_addons
                activate_addons(order)
                from apps.events.raffle_operations import activate_purchased_numbers
                activate_purchased_numbers(order)
                from apps.identity.onboarding import provision_buyer_account
                provision_buyer_account(order)
    elif refund:
        charge.state = ChargeState.CANCELED
        full = refund == amount
        other_fulfilled = PaymentTransaction.objects.filter(charge_attempt__order=order, fulfilled_at__isnull=False).exclude(pk=snapshot.pk).exists()
        if refund_channel_review:
            order.status=OrderStatus.PAID_NEEDS_REVIEW
            charge.error_code='REFUND_CHANNEL_REVIEW'
            charge.error_message='O Mercado Pago confirmou uma devolução. Confira o canal dos registros antigos no financeiro antes de conciliar outro valor. A credencial permanece bloqueada.'
            _suspend_registrations(order,canceled=full)
            if full:_release_capacity(order,include_committed=True)
            ReceivableDue.objects.filter(order=order,due_type='FULL').update(allocated_paid_cents=amount-refund,status='CANCELED' if full else 'PARTIAL')
        elif not snapshot.fulfilled_at and other_fulfilled:
            # Refunding an accidental duplicate must not revoke the original paid ticket.
            order.status = OrderStatus.PAID_NEEDS_REVIEW
        else:
            external_returned=order.refunds.filter(channel=RefundChannel.EXTERNAL,state=RefundState.MANUAL_COMPLETED).aggregate(n=Sum('amount_cents'))['n'] or 0
            commercially_refunded=refund+external_returned>=amount
            order.status = OrderStatus.REFUNDED if commercially_refunded else OrderStatus.PARTIALLY_REFUNDED
            _suspend_registrations(order, canceled=commercially_refunded)
            if commercially_refunded:
                _release_capacity(order, include_committed=True)
            ReceivableDue.objects.filter(order=order, due_type="FULL").update(allocated_paid_cents=max(0,amount-refund-external_returned), status="CANCELED" if commercially_refunded else "PARTIAL")
    elif status == "in_mediation":
        charge.state = ChargeState.UNKNOWN
        order.status = OrderStatus.PAID_NEEDS_REVIEW
        _suspend_registrations(order)
    elif status in {"rejected", "cancelled"}:
        charge.state = ChargeState.FAILED if status == "rejected" else ChargeState.CANCELED
        charge.error_message = "O pagamento não foi aprovado. Você pode tentar novamente enquanto a reserva estiver válida."
    else:
        charge.state = ChargeState.PENDING
        if order.status == OrderStatus.RESERVED:
            order.status = OrderStatus.AWAITING_PAYMENT
    if charge.payment_method == PaymentMethod.PIX:
        qr = (payment.get("point_of_interaction") or {}).get("transaction_data") or {}
        charge.pix_copy_paste = str(qr.get("qr_code") or "")
        charge.pix_qr_code = str(qr.get("qr_code_base64") or "")
    else:
        charge.card_last_four = str((payment.get("card") or {}).get("last_four_digits") or "")[:4]
        charge.card_brand = str(payment.get("payment_method_id") or "")[:30]
        charge.card_installments = int(payment.get("installments") or 1)
    if charge.state in {ChargeState.SUCCEEDED, ChargeState.FAILED, ChargeState.CANCELED}:
        charge.resolved_at = timezone.now()
    charge.save()
    order.save(update_fields=["status", "updated_at"])
    snapshot.provider_status = status
    snapshot.provider_updated_at = updated_at
    snapshot.save()
    return order


@sensitive_variables()
def submit_charge(charge, **card_data):
    from .gateway_config import charge_gateway
    gateway = charge_gateway(charge)
    try:
        payment = gateway.create_pix_payment(charge) if charge.payment_method == PaymentMethod.PIX else gateway.create_card_payment(charge, **card_data)
        return reconcile_payment(payment, charge_id=charge.id)
    except GatewayError as exc:
        # A timeout does not mean rejection. Keep this attempt blocked for recovery.
        ChargeAttempt.objects.filter(pk=charge.id, state=ChargeState.SENT).update(
            state=ChargeState.UNKNOWN if exc.uncertain else ChargeState.FAILED,
            error_code=exc.code, error_message=str(exc))
        raise
    except PaymentValidationError:
        ChargeAttempt.objects.filter(pk=charge.id, state=ChargeState.SENT).update(
            state=ChargeState.UNKNOWN, error_code="RECONCILIATION_REQUIRED",
            error_message="A organização está conferindo a confirmação do pagamento. Não pague novamente.")
        raise


def refresh_charge(charge):
    from .gateway_config import charge_gateway
    gateway = charge_gateway(charge)
    if charge.provider_payment_ref:
        return reconcile_payment(gateway.get_payment(charge.provider_payment_ref), charge_id=charge.id)
    results = gateway.find_payments(charge)
    for result in results:
        # Always obtain the complete, latest authenticated resource after search.
        reconcile_payment(gateway.get_payment(result["id"]), charge_id=charge.id)
    return Order.objects.get(pk=charge.order_id)
