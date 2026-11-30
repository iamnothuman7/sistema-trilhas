"""Private first access using the original authorized checkout session, never email alone."""
from django.contrib import messages
from django.contrib.auth import authenticate, login
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from apps.checkout.models import Order, OrderStatus
from apps.checkout.views import authorized_order, private_checkout
from apps.core.utils import log_audit
from apps.core.rate_limits import rate_limit_request, reset_rate_limit
from .models import CheckoutAccount, User
from .onboarding import provision_buyer_account, link_buyer_registration
from apps.mediaframes.access import purchased_art_url


LONG_SESSION_SECONDS = 180 * 24 * 3600  # o celular de quem pagou fica conectado por ~6 meses


def _safe_next(request):
    from django.utils.http import url_has_allowed_host_and_scheme
    target = request.POST.get("next") or request.GET.get("next") or ""
    return target if url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()) else ""


def _enter_buyer_account(request, order, user, *, action):
    order.refresh_from_db()
    link_buyer_registration(order, user)
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session.set_expiry(LONG_SESSION_SECONDS)
    log_audit(actor=user, event_id=order.event_id, action=action, entity_type="Order", entity_id=order.pk, request=request)
    messages.success(request, "Pronto! Você está na sua conta. Baixe o comprovante e guarde o código do pedido.")
    return redirect(_safe_next(request) or purchased_art_url(user, order) or "minha_conta:dashboard")


def _one_tap_allowed(user):
    return (user.is_active and not user.has_usable_password() and not user.is_staff and not user.is_superuser
            and not user.event_memberships.exists())


@private_checkout
@sensitive_post_parameters("password")
@require_http_methods(["GET", "POST"])
def purchase_access(request, order_id):
    """Quem pagou entra na conta com um toque. A prova é a própria sessão que fez a compra (authorized_order)."""
    order = authorized_order(request, order_id)
    if order.status != OrderStatus.PAID:
        messages.warning(request, "O acesso da compra fica disponível após a confirmação do pagamento.")
        return redirect("checkout:order_result", order_id=order.pk)
    if request.user.is_authenticated and order.purchaser_user_id == request.user.pk:
        return redirect(_safe_next(request) or purchased_art_url(request.user, order) or "minha_conta:dashboard")
    if not order.purchaser_user_id and not CheckoutAccount.objects.filter(order=order).exists():
        provision_buyer_account(order)  # pedidos antigos: cria a conta agora
        order.refresh_from_db()
    origin = CheckoutAccount.objects.select_related("user").filter(order=order).first()
    one_tap = bool(origin and _one_tap_allowed(origin.user))
    context = {"order": order, "one_tap": one_tap, "next": _safe_next(request)}
    if request.user.is_authenticated:
        context["access_error"] = "Você está conectado com outra conta. Saia dela antes de acessar esta compra."
        return render(request, "identity/purchase_access.html", context, status=409)
    if request.method == "GET":
        return render(request, "identity/purchase_access.html", context)
    decision = rate_limit_request(request, "purchase-access", ip_limit=40, account=order.purchaser_email.lower().strip(), account_limit=20 if one_tap else 10)
    if not decision.allowed:
        context["access_error"] = "Muitas tentativas de acesso. Aguarde alguns minutos e tente novamente."
        response = render(request, "identity/purchase_access.html", context, status=429)
        response["Retry-After"] = str(decision.retry_after)
        return response
    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=order.pk)
        if locked.status != OrderStatus.PAID:
            return redirect("checkout:order_result", order_id=locked.pk)
        if one_tap:
            origin = CheckoutAccount.objects.select_for_update().get(pk=origin.pk)
            user = User.objects.select_for_update().get(pk=origin.user_id)
            if not _one_tap_allowed(user):
                messages.error(request, "Esta conta já tem senha. Entre com seu e-mail e senha.")
                return redirect("identity:login")
            if not origin.activated_at:
                origin.activated_at = timezone.now()
                origin.save(update_fields=["activated_at"])
            if not locked.purchaser_user_id:
                locked.purchaser_user = user
                locked.save(update_fields=["purchaser_user", "updated_at"])
            action = "CHECKOUT_ACCOUNT_ONE_TAP"
        else:
            # O e-mail já tinha uma conta com senha: a sessão da compra + a senha provam os dois lados.
            user = authenticate(request, email=locked.purchaser_email.lower().strip(), password=request.POST.get("password", ""))
            if user is None or (locked.purchaser_user_id and locked.purchaser_user_id != user.pk):
                context["access_error"] = "Senha incorreta. Confira sua senha ou entre com o CPF e o código do pedido."
                return render(request, "identity/purchase_access.html", context, status=400)
            locked.purchaser_user = user
            locked.save(update_fields=["purchaser_user", "updated_at"])
            action = "CHECKOUT_ACCOUNT_LINKED"
    reset_rate_limit("purchase-access:account", order.purchaser_email.lower().strip())
    return _enter_buyer_account(request, order, user, action=action)


def _digits(value):
    return "".join(ch for ch in (value or "") if ch.isdigit())


@sensitive_post_parameters("cpf", "code")
@require_http_methods(["GET", "POST"])
def order_code_access(request):
    """Entrar de outro celular sem senha e sem e-mail: CPF do comprador + código do pedido (está no comprovante)."""
    if request.user.is_authenticated:
        return redirect("minha_conta:dashboard")
    context = {"cpf": "", "code": ""}
    if request.method == "POST":
        cpf = _digits(request.POST.get("cpf"))
        raw = (request.POST.get("code") or "").strip().upper().replace(" ", "")
        context.update(cpf=request.POST.get("cpf", "")[:20], code=raw[:20])
        suffix = raw.rsplit("-", 1)[-1]
        decision = rate_limit_request(request, "order-code-access", ip_limit=15, window_seconds=900,
                                      account=suffix or "vazio", account_limit=8)
        if not decision.allowed:
            context["access_error"] = "Muitas tentativas. Aguarde alguns minutos ou fale com a organização pelo WhatsApp."
            response = render(request, "identity/order_code_access.html", context, status=429)
            response["Retry-After"] = str(decision.retry_after)
            return response
        candidates = (Order.objects.filter(status=OrderStatus.PAID, merchant_reference__iendswith="-" + suffix)
                      if len(suffix) == 6 else Order.objects.none())
        order = next((o for o in candidates.select_related("purchaser_user")
                      if len(cpf) == 11 and _digits(o.purchaser_document) == cpf), None)
        user = order.purchaser_user if order else None
        if not order or not user or not user.is_active or user.is_staff or user.is_superuser or user.event_memberships.exists():
            context["access_error"] = ("Não encontramos uma inscrição paga com esse CPF e esse código. Confira os dois "
                                       "(o código está no comprovante, parecido com TM-03-ABC123).")
            return render(request, "identity/order_code_access.html", context, status=400)
        reset_rate_limit("order-code-access:account", suffix)
        return _enter_buyer_account(request, order, user, action="ORDER_CODE_LOGIN")
    return render(request, "identity/order_code_access.html", context)
    # POST supports legacy paid orders too. GET never creates an account or logs in.
    if request.method == "POST":
        created = provision_buyer_account(order)
        order.refresh_from_db()
        if created:
            return redirect("identity:purchase_access", order_id=order.pk)
    origin = CheckoutAccount.objects.select_related("user").filter(order=order).first()
    new_account = bool(origin and not origin.activated_at and not origin.user.has_usable_password())
    context = {"order": order, "new_account": new_account, "needs_prepare": not origin and not order.purchaser_user_id}
    if request.user.is_authenticated:
        context["access_error"] = "Você está conectado com outra conta. Saia dela antes de acessar esta compra."
        return render(request, "identity/purchase_access.html", context, status=409)
    if request.method == "GET":
        if new_account:
            context["form"] = SetPasswordForm(origin.user)
        return render(request, "identity/purchase_access.html", context)
    if request.POST.get("prepare"):
        return redirect("identity:purchase_access", order_id=order.pk)
    scope = "first-access" if new_account else "login"
    decision = rate_limit_request(request, scope, ip_limit=40, account=order.purchaser_email.lower().strip(), account_limit=20 if new_account else 10)
    if not decision.allowed:
        context["access_error"] = "Muitas tentativas de acesso. Aguarde alguns minutos e tente novamente."
        if new_account:
            context["form"] = SetPasswordForm(origin.user)
        response = render(request, "identity/purchase_access.html", context, status=429)
        response["Retry-After"] = str(decision.retry_after)
        return response
    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=order.pk)
        if locked.status != OrderStatus.PAID:
            return redirect("checkout:order_result", order_id=locked.pk)
        if new_account:
            origin = CheckoutAccount.objects.select_for_update().get(pk=origin.pk)
            user = User.objects.select_for_update().get(pk=origin.user_id)
            if origin.activated_at or user.has_usable_password() or not user.is_active or user.is_staff or user.is_superuser or user.event_memberships.exists():
                messages.error(request, "Este primeiro acesso não está mais disponível. Use seu login habitual.")
                return redirect("identity:purchase_access", order_id=order.pk)
            form = SetPasswordForm(user, request.POST)
            if not form.is_valid():
                context["form"] = form
                return render(request, "identity/purchase_access.html", context, status=400)
            user = form.save()
            origin.activated_at = timezone.now()
            origin.save(update_fields=["activated_at"])
        else:
            # The checkout session plus the existing password prove both sides.
            user = authenticate(request, email=locked.purchaser_email.lower().strip(), password=request.POST.get("password", ""))
            if user is None or (locked.purchaser_user_id and locked.purchaser_user_id != user.pk):
                context["access_error"] = "Senha incorreta ou conta indisponível. Confira seu acesso ou fale com a organização."
                return render(request, "identity/purchase_access.html", context, status=400)
            locked.purchaser_user = user
            locked.save(update_fields=["purchaser_user", "updated_at"])
        log_audit(actor=user, event_id=order.event_id, action="CHECKOUT_ACCOUNT_ACTIVATED" if new_account else "CHECKOUT_ACCOUNT_LINKED",
                  entity_type="Order", entity_id=order.pk, request=request)
    order.refresh_from_db()
    link_buyer_registration(order, user)
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    reset_rate_limit(scope + ":account", order.purchaser_email.lower().strip())
    messages.success(request, "Sua conta está pronta. Acompanhe suas inscrições e conclua os termos de cada participante.")
    return redirect(purchased_art_url(request.user, order) or "minha_conta:dashboard")
