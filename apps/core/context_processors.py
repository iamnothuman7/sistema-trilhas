from datetime import datetime
from django.conf import settings
from apps.core.models import Organization

def global_context(request):
    """
    Context processor global para templates Django.
    Injeta a organização padrão, ano vigente e permissões básicas.
    """
    org = Organization.objects.first()
    if not org:
        # Cria organização padrão caso ainda não exista
        org = Organization(
            name="Equipe Morcego",
            city="Tianguá",
            state="CE",
            support_email="contato@equipemorcego.com.br",
            phone="(88) 99999-9999"
        )

    user_memberships = []
    if request.user.is_authenticated:
        from apps.identity.models import EventMembership
        user_memberships = EventMembership.objects.filter(
            user=request.user,
            revoked_at__isnull=True
        ).select_related("event")

    from apps.core.permissions import management_context
    from apps.events.models import Event, EventStatus
    coming_soon_event = Event.objects.filter(status=EventStatus.PUBLISHED, registration_coming_soon=True).order_by("starts_at").only("title", "slug").first()
    return {
        "coming_soon_event": coming_soon_event,
        **management_context(request),
        "organization": org,
        "current_year": datetime.now().year,
        "is_homologation": getattr(settings, "IS_HOMOLOGATION", False),
        "user_memberships": user_memberships,
        "current_event": getattr(request, "current_event", None),
        "is_event_subdomain": getattr(request, "is_event_subdomain", False),
    }
