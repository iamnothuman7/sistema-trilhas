"""Inscrição manual: patrocinador sem cobrança, e-mail opcional e foto do piloto com moldura."""
from datetime import timedelta

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.checkout.models import Order
from apps.events.models import LegalDocumentVersion, Sponsor
from apps.finance.models import FinancialEntry
from apps.identity.models import EventMembership, User
from apps.payments.gateway import MercadoPagoGateway
from apps.payments.models import ChargeAttempt, ManualPaymentEvidence
from apps.registrations.models import ManualRegistration, RegistrationCredential
from apps.reporting.selectors import get_financial_summary
from tests import test_manual_registration as manual


class ManualSponsorAndArtTests(TestCase):
    setUp = manual.ManualRegistrationTests.setUp
    data = manual.ManualRegistrationTests.data

    def terms(self):
        now = timezone.now()
        for kind in ("REGULAMENTO", "TERMO_RESPONSABILIDADE"):
            LegalDocumentVersion.objects.get_or_create(event=self.event, kind=kind, version_number=1, defaults={
                "content": "Teste", "effective_at": now - timedelta(days=1), "published_at": now - timedelta(days=1)})

    def post(self, paid=False, **changes):
        data = self.data(paid)
        data.update(changes)
        return self.client.post(self.url, data)

    def sponsor(self, **changes):
        response = self.post(**{"payment_state": "sponsor", "sponsor_name": "Loja  Exemplo", **changes})
        self.assertEqual(response.status_code, 302, response.context and response.context["form"].errors)
        entry = ManualRegistration.objects.select_related("registration__source_order_line__order").get()
        return response, entry, entry.registration.source_order_line.order

    def page(self, name, entry):
        return reverse(f"gestao:{name}", args=[self.event.pk, entry.registration_id])

    def test_sponsor_is_confirmed_without_charge_receipt_or_cash_entry(self):
        self.terms()
        _, entry, order = self.sponsor()
        self.assertEqual((order.status, order.total_cents, order.discount_cents, order.gross_cents), ("PAID", 0, 18000, 18000))
        self.assertEqual(entry.sponsor_name, "Loja Exemplo")
        self.assertTrue(order.is_courtesy)
        self.assertEqual(entry.registration.commercial_state, "ACTIVE")
        self.assertIsNotNone(entry.registration.registration_number)
        self.assertTrue(RegistrationCredential.objects.filter(registration=entry.registration).exists())
        for model in (FinancialEntry, ManualPaymentEvidence, ChargeAttempt):
            self.assertFalse(model.objects.exists())
        self.assertEqual(get_financial_summary(self.event)["revenue_cents"], 0)
        self.assertEqual(order.receivables.get().amount_cents, 0)
        self.cap_resource.refresh_from_db()
        self.assertEqual((self.cap_resource.reserved_count, self.cap_resource.committed_count), (0, 1))
        detail = self.client.get(self.page("registration_detail", entry))
        self.assertContains(detail, "Loja Exemplo")
        self.assertContains(detail, "Cancelar inscrição de patrocinador")
        self.assertNotContains(detail, "por cupom")
        self.assertNotContains(detail, "Confirmar valor recebido")
        pdf = self.client.get(reverse("minha_conta:registration_pdf", args=[entry.registration_id]))
        self.assertTrue(pdf.content.startswith(b"%PDF-"))

    def test_sponsor_name_is_required_and_ignored_in_other_payments(self):
        response = self.post(payment_state="sponsor", sponsor_name="  ")
        self.assertEqual(response.status_code, 400)
        self.assertIn("sponsor_name", response.context["form"].errors)
        self.assertFalse(Order.objects.exists())
        self.post(paid=True, sponsor_name="Não vale")
        self.assertEqual(ManualRegistration.objects.get().sponsor_name, "")
        self.assertEqual(FinancialEntry.objects.get().amount_cents_signed, 18000)

    def test_only_finance_can_waive_payment(self):
        operator = User.objects.create_user(email="operator@example.test", full_name="Operador")
        EventMembership.objects.create(user=operator, event=self.event, role_code="REGISTRATION_AGENT")
        self.client.force_login(operator)
        self.assertNotContains(self.client.get(self.url), 'value="sponsor"')
        self.assertEqual(self.post(payment_state="sponsor", sponsor_name="Loja").status_code, 400)
        self.assertFalse(Order.objects.exists())

    def test_sponsor_list_and_cancel_release_the_seat(self):
        Sponsor.objects.create(event=self.event, name="Posto Exemplo")
        self.assertContains(self.client.get(self.url), '<option value="Posto Exemplo">')
        _, entry, order = self.sponsor()
        url = self.page("registration_remove", entry)
        self.assertContains(self.client.get(url), "Cancelar inscrição de patrocinador")
        self.assertEqual(self.client.post(url, {"confirm": "yes"}).status_code, 302)
        order.refresh_from_db(); self.cap_resource.refresh_from_db(); self.lot.refresh_from_db()
        self.assertEqual((order.status, self.cap_resource.committed_count, self.lot.current_sold), ("CANCELED", 0, 0))
        self.assertFalse(FinancialEntry.objects.exists())

    def test_replay_does_not_create_a_second_sponsor_registration(self):
        data = self.data() | {"payment_state": "sponsor", "sponsor_name": "Loja"}
        first = self.client.post(self.url, data)
        again = self.client.post(self.url, data | {"next_step": "photo"})
        self.assertEqual((first.status_code, again.status_code, Order.objects.count()), (302, 302, 1))
        self.assertIn("/foto/", again.url)

    def test_without_email_paid_pilot_gets_qr_and_enters_with_cpf_and_code(self):
        self.terms()
        self.assertEqual(self.post(paid=True, email="").status_code, 302)
        entry = ManualRegistration.objects.get(); reg = entry.registration; order = reg.source_order_line.order
        self.assertEqual((order.purchaser_email, reg.person.email, reg.operational_state), ("", None, "READY"))
        self.assertTrue(reg.credential.is_valid)
        self.assertContains(self.client.get(self.page("registration_detail", entry)), "Cadastro sem e-mail")
        guest = Client()
        response = guest.post(reverse("identity:order_code_access"), {"cpf": "529.982.247-25", "code": order.merchant_reference})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(guest.session["_auth_user_id"], str(order.purchaser_user_id))
        self.assertEqual(guest.get(reverse("minha_conta:registration_pdf", args=[reg.pk])).status_code, 200)

    def test_two_registrations_without_email_never_share_an_account(self):
        for cpf in ("529.982.247-25", "111.444.777-35"):
            self.assertEqual(self.post(paid=True, email="", cpf=cpf).status_code, 302)
        self.assertEqual(Order.objects.values("purchaser_user").distinct().count(), 2)

    def test_pending_without_email_sends_a_valid_payer_to_mercado_pago(self):
        self.assertEqual(self.post(email="").status_code, 302)
        order = Order.objects.get()
        charge = ChargeAttempt(order=order, amount_cents=18000, idempotency_key="k")
        self.assertEqual(MercadoPagoGateway()._base_payload(charge)["payer"]["email"], f"pedido-{order.merchant_reference.lower()}@equipemorcego.com")
        order.purchaser_email = "real@example.test"
        self.assertEqual(order.payer_email, "real@example.test")

    def test_save_and_create_photo_opens_prefilled_official_frame(self):
        response, entry, _ = self.sponsor(next_step="photo")
        self.assertRedirects(response, self.page("registration_art", entry))
        page = self.client.get(response.url)
        for text in ('value="Piloto Manual Teste"', 'value="Tianguá - CE"', 'value="Equipe Teste"', 'data-internal-editor="true"', "Voltar à ficha do piloto"):
            self.assertContains(page, text)
        self.assertNotContains(page, 'id="artwork-subject"')
        self.assertContains(self.client.get(self.page("registration_detail", entry)), response.url)

    def test_pending_registration_has_no_confirmed_pilot_art(self):
        response = self.post(next_step="photo")
        entry = ManualRegistration.objects.get()
        self.assertRedirects(response, self.page("registration_detail", entry))
        self.assertRedirects(self.client.get(self.page("registration_art", entry)), self.page("registration_detail", entry))
        self.assertNotContains(self.client.get(self.page("registration_detail", entry)), "Criar foto com a moldura")

    def test_art_page_needs_registration_access(self):
        _, entry, _ = self.sponsor()
        outsider = User.objects.create_user(email="fora@example.test", full_name="Fora")
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(self.page("registration_art", entry)).status_code, 403)
        EventMembership.objects.create(user=outsider, event=self.event, role_code="REGISTRATION_AGENT")
        self.assertEqual(self.client.get(self.page("registration_art", entry)).status_code, 200)
