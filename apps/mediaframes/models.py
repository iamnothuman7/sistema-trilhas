import uuid
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from apps.core.private_storage import private_document_storage

class FrameFormat(models.TextChoices):
    FEED_1080x1350 = "FEED_1080x1350", "Instagram Feed / Post (1080 x 1350 px)"
    STORY_1080x1920 = "STORY_1080x1920", "Instagram Stories / Reels (1080 x 1920 px)"

class AccessPolicy(models.TextChoices):
    PUBLIC = "PUBLIC", "Público (Qualquer pessoa / Convite 'Eu Vou')"
    REGISTERED_READY = "REGISTERED_READY", "Exclusivo para Inscritos Confirmados"

class FrameTemplate(models.Model):
    """
    Template de moldura digital oficial do evento.
    A renderização é feita no navegador do piloto via Canvas 2D sem enviar fotos para o servidor.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="frame_templates")
    title = models.CharField("Nome da Moldura", max_length=150, default="Moldura Oficial 3º Trilhão Tianguá")
    format = models.CharField("Formato", max_length=30, choices=FrameFormat.choices, default=FrameFormat.FEED_1080x1350)
    width = models.PositiveIntegerField("Largura (px)", default=1080)
    height = models.PositiveIntegerField("Altura (px)", default=1350)

    overlay_asset = models.ImageField("Arquivo PNG Transparente da Moldura", upload_to="frames/overlays/")
    preview_asset = models.ImageField("Prévia de Amostra", upload_to="frames/previews/", blank=True, null=True)

    access_policy = models.CharField("Política de Acesso", max_length=30, choices=AccessPolicy.choices, default=AccessPolicy.PUBLIC)
    is_active = models.BooleanField("Ativo para Download", default=True)

    text_overlay_enabled = models.BooleanField("Permitir Nome do Piloto / Equipe Estampados", default=True)
    text_position_y = models.PositiveIntegerField("Posição Vertical do Texto (px a partir do topo)", default=1200)
    text_color = models.CharField("Cor do Texto (Hex)", max_length=10, default="#FFFFFF")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Template de Moldura Digital"
        verbose_name_plural = "Templates de Molduras Digitais"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} ({self.get_format_display()}) - {self.event.title}"


class GeneratedMontage(models.Model):
    """
    Registro de montagem 3D Pop-Out (estilo Flávio Folia / NaBio) e backup da arte final gerada.
    A foto original do usuário nunca é salva em disco — apenas o recorte em memória e o story final.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey("identity.User", on_delete=models.PROTECT, null=True, blank=True, related_name="pilot_montages")
    registration = models.ForeignKey("registrations.Registration", on_delete=models.PROTECT, null=True, blank=True, related_name="montages")
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="generated_montages", null=True, blank=True)
    version = models.CharField("Versão do Modelo", max_length=60, default="trilhao-fogo")
    pilot_name = models.CharField("Nome do Piloto", max_length=120, blank=True, default="")
    team_name = models.CharField("Equipe / Moto Clube", max_length=120, blank=True, default="")
    generated_image = models.ImageField("Story Gerado (PNG)", upload_to="frames/generated/", blank=True, null=True)
    feed_image = models.ImageField("Feed Gerado (PNG)", upload_to="frames/generated/", blank=True, null=True)
    feed_sha256 = models.CharField("Hash SHA-256 do Feed", max_length=64, blank=True, default="")
    feed_file_size = models.PositiveIntegerField("Tamanho do Feed (Bytes)", default=0)
    feed_version = models.CharField("Versão do Feed", max_length=60, blank=True, default="")
    sha256 = models.CharField("Hash SHA-256", max_length=64, blank=True, default="")
    file_size = models.PositiveIntegerField("Tamanho (Bytes)", default=0)
    downloads_count = models.PositiveIntegerField("Downloads Realizados", default=0)
    ip_address = models.GenericIPAddressField("IP", blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Story / Moldura Gerada"
        verbose_name_plural = "Stories / Molduras Geradas"
        ordering = ["-created_at"]

    def __str__(self):
        label = self.pilot_name or str(self.id)[:8]
        return f"Story {self.version} - {label} ({self.created_at:%d/%m/%Y %H:%M})"


class RegistrationArt(models.Model):
    """
    Foto do piloto já com a moldura, guardada na ficha da inscrição.
    Fica fora da pasta pública: só abre para quem acessa as inscrições na gestão.
    """
    registration = models.OneToOneField("registrations.Registration", on_delete=models.CASCADE, related_name="saved_art")
    story_image = models.FileField("Story com a moldura", storage=private_document_storage, upload_to="registrations/art/", blank=True)
    feed_image = models.FileField("Feed com a moldura", storage=private_document_storage, upload_to="registrations/art/", blank=True)
    saved_by = models.ForeignKey("identity.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Arte salva na ficha"
        verbose_name_plural = "Artes salvas nas fichas"

    def __str__(self):
        return f"Arte da inscrição {self.registration_id}"


@receiver(post_delete, sender=RegistrationArt)
def _remove_art_files(sender, instance, **kwargs):
    names = [field.name for field in (instance.story_image, instance.feed_image) if field]
    transaction.on_commit(lambda: [private_document_storage.delete(name) for name in names])
