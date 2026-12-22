"""Internal artwork tools. Only the framed photo of a registration is stored, in its own record."""
from pathlib import Path

from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.utils.text import slugify
from django.views.decorators.http import require_GET, require_POST

from apps.core.permissions import management_required
from apps.registrations.models import Registration
from .access import is_confirmed_pilot
from .team_art import confirmed_teams
from .saved_art import FORMATS
from .views import store_art_response
from .events_config import get_event_versions, select_version


@never_cache
@management_required
@require_GET
def official_frame_preview(request, event_id):
    """Create staff artwork locally without changing public paid-pilot access."""
    return _official_editor(request)


@never_cache
@management_required
@require_GET
def registration_art(request, event_id, reg_id):
    """Foto com moldura de um piloto confirmado, já preenchida com os dados da ficha."""
    reg = get_object_or_404(Registration.objects.select_related("person", "source_order_line__order", "source_order_line__product"),
        pk=reg_id, event=request.management_event)
    if not is_confirmed_pilot(reg):
        messages.info(request, "A foto com a moldura fica disponível para pilotos com a inscrição confirmada.")
        return redirect("gestao:registration_detail", event_id=event_id, reg_id=reg_id)
    return _official_editor(request, reg=reg)


def _confirmed_or_404(request, reg_id):
    reg = get_object_or_404(Registration.objects.select_related("person", "source_order_line__order", "source_order_line__product"),
        pk=reg_id, event=request.management_event)
    if not is_confirmed_pilot(reg):
        raise Http404
    return reg


@never_cache
@management_required
@require_POST
def registration_art_save(request, event_id, reg_id):
    """Guarda na ficha a foto já com a moldura."""
    return store_art_response(request, _confirmed_or_404(request, reg_id))


@never_cache
@management_required
@require_GET
def registration_art_file(request, event_id, reg_id, art_format):
    reg = get_object_or_404(Registration.objects.select_related("person", "saved_art"), pk=reg_id, event=request.management_event)
    asset = getattr(getattr(reg, "saved_art", None), FORMATS.get(art_format, ""), None)
    if not asset:
        raise Http404
    try:
        stream = asset.open("rb")
    except (FileNotFoundError, IsADirectoryError):
        raise Http404 from None
    filename = f"moldura-{slugify(reg.person.full_name)[:60] or 'piloto'}-{art_format}{Path(asset.name).suffix}"
    response = FileResponse(stream, as_attachment="baixar" in request.GET, filename=filename, content_type="image/jpeg")
    response["X-Content-Type-Options"] = "nosniff"
    return response


def _official_editor(request, team=False, reg=None):
    event = request.management_event
    versions = get_event_versions(event, include_team_layouts=True)
    response = render(request, "events/frames.html", {
        "event": event, "event_versions": versions,
        "selected_version": select_version(request.GET.get("versao"), versions),
        "selected_format": "feed" if request.GET.get("formato") == "feed" else "story",
        "internal_editor": True,
        "art_reg": reg,
        "artwork_subject": "team" if team or request.GET.get("tipo") == "equipe" else "pilot",
        "confirmed_teams": confirmed_teams(event),
        "studio_base_template": "gestao/base_gestao.html",
    })
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


@never_cache
@management_required
@require_GET
def team_frame_editor(request, event_id):
    # Existing team-editor bookmarks use the same official theme as the catalog.
    return _official_editor(request, team=True)
