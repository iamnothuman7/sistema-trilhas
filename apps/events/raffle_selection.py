"""Qual sorteio está aberto na tela (adulto ou infantil). O evento pode ter um sorteio por público."""
from django.core.exceptions import ValidationError
from django.http import Http404

from .models_raffles import MotorcycleRaffle


def selected_raffle(request, event, *, lock=False, public_only=False):
    """Escolhe pelo parâmetro ?sorteio=<id> (ou campo do formulário); lembra a escolha por evento.
    Sem escolha, abre o sorteio adulto (principal)."""
    queryset = MotorcycleRaffle.objects.filter(event=event)
    if public_only:
        queryset = queryset.filter(is_public=True)
    if lock:
        queryset = queryset.select_for_update()
    key = f"raffle_selected_{event.pk}"
    wanted = request.GET.get("sorteio") or request.POST.get("sorteio") or request.session.get(key)
    raffle = None
    if wanted:
        try:
            raffle = queryset.filter(pk=wanted).first()
        except (ValueError, ValidationError):
            raffle = None
    if raffle is None:
        raffle = queryset.filter(audience=MotorcycleRaffle.Audience.ADULTO).first() or queryset.first()
    if raffle is not None and request.session.get(key) != str(raffle.pk):
        request.session[key] = str(raffle.pk)
    return raffle


def selected_raffle_or_404(request, event, **kwargs):
    raffle = selected_raffle(request, event, **kwargs)
    if raffle is None:
        raise Http404("Sorteio não encontrado.")
    return raffle


def raffle_for_registration(reg):
    """Sorteio do público da inscrição: infantil para inscrição infantil, adulto para as demais."""
    from apps.catalog.models import ProductKind
    line = reg.source_order_line
    kind = (line.item_snapshot_json or {}).get("kind") or (line.product.kind if line.product else "")
    audience = MotorcycleRaffle.Audience.INFANTIL if kind == ProductKind.INFANTIL else MotorcycleRaffle.Audience.ADULTO
    raffles = MotorcycleRaffle.objects.filter(event_id=reg.event_id)
    return raffles.filter(audience=audience).first() or raffles.filter(audience=MotorcycleRaffle.Audience.ADULTO).first()
