"""Inscrição manual: patrocinador sem cobrança, e-mail opcional e foto do piloto com moldura."""
from datetime import timedelta
from unittest import mock

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.checkout.models import Order
from apps.events.models import LegalDocumentVersion, Sponsor
from apps.finance.models import FinancialEntry
from apps.identity.models import EventMembership, User
from apps.payments.gateway import MercadoPagoGateway
from apps.payments.models import ChargeAttempt, ManualPaymentEvidence
from apps.payments.services import expire_stale_orders
from apps.registrations.models import ManualRegistration, RegistrationCredential
from apps.reporting.selectors import get_financial_summary
from tests import test_manual_registration as manual


class ManualBase(TestCase):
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


class ManualSponsorAndArtTests(ManualBase):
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


class OpenReservationTests(ManualBase):
    """Reservado, sem prazo: guarda a vaga até a equipe receber ou remover."""

    def reserve(self, **changes):
        self.assertEqual(self.post(payment_state="reserved", **changes).status_code, 302)
        entry = ManualRegistration.objects.select_related("registration__source_order_line__order").get()
        return entry, entry.registration.source_order_line.order

    def receipt(self, entry, **changes):
        return self.client.post(self.page("manual_registration_payment", entry), {"method": "CASH", "amount": "180,00",
            "payment_notes": "Recebido no balcão", "received_confirmed": "on", **changes})

    def test_reservation_never_expires_and_counts_as_receivable(self):
        entry, order = self.reserve()
        with mock.patch("django.utils.timezone.now", return_value=timezone.now() + timedelta(days=400)):
            self.assertEqual(expire_stale_orders(), 0)
            order.refresh_from_db()
            self.assertFalse(order.is_expired())
        self.assertTrue(order.is_open_reservation)
        self.cap_resource.refresh_from_db()
        self.assertEqual((order.status, self.cap_resource.reserved_count, self.cap_resource.committed_count), ("RESERVED", 1, 0))
        self.assertFalse(FinancialEntry.objects.exists())
        self.assertContains(self.client.get(self.page("registration_detail", entry)), "Reservado, sem prazo")
        self.assertContains(self.client.get(reverse("gestao:registration_list", args=[self.event.pk])), "Reservado, sem prazo")
        self.assertNotContains(self.client.get(self.page("registration_detail", entry)), "2100")

    def test_common_reservation_still_expires(self):
        self.post()
        order = Order.objects.get()
        self.assertFalse(order.is_open_reservation)
        self.assertLess(order.expires_at, timezone.now() + timedelta(minutes=36))

    def test_receiving_later_confirms_and_posts_once(self):
        entry, order = self.reserve()
        self.assertEqual(self.receipt(entry).status_code, 302)
        self.receipt(entry)
        order.refresh_from_db(); entry.registration.refresh_from_db()
        self.assertEqual((order.status, entry.registration.commercial_state), ("PAID", "ACTIVE"))
        self.assertEqual(FinancialEntry.objects.get().amount_cents_signed, 18000)

    def test_removing_the_reservation_releases_the_seat(self):
        entry, order = self.reserve()
        self.assertEqual(self.client.post(self.page("registration_remove", entry), {"confirm": "yes"}).status_code, 302)
        order.refresh_from_db(); self.cap_resource.refresh_from_db()
        self.assertEqual((order.status, self.cap_resource.reserved_count), ("CANCELED", 0))

    def test_canceled_pix_does_not_block_receipt_but_live_pix_does(self):
        entry, order = self.reserve()
        charge = ChargeAttempt.objects.create(order=order, amount_cents=18900, idempotency_key="pix", state="PENDING")
        Order.objects.filter(pk=order.pk).update(status="AWAITING_PAYMENT", total_cents=18900, payment_fee_cents=900)
        self.assertEqual(self.receipt(entry).status_code, 400)
        ChargeAttempt.objects.filter(pk=charge.pk).update(state="CANCELED")
        self.assertContains(self.client.get(self.page("manual_registration_payment", entry)), "R$ 180,00")
        self.assertEqual(self.receipt(entry).status_code, 302)
        order.refresh_from_db()
        self.assertEqual((order.status, order.total_cents, order.payment_fee_cents), ("PAID", 18000, 0))
        self.assertEqual(FinancialEntry.objects.get().amount_cents_signed, 18000)

    def test_operator_without_finance_can_reserve_but_not_receive(self):
        operator = User.objects.create_user(email="operador@example.test", full_name="Operador")
        EventMembership.objects.create(user=operator, event=self.event, role_code="REGISTRATION_AGENT")
        self.client.force_login(operator)
        entry, order = self.reserve()
        self.assertTrue(order.is_open_reservation)
        self.assertNotContains(self.client.get(self.page("registration_detail", entry)), self.page("manual_registration_payment", entry))


class PaymentLinkTests(ManualBase):
    """Link de pagamento: reserva sem prazo, reutilizável até pagar, enviado pelo WhatsApp."""

    def create(self, state="link", **changes):
        response = self.post(payment_state=state, **changes)
        self.assertEqual(response.status_code, 302, response.context and response.context["form"].errors)
        entry = ManualRegistration.objects.select_related("registration__source_order_line__order").get()
        return response, entry, entry.registration.source_order_line.order

    def link(self, entry):
        return self.client.get(self.page("registration_detail", entry)).context["manual_access_url"]

    def test_vehicle_is_required_and_saved(self):
        page = self.client.get(self.url)
        self.assertContains(page, 'name="vehicle"')
        response = self.post(vehicle="")
        self.assertEqual(response.status_code, 400)
        self.assertIn("vehicle", response.context["form"].errors)
        _, entry, order = self.create(vehicle="QUADRICICLO")
        self.assertEqual(entry.registration.vehicle_type, "QUADRICICLO")
        self.assertEqual(order.lines.get().item_snapshot_json["vehicle_type"], "QUADRICICLO")
        for page in (self.page("registration_detail", entry), reverse("gestao:registration_list", args=[self.event.pk])):
            self.assertContains(self.client.get(page), "Quadriciclo")

    def test_link_option_guards_the_seat_and_offers_whatsapp(self):
        response, entry, order = self.create()
        self.assertTrue(response.url.endswith("#link-pagamento"))
        self.assertTrue(order.is_open_reservation)
        page = self.client.get(self.page("registration_detail", entry))
        whatsapp = page.context["manual_whatsapp_url"]
        self.assertTrue(whatsapp.startswith("https://wa.me/55"))
        self.assertIn("acesso-inscricao", whatsapp)
        self.assertIn("180%2C00", whatsapp)
        self.assertContains(page, "Enviar pelo WhatsApp")
        self.assertGreater(entry.access_expires_at, timezone.now() + timedelta(days=29))

    def test_link_opens_many_times_until_paid_then_closes(self):
        _, entry, order = self.create()
        url = self.link(entry)
        pay = reverse("checkout:order_payment", args=[order.pk])
        for _ in range(2):
            phone = Client()
            page = phone.get(url)
            self.assertContains(page, "Ir para o pagamento")
            # Com "no-referrer" o navegador manda "Origin: null" e o botão responde 403.
            self.assertEqual(page["Referrer-Policy"], "same-origin")
            self.assertRedirects(phone.post(url), pay, fetch_redirect_response=False)
            self.assertEqual(phone.get(pay).status_code, 200)
        self.assertEqual(self.link(entry).split("/")[3:5], url.split("/")[3:5])
        self.client.post(self.page("manual_registration_payment", entry), {"method": "CASH", "amount": "180,00",
            "payment_notes": "Balcão", "received_confirmed": "on"})
        order.refresh_from_db()
        self.assertEqual(order.status, "PAID")
        late = Client().get(url)
        self.assertContains(late, "código do pedido", status_code=410)

    def test_removed_reservation_and_renewed_link_close_the_old_link(self):
        _, entry, order = self.create()
        old = self.link(entry)
        self.client.post(self.page("manual_registration_renew_link", entry))
        self.assertContains(Client().get(old), "Peça um novo link", status_code=410)
        # Na própria ficha, a tela precisa recarregar para não deixar o link cancelado à vista.
        detail = "http://testserver" + self.page("registration_detail", entry)
        for current, header in ((detail, "HX-Refresh"), (detail + "#link-pagamento", "HX-Refresh"), ("http://testserver/gestao/", "HX-Redirect")):
            renewed = self.client.post(self.page("manual_registration_renew_link", entry), headers={"HX-Request": "true", "HX-Current-URL": current})
            self.assertIn(header, renewed)
        fresh = self.link(entry)
        self.assertEqual(Client().get(fresh).status_code, 200)
        self.client.post(self.page("registration_remove", entry), {"confirm": "yes"})
        self.assertContains(Client().get(fresh), "não está mais ativa", status_code=410)

    def test_common_reservation_link_stops_with_the_deadline(self):
        _, entry, order = self.create("pending")
        url = self.link(entry)
        self.assertEqual(Client().get(url).status_code, 200)
        Order.objects.filter(pk=order.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        self.assertContains(Client().get(url), "não está mais ativa", status_code=410)
        self.assertEqual(self.link(entry), "")

    def expired_pix(self, state):
        _, entry, order = self.create()
        charge = ChargeAttempt.objects.create(order=order, amount_cents=18000, idempotency_key="pix", state="PENDING", payment_method="pix",
            pix_expiration=timezone.now() - timedelta(hours=1))
        Order.objects.filter(pk=order.pk).update(status="AWAITING_PAYMENT")
        phone = Client()
        phone.post(self.link(entry))

        def answer(item, **kwargs):
            ChargeAttempt.objects.filter(pk=item.pk).update(state=state)
        with mock.patch("apps.payments.services.refresh_charge", side_effect=answer) as refresh:
            response = phone.get(reverse("checkout:order_payment", args=[order.pk]))
            phone.get(reverse("checkout:order_payment", args=[order.pk]))
        self.assertEqual(refresh.call_count, 1)
        self.assertEqual(charge.pk, refresh.call_args.args[0].pk)
        return response

    def test_expired_pix_frees_a_new_payment_after_checking_the_provider(self):
        self.assertEqual(self.expired_pix("CANCELED").status_code, 200)

    def test_expired_pix_still_pending_never_allows_a_second_charge(self):
        self.assertIn("/aguardando/", self.expired_pix("PENDING").url)

    def test_operator_without_finance_can_send_the_link(self):
        operator = User.objects.create_user(email="operador@example.test", full_name="Operador")
        EventMembership.objects.create(user=operator, event=self.event, role_code="REGISTRATION_AGENT")
        self.client.force_login(operator)
        _, entry, _ = self.create()
        self.assertContains(self.client.get(self.page("registration_detail", entry)), "Enviar pelo WhatsApp")
