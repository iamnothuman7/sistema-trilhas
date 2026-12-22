"""Cópia da foto com moldura guardada na ficha de cada inscrição."""
import uuid
import warnings
from io import BytesIO

from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image, UnidentifiedImageError

from apps.core.private_storage import private_document_storage
from .image_validation import InvalidArtwork, MAX_IMAGE_PIXELS, MAX_UPLOAD_BYTES
from .models import RegistrationArt

FORMATS = {"story": "story_image", "feed": "feed_image"}


def clean_art(uploaded):
    """Reconstrói a imagem só com os pixels: sem localização, dados da câmera ou conteúdo escondido."""
    if uploaded is None:
        raise InvalidArtwork("Escolha uma foto para continuar.")
    raw = uploaded.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise InvalidArtwork("A imagem deve ter até 12 MB.", 413)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw), formats=("JPEG", "PNG")) as source:
                if source.width * source.height > MAX_IMAGE_PIXELS:
                    raise InvalidArtwork("A imagem deve ter até 12 megapixels.", 413)
                if source.width != 1080 or not 1080 <= source.height <= 1920:
                    raise InvalidArtwork("Essa imagem não tem o tamanho da moldura oficial.")
                pixels = source.convert("RGB")
    except InvalidArtwork:
        raise
    except (Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        raise InvalidArtwork("A resolução da imagem é muito grande.", 413) from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise InvalidArtwork("Não foi possível abrir a imagem.") from exc
    pixels.info.clear()
    output = BytesIO()
    pixels.save(output, format="JPEG", quality=92, optimize=True)
    return output.getvalue()


def save_art(registration, uploaded, *, art_format, user):
    """Guarda a arte e troca a anterior do mesmo formato. O arquivo antigo só sai depois de confirmar a troca."""
    if art_format not in FORMATS:
        raise InvalidArtwork("Escolha o formato Story ou Feed.")
    raw = clean_art(uploaded)
    name = private_document_storage.save(f"registrations/art/{registration.pk}/{art_format}-{uuid.uuid4().hex}.jpg", ContentFile(raw))
    try:
        with transaction.atomic():
            type(registration).objects.select_for_update().get(pk=registration.pk)
            art, _ = RegistrationArt.objects.get_or_create(registration=registration)
            old = getattr(art, FORMATS[art_format]).name
            setattr(art, FORMATS[art_format], name)
            art.saved_by = user
            art.save()
            if old:
                transaction.on_commit(lambda: private_document_storage.delete(old))
    except Exception:
        private_document_storage.delete(name)
        raise
    return art
