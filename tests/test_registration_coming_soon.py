"""Chave "Inscrições em breve": bloqueia inscrições e avisa em todo o site."""
from django.test import TestCase
from django.urls import reverse

from apps.checkout.models import Order
from tests import test_system as _fixtures


class ComingSoonTests(TestCase):
    def setUp(self):
        _fixtures.SistemaTrilhasTests.setUp(self)
        self.event.registration_coming_soon = True
        self.event.save(update_fields=["registration_coming_soon"])

    def test_registration_is_blocked(self):
        self.assertFalse(self.event.is_registration_open)
        url = reverse("checkout:start_registration", args=[self.event.slug])
        response = self.client.post(url, {"purchaser_name": "X"})
        self.assertRedirects(response, reverse("events:detail", args=[self.event.slug]), fetch_redirect_response=False)
        self.assertFalse(Order.objects.exists())

    def test_notice_on_event_page_and_whole_site(self):
        page = self.client.get(reverse("events:detail", args=[self.event.slug]))
        self.assertContains(page, "Inscrições liberadas em breve")
        self.assertContains(self.client.get("/"), "coming-soon-banner")

    def test_switch_off_opens_again(self):
        self.event.registration_coming_soon = False
        self.event.save(update_fields=["registration_coming_soon"])
        self.assertNotContains(self.client.get("/"), "coming-soon-banner")
