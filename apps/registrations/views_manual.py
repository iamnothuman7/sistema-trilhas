import hashlib
import json
import uuid
from functools import wraps
from urllib.parse import quote
from django.contrib import messages
from django.core import signing
from django.core.exceptions import ValidationError, PermissionDenied
from django.db import IntegrityError, OperationalError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST
from apps.checkout.models import OrderStatus
from apps.core.permissions import management_required, can_manage_event
from apps.core.utils import log_audit
from apps.payments.models import ChargeState
from apps.payments.services import expire_stale_orders
from .forms_manual import ManualRegistrationForm, PaymentReceiptForm, PAYMENT_METHODS
from .manual import access_deadline, can_receive_manually, create_manual_registration, confirm_manual_receipt
from .models import ManualRegistration, Registration

FORM_SALT = "manual-registration-form-v1"
ACCESS_SALT = "manual-registration-access-v1"
ACCESS_MAX_AGE = 60 * 24 * 3600  # Teto técnico: quem manda é a validade gravada na inscrição.
UNPAID = (OrderStatus.RESERVED, OrderStatus.AWAITING_PAYMENT)


def private_manual(view):
    @wraps(view)
    @never_cache
    def wrapper(request, *args, **kwargs):
        response = view(request, *args, **kwargs)
        # "no-referrer" faria o navegador enviar "Origin: null" e o Django recusar o botão (403).
        response["Referrer-Policy"] = "same-origin"
        return response
    return wrapper


def _payload_hash(post):
    return hashlib.sha256(json.dumps(sorted((k, post.getlist(k)) for k in post if k not in {"csrfmiddlewaretoken", "request_token", "next_step"}), ensure_ascii=False).encode()).hexdigest()


def _after_create(request, event, entry):
    """Vai para a foto com moldura quando pedido; a arte diz "piloto confirmado", então espera a confirmação."""
    if request.POST.get("next_step") == "photo":
        from apps.mediaframes.access import is_confirmed_pilot
        reg = Registration.objects.select_related("source_order_line__order", "source_order_line__product").get(pk=entry.registration_id)
        if is_confirmed_pilot(reg):
            return redirect("gestao:registration_art", event_id=event.pk, reg_id=reg.pk)
        messages.info(request, "A foto com a moldura fica disponível nesta ficha para pilotos com a inscrição confirmada.")
    detail = reverse("gestao:registration_detail", kwargs={"event_id": event.pk, "reg_id": entry.registration_id})
    return redirect(detail + ("#link-pagamento" if request.POST.get("payment_state") == "link" else ""))


@private_manual
@management_required
@require_http_methods(["GET", "POST"])
def manual_registration_create(request, event_id):
    event = request.management_event
    from apps.core.permissions import has_event_permission
    if not has_event_permission(request.user, event, "registrations", "create"):
        raise PermissionDenied("Sua conta não tem permissão para realizar inscrições manuais.")
    can_receive = can_manage_event(request.user, event, "finance")
    token = signing.dumps({"key": str(uuid.uuid4()), "event": str(event.pk), "actor": str(request.user.pk)}, salt=FORM_SALT)
    form = ManualRegistrationForm(request.POST if request.method == "POST" else None, event=event, can_receive=can_receive,
        initial={"request_token": token, "city": event.city, "state": event.state, "shirt": "M", "payment_state": "link"})
    if request.method == "POST":
        try:
            payload = signing.loads(request.POST.get("request_token", ""), salt=FORM_SALT, max_age=7200)
            if payload.get("actor") != str(request.user.pk) or payload.get("event") != str(event.pk):
                raise signing.BadSignature
            key = uuid.UUID(payload["key"])
        except (signing.BadSignature, ValueError, KeyError, TypeError, AttributeError):
            form.is_valid()
            form.add_error(None, "Este formulário expirou. Abra uma nova inscrição e tente novamente.")
        else:
            request_hash = _payload_hash(request.POST)
            existing = ManualRegistration.objects.filter(request_key=key, created_by=request.user, registration__event=event).first()
            if existing and existing.request_hash == request_hash:
                return _after_create(request, event, existing)
            if form.is_valid():
                try:
                    expire_stale_orders(event_id=event.pk)
                    entry = create_manual_registration(event=event, actor=request.user, data=form.cleaned_data,
                        request_key=key, request_hash=request_hash, request=request)
                except ValidationError as exc:
                    form.add_error(None, exc)
                except IntegrityError:
                    form.add_error(None, "O CPF já possui uma inscrição ou reserva, ou este formulário já foi enviado. Consulte a lista antes de tentar novamente.")
                except OperationalError:
                    form.add_error(None, "Outra operação está em andamento. Aguarde alguns segundos e tente novamente com este mesmo formulário.")
                else:
                    messages.success(request, "Inscrição de patrocinador confirmada. Nada foi cobrado nem lançado no caixa." if entry.sponsor_name
                        else "Link de pagamento pronto. Envie pelo WhatsApp ou copie o link abaixo." if form.cleaned_data["payment_state"] == "link"
                        else "Vaga reservada sem prazo. Quando o piloto pagar, abra a ficha e use “Confirmar valor recebido”." if form.cleaned_data["payment_state"] == "reserved"
                        else "Inscrição manual cadastrada. Confira a ficha e entregue o link de acesso ao responsável.")
                    return _after_create(request, event, entry)
    catalog = {}
    for lot in form.fields["lot"].queryset.prefetch_related("product__variants"):
        variants = [v for v in lot.product.variants.all() if v.kind == "SHIRT_SIZE"]
        sizes = [{"code": v.code, "label": v.label, "extra": v.extra_price_cents} for v in variants if v.active] if variants else [{"code": s, "label": s, "extra": 0} for s in ("P", "M", "G", "GG", "XG")]
        if not lot.product.includes_shirt:
            sizes = [{"code": "", "label": "Pacote sem camiseta", "extra": 0}]
        catalog[str(lot.pk)] = {"price": lot.price_cents, "sizes": sizes, "kid": lot.product.kind == "INFANTIL"}
    return render(request, "gestao/registrations/manual_form.html", {"event": event, "form": form, "can_receive": can_receive, "manual_catalog": catalog,
                  "sponsor_names": event.sponsors.order_by("name").values_list("name", flat=True).distinct() if can_receive else []},
                  status=400 if request.method == "POST" else 200)


def payment_message(reg, order, link):
    first_name = (reg.person.full_name.split() or ["piloto"])[0].capitalize()
    deadline = "" if order.is_open_reservation else f"\nA vaga fica guardada até {timezone.localtime(order.expires_at):%d/%m às %H:%M}."
    return (f"Olá, {first_name}! Sua vaga no {reg.event.title} está reservada.\n\nValor da inscrição: R$ {order.formatted_base_total}\n"
            f"Pague com Pix ou cartão neste link:\n{link}\n{deadline}\nDepois de pagar, baixe e guarde o seu comprovante.")


def manual_context(request, reg):
    entry = ManualRegistration.objects.select_related("created_by").filter(registration=reg).first()
    if entry is None:
        return {}
    order = reg.source_order_line.order
    # Enquanto não há pagamento, o link abre quantas vezes for preciso; depois, é de uso único.
    payable = order.status in UNPAID and not order.is_expired()
    link = ""
    if (payable or (order.status not in UNPAID and not entry.access_used_at)) and entry.access_expires_at > timezone.now():
        token = signing.dumps({"entry": entry.pk, "nonce": str(entry.access_nonce)}, salt=ACCESS_SALT)
        link = request.build_absolute_uri(reverse("checkout:manual_access", kwargs={"token": token}))
    whatsapp, charge_open = "", False
    if payable:
        from apps.events.validators import sponsor_whatsapp_url
        charge_open = order.charge_attempts.filter(state__in=[ChargeState.NEW, ChargeState.SENT, ChargeState.PENDING, ChargeState.UNKNOWN]).exists()
        contact = sponsor_whatsapp_url(reg.person.phone or order.purchaser_phone)
        if link and contact:
            whatsapp = f"{contact}?text={quote(payment_message(reg, order, link))}"
    evidences = list(order.manual_evidences.select_related("verified_by"))
    for evidence in evidences:
        evidence.method_label = dict(PAYMENT_METHODS).get(evidence.method, evidence.method)
    return {"manual_entry": entry, "manual_access_url": link, "manual_payable": payable, "manual_whatsapp_url": whatsapp, "manual_charge_open": charge_open,
        "manual_evidences": evidences,
        "can_confirm_manual": can_manage_event(request.user, reg.event, "finance") and can_receive_manually(order)}


@private_manual
@management_required
@require_http_methods(["GET", "POST"])
def manual_registration_payment(request, event_id, reg_id):
    entry = get_object_or_404(ManualRegistration.objects.select_related("registration__source_order_line__order"), registration_id=reg_id, registration__event_id=event_id)
    order = entry.registration.source_order_line.order
    return_url = reverse("gestao:registration_detail", kwargs={"event_id": event_id, "reg_id": reg_id}) if can_manage_event(request.user, request.management_event, "registrations") else reverse("gestao:finance", kwargs={"event_id": event_id})
    form = PaymentReceiptForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            confirm_manual_receipt(entry=entry, actor=request.user, data=form.cleaned_data, request=request)
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "Recebimento confirmado e lançado no financeiro. O participante ainda precisa aceitar os termos para liberar o QR Code.")
            return redirect(return_url)
    return render(request, "gestao/registrations/manual_payment.html", {"event": request.management_event, "reg": entry.registration, "order": order, "form": form, "return_url": return_url}, status=400 if request.method == "POST" else 200)


@private_manual
@management_required
@require_POST
def manual_registration_renew_link(request, event_id, reg_id):
    with transaction.atomic():
        entry = get_object_or_404(ManualRegistration.objects.select_for_update(), registration_id=reg_id, registration__event_id=event_id)
        entry.access_nonce = uuid.uuid4()
        entry.access_expires_at = access_deadline(open_ended=entry.registration.source_order_line.order.is_open_reservation)
        entry.access_used_at = None
        entry.save(update_fields=["access_nonce", "access_expires_at", "access_used_at"])
        log_audit(actor=request.user, event_id=event_id, action="MANUAL_ACCESS_LINK_RENEWED", entity_type="Registration", entity_id=reg_id, request=request)
    messages.success(request, "Novo link gerado. O link anterior parou de funcionar; envie o novo ao responsável.")
    return redirect(reverse("gestao:registration_detail", kwargs={"event_id": event_id, "reg_id": reg_id}) + "#link-pagamento")


@private_manual
@require_http_methods(["GET", "POST"])
def manual_access(request, token):
    context = {}
    try:
        payload = signing.loads(token, salt=ACCESS_SALT, max_age=ACCESS_MAX_AGE)
        if not isinstance(payload, dict) or not isinstance(payload.get("entry"), int):
            raise signing.BadSignature
    except (signing.BadSignature, ValueError, TypeError):
        return render(request, "registrations/manual_access.html", {"access_error": "Link inválido ou expirado. Solicite um novo link à organização."}, status=410)
    with transaction.atomic():
        entry = get_object_or_404(ManualRegistration.objects.select_for_update().select_related("registration__event", "registration__person", "registration__source_order_line__order"), pk=payload["entry"])
        order = entry.registration.source_order_line.order
        context["event"] = entry.registration.event
        session_orders = request.session.get("checkout_order_ids", [])
        if str(entry.access_nonce) == payload.get("nonce") and entry.access_used_at and isinstance(session_orders, list) and str(order.pk) in session_orders:
            target = "identity:purchase_access" if order.status == OrderStatus.PAID else "checkout:order_payment"
            return redirect(target, order_id=order.pk)
        payable = order.status in UNPAID and not order.is_expired()
        if str(entry.access_nonce) != payload.get("nonce") or entry.access_expires_at <= timezone.now():
            context["access_error"] = "Este link não vale mais. Peça um novo link à organização."
        elif order.status in {OrderStatus.CANCELED, OrderStatus.EXPIRED} or order.is_expired():
            context["access_error"] = "Esta reserva não está mais ativa. Fale com a organização para fazer uma nova."
        elif not payable and entry.access_used_at:
            context["access_error"] = "Esta inscrição já saiu da fase de pagamento. Para ver o comprovante, entre com o CPF e o código do pedido."
            context["order_code_login"] = True
        if context.get("access_error"):
            return render(request, "registrations/manual_access.html", context, status=410)
        if request.method == "POST":
            ids = request.session.get("checkout_order_ids", [])
            request.session["checkout_order_ids"] = (ids[-49:] if isinstance(ids, list) else [])+[str(order.pk)]
            # Persist access before consuming the link (single use once the order is paid).
            request.session.save()
            entry.access_used_at = timezone.now()
            entry.save(update_fields=["access_used_at"])
            log_audit(event_id=entry.registration.event_id, action="MANUAL_ACCESS_LINK_USED", entity_type="Registration", entity_id=entry.registration_id, request=request)
            target = "identity:purchase_access" if order.status == OrderStatus.PAID else "checkout:order_payment"
            return redirect(target, order_id=order.pk)
        context.update(order=order, pilot=entry.registration.person.full_name, payable=payable)
    return render(request, "registrations/manual_access.html", context)
