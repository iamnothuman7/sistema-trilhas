"""Foto com a moldura guardada na ficha da inscrição."""
import tempfile
from io import BytesIO
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, override_settings
from django.urls import reverse
from PIL import Image

from apps.identity.models import EventMembership, User
from apps.mediaframes.models import RegistrationArt
from apps.registrations.models import ManualRegistration
from tests.test_manual_sponsor_and_art import ManualBase


def picture(size=(1080, 1920), color="red", kind="JPEG", **extra):
    output = BytesIO()
    Image.new("RGB", size, color).save(output, kind, **extra)
    return SimpleUploadedFile("arte.jpg", output.getvalue(), "image/jpeg")


class SavedArtTests(ManualBase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        private = override_settings(PRIVATE_MEDIA_ROOT=folder.name)
        private.enable()
        self.addCleanup(private.disable)
        self.assertEqual(self.post(payment_state="sponsor", sponsor_name="Loja").status_code, 302)
        self.entry = ManualRegistration.objects.get()
        self.reg = self.entry.registration
        self.save_url = self.page("registration_art_save", self.entry)

    def files(self):
        return list(self.root.rglob("*.jpg"))

    def file_url(self, art_format="story"):
        return reverse("gestao:registration_art_file", args=[self.event.pk, self.reg.pk, art_format])

    def send(self, client=None, url=None, **data):
        return (client or self.client).post(url or self.save_url, {"format": "story", "image": picture(), **data})

    def owner(self):
        client = Client()
        client.force_login(self.reg.source_order_line.order.purchaser_user)
        return client

    def test_staff_saves_and_sees_the_art_in_the_record(self):
        detail = self.page("registration_detail", self.entry)
        self.assertContains(self.client.get(detail), "Criar foto com a moldura")
        self.assertEqual(self.send().status_code, 200)
        self.assertEqual(self.send(format="feed", image=picture((1080, 1440))).status_code, 200)
        page = self.client.get(detail)
        for text in (self.file_url("story"), self.file_url("feed"), "Trocar foto"):
            self.assertContains(page, text)
        shown = self.client.get(self.file_url())
        self.assertEqual((shown.status_code, shown["Content-Type"]), (200, "image/jpeg"))
        with Image.open(BytesIO(b"".join(shown.streaming_content))) as image:
            self.assertEqual(image.size, (1080, 1920))
        download = self.client.get(self.file_url() + "?baixar=1")
        self.assertIn("attachment", download["Content-Disposition"])
        download.close()

    def test_pilot_download_reaches_the_record(self):
        client = self.owner()
        url = reverse("mediaframes:registration-art-save", args=[self.reg.pk])
        self.assertContains(client.get(reverse("events:frames", args=[self.event.slug])), url)
        self.assertEqual(self.send(client, url).status_code, 200)
        self.assertEqual(RegistrationArt.objects.get().registration_id, self.reg.pk)
        self.assertContains(self.client.get(self.page("registration_detail", self.entry)), self.file_url())

    def test_strangers_cannot_save_or_see(self):
        self.send()
        stranger = Client()
        stranger.force_login(User.objects.create_user(email="fora@example.test", full_name="Fora"))
        pilot_url = reverse("mediaframes:registration-art-save", args=[self.reg.pk])
        for client in (Client(), stranger):
            self.assertEqual(self.send(client, pilot_url).status_code, 403)
            self.assertIn(self.send(client).status_code, (302, 403))
            self.assertIn(client.get(self.file_url()).status_code, (302, 403))
        content = User.objects.create_user(email="conteudo@example.test", full_name="Conteudo")
        EventMembership.objects.create(user=content, event=self.event, role_code="CONTENT")
        client = Client()
        client.force_login(content)
        self.assertEqual(client.get(self.file_url()).status_code, 403)

    def test_replacement_keeps_one_file_and_removing_cleans_up(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.send()
        with self.captureOnCommitCallbacks(execute=True):
            self.send(image=picture(color="blue"))
        self.assertEqual(len(self.files()), 1)
        with self.captureOnCommitCallbacks(execute=True):
            RegistrationArt.objects.all().delete()
        self.assertEqual(self.files(), [])

    def test_invalid_uploads_change_nothing(self):
        cases = [{"format": "outro"}, {"format": ""}, {"image": picture((300, 300))}, {"image": ""},
            {"image": SimpleUploadedFile("x.jpg", b"<script>x</script>", "image/jpeg")}, {"image": picture(kind="GIF")}]
        for data in cases:
            with self.subTest(data=data):
                self.assertEqual(self.send(**data).status_code, 400)
        self.assertEqual(self.client.get(self.save_url).status_code, 405)
        self.assertFalse(RegistrationArt.objects.exists())
        self.assertEqual(self.files(), [])

    def test_camera_data_is_removed(self):
        exif = Image.Exif()
        exif[0x010E] = "local-secreto"
        self.assertEqual(self.send(image=picture(exif=exif)).status_code, 200)
        self.assertNotIn(b"local-secreto", self.files()[0].read_bytes())

    def test_missing_art_is_not_found(self):
        self.assertEqual(self.client.get(self.file_url()).status_code, 404)
        self.assertEqual(self.client.get(self.file_url("outro")).status_code, 404)
