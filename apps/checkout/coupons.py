"""Return only abandoned unpaid coupon reservations, once, without changing history."""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.catalog.models import Coupon, CapacityHold
from apps.core.utils import log_audit
from .models import Order, OrderCoupon, OrderStatus, ReceivableDue


@transaction.atomic
def release_unpaid_coupon_usage(order):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status not in {OrderStatus.RESERVED, OrderStatus.AWAITING_PAYMENT, OrderStatus.EXPIRED, OrderStatus.CANCELED}:
        return False
    applied = OrderCoupon.objects.select_for_update().filter(order=order, usage_released_at__isnull=True).first()
    if not applied:
        return False
    # A status alone cannot erase a use which already received money, including
    # an imported/manual receipt or an order later refunded to the purchaser.
    from apps.payments.models import PaymentAllocation
    if (order.manual_evidences.exists() or order.financial_entries.exists() or order.refunds.exists()
            or order.charge_attempts.filter(Q(state='SUCCEEDED') | Q(transactions__posted_revenue_cents__gt=0)
                | Q(transactions__fulfilled_at__isnull=False)).exists()
            or ReceivableDue.objects.filter(order=order, allocated_paid_cents__gt=0).exists()
            or PaymentAllocation.objects.filter(charge_attempt__order=order, amount_cents__gt=0).exists()
            or CapacityHold.objects.filter(order_id=order.pk, status='COMMITTED').exists()):
        return False
    coupon = Coupon.objects.select_for_update().get(pk=applied.coupon_id)
    other_uses = OrderCoupon.objects.filter(coupon=coupon, usage_released_at__isnull=True).exclude(pk=applied.pk).count()
    coupon.used_count = max(0, coupon.used_count - 1, other_uses)
    coupon.save(update_fields=['used_count'])
    applied.usage_released_at = timezone.now()
    applied.save(update_fields=['usage_released_at'])
    log_audit(event_id=order.event_id, action='UNPAID_COUPON_USAGE_RELEASED', entity_type='OrderCoupon', entity_id=applied.pk,
        diff={'order_id': str(order.pk), 'coupon_id': str(coupon.pk), 'code_at_purchase': applied.display_code})
    return True


def is_coupon_covered(order):
    """Pedido de inscrição cujo valor inteiro foi coberto por cupom: não há nada para cobrar.

    Um total zerado sem cupom (por exemplo, lote cadastrado sem preço por engano) não entra aqui.
    """
    return (order.total_cents == 0 and order.discount_cents > 0 and order.discount_cents == order.gross_cents
            and OrderCoupon.objects.filter(order=order).exists() and order.lines.filter(registration__isnull=False).exists())


@transaction.atomic
def confirm_coupon_covered_order(order_id):
    """Confirma a inscrição coberta por cupom, sem Mercado Pago e sem lançamento no caixa.

    Usa os mesmos passos de um pagamento aprovado: ocupa a vaga, ativa a inscrição, emite a credencial e o
    número do sorteio e cria a conta. Repetir a chamada não confirma duas vezes.
    """
    from apps.events.raffle_operations import activate_purchased_numbers
    from apps.payments.services import _activate_registrations, _commit_capacity
    from apps.registrations.models import CommercialState, Registration
    from .addons import activate_addons
    order = Order.objects.select_for_update().select_related("event").get(pk=order_id)
    if order.status == OrderStatus.PAID:
        return order
    if not is_coupon_covered(order):
        raise ValidationError("Este pedido tem valor a pagar e não pode ser confirmado só com o cupom.")
    if (order.status not in {OrderStatus.RESERVED, OrderStatus.AWAITING_PAYMENT} or order.is_expired()
            or order.charge_attempts.exists()
            or Registration.objects.filter(source_order_line__order=order).exclude(commercial_state=CommercialState.RESERVED).exists()
            or not _commit_capacity(order, timezone.now())):
        raise ValidationError("Não foi possível confirmar a vaga com este cupom. Tente novamente ou fale com a organização.")
    order.status = OrderStatus.PAID
    order.save(update_fields=["status", "updated_at"])
    ReceivableDue.objects.filter(order=order, due_type="FULL").update(allocated_paid_cents=0, status="PAID")
    _activate_registrations(order)
    activate_addons(order)
    activate_purchased_numbers(order)
    log_audit(event_id=order.event_id, action="ORDER_CONFIRMED_BY_COUPON", entity_type="Order", entity_id=order.pk,
        diff={"coupon": order.applied_coupon_code, "discount_cents": order.discount_cents})
    return order
