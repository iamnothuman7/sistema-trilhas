"""Cupom que cobre toda a inscrição: confirma na hora, sem meio de pagamento, com comprovante completo."""
import uuid
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import AddOn, CapacityResource, Coupon
from apps.checkout.coupons import confirm_coupon_covered_order, is_coupon_covered
from apps.checkout.models import Order, OrderCoupon, ReceivableDue
from apps.checkout.reservations import reserve_order
from apps.events.models import LegalDocumentVersion
from apps.events.models_raffles import RaffleTicket
from apps.finance.models import FinancialEntry, FinancialEntryKind
from apps.identity.models import User
from apps.payments.models import ChargeAttempt
from apps.registrations.management import cancel_paid_order
from apps.registrations.models import Registration
from apps.registrations.views_cleanup import archive_unpaid_order
from tests import test_two_raffles as raffles
from tests.test_payments import MP_TEST_SETTINGS


@override_settings(**MP_TEST_SETTINGS)
class CourtesyCouponTests(raffles.TestCase):
    participant = raffles.TwoRafflesTests.participant
    pay = raffles.TwoRafflesTests.pay

    def setUp(self):
        raffles.TwoRafflesTests.setUp(self)
        now = timezone.now()
        self.coupon = Coupon.objects.create(event=self.event, code_upper="CORTESIA120", kind="FIXED", value_cents=12000,
            max_uses=5, valid_from=now - timedelta(days=1), valid_until=now + timedelta(days=5))
        for kind in ("REGULAMENTO", "TERMO_RESPONSABILIDADE"):
            LegalDocumentVersion.objects.get_or_create(event=self.event, kind=kind, version_number=1, defaults={
                "content": "Teste", "effective_at": now - timedelta(days=1), "published_at": now - timedelta(days=1)})
        self.staff = User.objects.create_user(email="gestor-cupom@example.test", full_name="Gestor", is_staff=True, is_superuser=True)

    def reserve(self, participants=None, extras=None, code="CORTESIA120", addons=None):
        participants = participants or [self.participant("Convidado", "52998224725", self.adult_product, self.adult_lot)]
        return reserve_order(event=self.event, participants=participants, coupon_code=code, selected_addons=addons,
                             buyer={"name": "Convidado", "email": "convidado@example.test", "phone": "88999990000", "document": "52998224725"},
                             extra_raffle_tickets=extras or {})

    def form(self, **changes):
        data = {"purchaser_name": "Convidado", "purchaser_email": "convidado@example.test", "purchaser_phone": "88999990000",
                "purchaser_document": "529.982.247-25", "buyer_is_participant": "on", "participant_name[]": [""],
                "participant_document[]": [""], "participant_email[]": [""], "participant_phone[]": [""], "participant_city[]": ["Tianguá"],
                "participant_state[]": ["CE"], "participant_team[]": ["Equipe"], "participant_product[]": [str(self.adult_product.pk)],
                "participant_lot[]": [str(self.adult_lot.pk)], "participant_shirt[]": [""], "participant_vehicle[]": ["MOTO"],
                "terms_accepted": "on", "coupon_code": "cortesia120"}
        data.update(changes)
        return self.client.post(reverse("checkout:start_registration", args=[self.event.slug]), data)

    def test_full_browser_flow_goes_straight_to_receipt_without_payment(self):
        response = self.form()
        order = Order.objects.exclude(pk=self.order.pk).get()
        self.assertRedirects(response, reverse("checkout:order_result", args=[order.pk]), fetch_redirect_response=False)
        self.assertEqual((order.status, order.total_cents, order.discount_cents, order.gross_cents), ("PAID", 0, 12000, 12000))
        self.http.assert_not_called()
        self.assertFalse(ChargeAttempt.objects.filter(order=order).exists())
        self.assertFalse(FinancialEntry.objects.filter(order=order).exists())
        self.assertEqual(ReceivableDue.objects.get(order=order).status, "PAID")
        page = self.client.get(response.url)
        self.assertContains(page, "Inscrição confirmada")
        self.assertContains(page, "Você não precisa pagar nada")
        self.assertNotContains(page, "Pagamento confirmado")
        self.assertNotContains(page, "Gerar Pix")
        reg = Registration.objects.get(source_order_line__order=order)
        self.assertEqual((reg.commercial_state, reg.raffle_ticket.raffle), ("ACTIVE", self.adult))
        self.assertIsNotNone(reg.registration_number)
        self.assertTrue(reg.credential.is_valid)
        pdf = self.client.get(reverse("minha_conta:registration_pdf", args=[reg.pk]))
        self.assertEqual((pdf.status_code, pdf["Content-Type"]), (200, "application/pdf"))
        import fitz
        document = fitz.open(stream=b"".join(pdf.streaming_content) if pdf.streaming else pdf.content, filetype="pdf")
        text = " ".join(" ".join(page.get_text() for page in document).split())
        for expected in ("INSCRIÇÃO CONFIRMADA", "CORTESIA120", "cobriu o valor total", order.merchant_reference, "Número da Sorte"):
            self.assertIn(expected, text)
        self.assertGreater(sum(len(page.get_images()) for page in document), 0)
        # A conta nasce junto e o pedido não oferece mais pagamento.
        order.refresh_from_db()
        self.assertEqual(order.purchaser_user.email, "convidado@example.test")
        self.assertRedirects(self.client.get(reverse("checkout:order_payment", args=[order.pk])),
                             reverse("checkout:order_result", args=[order.pk]), fetch_redirect_response=False)

    def test_repeated_confirmation_changes_nothing(self):
        order = self.reserve()
        confirm_coupon_covered_order(order.pk)
        lot_sold = type(self.adult_lot).objects.get(pk=self.adult_lot.pk).current_sold
        confirm_coupon_covered_order(order.pk)
        self.assertEqual(type(self.adult_lot).objects.get(pk=self.adult_lot.pk).current_sold, lot_sold)
        self.assertEqual(lot_sold, 1)
        self.assertEqual(RaffleTicket.objects.filter(registration__source_order_line__order=order).count(), 1)
        self.coupon.refresh_from_db()
        self.assertEqual(self.coupon.used_count, 1)

    def test_kids_and_full_percent_coupons_are_also_free(self):
        order = self.reserve([self.participant("Criança", "39053344705", self.kid_product, self.kid_lot)])
        self.assertEqual((order.total_cents, order.discount_cents), (0, 10000))
        Coupon.objects.filter(pk=self.coupon.pk).update(kind="PERCENT", percent_off=100)
        other = self.reserve([self.participant("Adulto", "11144477735", self.adult_product, self.adult_lot)])
        self.assertTrue(is_coupon_covered(other))

    def test_coupon_never_gives_raffle_numbers_or_products_for_free(self):
        addon = AddOn.objects.create(event=self.event, title="Boné", price_cents=3000, max_quantity=10)
        for kind in ("FIXED", "PERCENT"):
            with self.subTest(kind=kind):
                Registration.objects.filter(participant_cpf="39053344705").delete()
                Coupon.objects.filter(pk=self.coupon.pk).update(kind=kind, percent_off=100, value_cents=50000)
                order = self.reserve([self.participant("Criança", "39053344705", self.kid_product, self.kid_lot)],
                                     {str(self.kids.pk): 4}, addons=[{"addon": addon, "quantity": 1, "variant_code": ""}])
                self.assertEqual((order.gross_cents, order.discount_cents, order.total_cents), (15000, 10000, 5000))
                self.assertEqual(sum(line.net_cents for line in order.lines.all()), 5000)
                self.assertEqual(order.lines.get(registration__isnull=False).net_cents, 0)
                with self.assertRaises(ValidationError):
                    confirm_coupon_covered_order(order.pk)

    def test_paying_only_the_extras_confirms_everything_and_books_only_the_raffle(self):
        order = self.pay(self.reserve(extras={str(self.adult.pk): 3}))
        self.assertEqual((order.status, order.total_cents), ("PAID", 5000))
        self.assertEqual([(e.kind, e.amount_cents_signed) for e in FinancialEntry.objects.filter(order=order)],
                         [(FinancialEntryKind.RECEITA_SORTEIO, 5000)])

    def test_second_pilot_in_the_same_order_still_pays(self):
        response = self.form(**{"participant_name[]": ["", "Amigo"], "participant_document[]": ["", "11144477735"], "participant_email[]": ["", ""],
            "participant_phone[]": ["", ""], "participant_city[]": ["Tianguá"] * 2, "participant_state[]": ["CE"] * 2, "participant_team[]": [""] * 2,
            "participant_product[]": [str(self.adult_product.pk)] * 2, "participant_lot[]": [str(self.adult_lot.pk)] * 2,
            "participant_shirt[]": [""] * 2, "participant_vehicle[]": ["MOTO"] * 2})
        order = Order.objects.exclude(pk=self.order.pk).get()
        self.assertRedirects(response, reverse("checkout:order_payment", args=[order.pk]), fetch_redirect_response=False)
        self.assertEqual((order.status, order.total_cents), ("RESERVED", 12000))

    def test_zero_price_without_coupon_is_not_confirmed_by_accident(self):
        type(self.adult_lot).objects.filter(pk=self.adult_lot.pk).update(price_cents=0)
        order = self.reserve(code="")
        self.assertFalse(is_coupon_covered(order))
        with self.assertRaises(ValidationError):
            confirm_coupon_covered_order(order.pk)

    def test_exhausted_coupon_blocks_and_keeps_the_form(self):
        Coupon.objects.filter(pk=self.coupon.pk).update(used_count=5)
        page = self.form()
        self.assertContains(page, "esgotado")
        self.assertContains(page, "convidado@example.test")
        self.assertEqual(Order.objects.exclude(pk=self.order.pk).count(), 0)

    def test_waiting_covered_reservation_confirms_when_reopened(self):
        order = self.reserve()
        session = self.client.session
        session["checkout_order_ids"] = [str(order.pk)]
        session.save()
        self.assertRedirects(self.client.get(reverse("checkout:order_payment", args=[order.pk])),
                             reverse("checkout:order_result", args=[order.pk]), fetch_redirect_response=False)
        order.refresh_from_db()
        self.assertEqual(order.status, "PAID")

    def test_preview_tells_discount_without_using_the_coupon(self):
        url = reverse("checkout:coupon_preview", args=[self.event.slug])
        ok = self.client.post(url, {"coupon_code": " cortesia120 "}).json()
        self.assertEqual((ok["valid"], ok["kind"], ok["value_cents"]), (True, "FIXED", 12000))
        self.assertFalse(self.client.post(url, {"coupon_code": "NAOEXISTE"}).json()["valid"])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.coupon.refresh_from_db()
        self.assertEqual(self.coupon.used_count, 0)
        for _ in range(40):
            last = self.client.post(url, {"coupon_code": "TENTATIVA"})
        self.assertEqual(last.status_code, 429)

    def test_management_cancels_courtesy_releases_seat_coupon_and_qr(self):
        order = confirm_coupon_covered_order(self.reserve().pk)
        reg = Registration.objects.get(source_order_line__order=order)
        self.client.force_login(self.staff)
        for name in ("registration_detail", "registration_list"):
            args = [self.event.pk] + ([reg.pk] if name.endswith("detail") else [])
            page = self.client.get(reverse(f"gestao:{name}", args=args))
            self.assertContains(page, "Cancelar inscrição por cupom")
            self.assertNotContains(page, reverse("gestao:registration_refund", args=[self.event.pk, reg.pk]))
        url = reverse("gestao:registration_remove", args=[self.event.pk, reg.pk])
        self.assertContains(self.client.get(url), "Não há dinheiro a devolver")
        self.assertEqual(self.client.post(url, {"confirm": "yes"}).status_code, 302)
        order.refresh_from_db(); reg.refresh_from_db(); self.coupon.refresh_from_db(); self.adult_lot.refresh_from_db()
        self.assertEqual((order.status, reg.commercial_state, self.coupon.used_count, self.adult_lot.current_sold), ("CANCELED", "CANCELED", 0, 0))
        self.assertIsNotNone(reg.credential.revoked_at)
        self.assertEqual(RaffleTicket.objects.get(registration=reg).state, "VOID")
        self.assertEqual(CapacityResource.objects.get(event=self.event, type="EVENT_OVERALL").committed_count, 0)
        self.assertIsNotNone(OrderCoupon.objects.get(order=order).usage_released_at)
        again = confirm_coupon_covered_order(self.reserve().pk)  # o mesmo CPF e o mesmo cupom voltam a funcionar
        self.assertEqual(again.status, "PAID")

    def test_paid_order_still_cannot_be_removed_as_unpaid(self):
        order = self.pay(self.reserve(code=""))
        with self.assertRaises(ValidationError):
            archive_unpaid_order(order.pk, actor=self.staff)

    def test_refund_of_registration_with_extras_in_same_order_splits_the_ledger(self):
        order = self.pay(self.reserve(code="", extras={str(self.adult.pk): 3}))
        cancel_paid_order(event=self.event, order_id=order.pk, actor=self.staff, data={"channel": "EXTERNAL", "request_key": uuid.uuid4(),
            "amount": 17000, "reason": "Desistência do piloto", "reference": "PIX-1", "returned_on": timezone.localdate(), "confirmed": True})
        order.refresh_from_db()
        self.assertEqual(order.status, "REFUNDED")
        refunds = {(e.kind, e.raffle_id): e.amount_cents_signed for e in FinancialEntry.objects.filter(order=order, amount_cents_signed__lt=0)}
        self.assertEqual(refunds, {(FinancialEntryKind.REEMBOLSO, None): -12000, (FinancialEntryKind.ESTORNO_SORTEIO, self.adult.pk): -5000})
        self.assertFalse(RaffleTicket.objects.filter(order_line__order=order).exclude(state="VOID").exists())

    def test_coupon_editor_creates_the_120_coupon_and_list_explains_the_status(self):
        self.client.force_login(self.staff)
        now = timezone.localtime()
        response = self.client.post(reverse("gestao:catalog_create", args=[self.event.pk, "cupom"]), {"code_upper": "convidado", "kind": "FIXED",
            "amount": "120,00", "valid_from": (now - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
            "valid_until": (now + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M"), "max_uses": "10", "active": "on"})
        self.assertEqual(response.status_code, 302)
        coupon = Coupon.objects.get(code_upper="CONVIDADO")
        self.assertEqual((coupon.value_cents, coupon.situation), (12000, "Válido"))
        self.assertTrue(is_coupon_covered(self.reserve(code="convidado")))
        Coupon.objects.filter(pk=coupon.pk).update(used_count=10)
        self.assertContains(self.client.get(reverse("gestao:catalog", args=[self.event.pk])), "Esgotado")
