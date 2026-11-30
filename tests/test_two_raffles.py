"""Dois sorteios no mesmo evento: adulto (MXF 270) e infantil (MXF Ferinha)."""
import uuid
from datetime import timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Lot, Product, ProductKind
from apps.checkout.reservations import reserve_order
from apps.events.models_raffles import MotorcycleRaffle, RaffleTicket
from apps.finance.models import FinancialEntry, FinancialEntryKind
from apps.payments.models import ChargeAttempt
from apps.payments.services import reconcile_payment
from apps.registrations.models import Registration
from tests import test_payments as payment_fixtures
from tests.test_payments import MP_TEST_SETTINGS


@override_settings(**MP_TEST_SETTINGS)
class TwoRafflesTests(TestCase):
    def setUp(self):
        payment_fixtures.PaymentReconciliationTests.setUp(self)
        now = timezone.now()
        self.event.status = "PUBLISHED"
        self.event.max_attendees = 100
        self.event.save()
        self.adult_product = Product.objects.create(event=self.event, name="Inscrição Piloto", kind=ProductKind.PILOTO, includes_shirt=False)
        self.kid_product = Product.objects.create(event=self.event, name="Inscrição Piloto Infantil", kind=ProductKind.INFANTIL, includes_shirt=False)
        common = dict(event=self.event, opens_at=now - timedelta(days=1), closes_at=now + timedelta(days=5), max_quantity=50)
        self.adult_lot = Lot.objects.create(product=self.adult_product, title="Adulto", price_cents=12000, **common)
        self.kid_lot = Lot.objects.create(product=self.kid_product, title="Infantil", price_cents=10000, **common)
        raffle = dict(event=self.event, is_public=True, online_sales_enabled=True, operation_review_confirmed=True, quota_quantity=1000,
                      draw_at=now + timedelta(days=9), rules_text="Regulamento de teste.", registration_tickets_enabled=True)
        self.adult = MotorcycleRaffle.objects.create(title="Moto adulto", motorcycle_model="MXF 270", audience="ADULTO",
                                                     quota_price_cents=2000, package_prices=[{"qty": 3, "cents": 5000}], **raffle)
        self.kids = MotorcycleRaffle.objects.create(title="Moto infantil", motorcycle_model="MXF Ferinha", audience="INFANTIL",
                                                    quota_price_cents=500, **raffle)

    def participant(self, name, cpf, product, lot):
        return {"name": name, "email": "", "phone": "", "city": "Tianguá", "state": "CE", "team": "", "cpf": cpf,
                "product_id": str(product.pk), "lot_id": str(lot.pk), "shirt": "", "vehicle": "MOTO", "is_buyer": False}

    def reserve(self, participants, extras):
        return reserve_order(event=self.event, participants=participants,
                             buyer={"name": "Mãe Teste", "email": "mae@example.test", "phone": "88999990000", "document": "52998224725"},
                             extra_raffle_tickets=extras)

    def pay(self, order):
        charge = ChargeAttempt.objects.create(order=order, idempotency_key=str(uuid.uuid4()), amount_cents=order.total_cents,
                                              payment_method="pix", state="PENDING", pix_expiration=timezone.now() + timedelta(minutes=30))
        now = timezone.now().isoformat()
        reconcile_payment({"id": 771100 + order.total_cents, "status": "approved", "transaction_amount": order.total_cents / 100,
            "transaction_amount_refunded": 0, "currency_id": "BRL", "collector_id": 1234, "live_mode": False,
            "external_reference": order.merchant_reference, "metadata": {"order_id": str(order.id), "charge_attempt_id": str(charge.id)},
            "date_last_updated": now, "date_approved": now, "payment_method_id": "pix", "payment_type_id": "bank_transfer"})
        order.refresh_from_db()
        return order

    def test_each_registration_gets_free_number_in_its_own_raffle(self):
        order = self.reserve([self.participant("Pai", "11144477735", self.adult_product, self.adult_lot),
                              self.participant("Filho", "39053344705", self.kid_product, self.kid_lot)], {})
        self.assertEqual(order.total_cents, 22000)
        self.pay(order)
        self.assertEqual(order.status, "PAID")
        dad = Registration.objects.get(person__full_name="Pai")
        kid = Registration.objects.get(person__full_name="Filho")
        self.assertEqual(dad.raffle_ticket.raffle, self.adult)
        self.assertEqual(kid.raffle_ticket.raffle, self.kids)
        self.assertEqual(dad.raffle_ticket.number, 1)
        self.assertEqual(kid.raffle_ticket.number, 1)  # numeração própria de cada sorteio

    def test_extras_for_both_raffles_in_registration(self):
        order = self.reserve([self.participant("Pai", "11144477735", self.adult_product, self.adult_lot),
                              self.participant("Filho", "39053344705", self.kid_product, self.kid_lot)],
                             {str(self.adult.pk): 3, str(self.kids.pk): 4})
        # 120 + 100 + 3 adultos por 50 + 4 infantis a 5 = 290
        self.assertEqual(order.total_cents, 29000)
        self.pay(order)
        kid = Registration.objects.get(person__full_name="Filho")
        kid_extras = RaffleTicket.objects.filter(raffle=self.kids, source="ONLINE")
        self.assertEqual(kid_extras.count(), 4)
        self.assertTrue(all(t.beneficiary_registration_id == kid.pk for t in kid_extras))
        self.assertEqual(RaffleTicket.objects.filter(raffle=self.adult, source="ONLINE").count(), 3)
        ledger = {(e.kind, e.raffle_id): e.amount_cents_signed for e in FinancialEntry.objects.filter(order=order)}
        self.assertEqual(ledger[(FinancialEntryKind.RECEITA_SORTEIO, self.adult.pk)], 5000)
        self.assertEqual(ledger[(FinancialEntryKind.RECEITA_SORTEIO, self.kids.pk)], 2000)
        self.assertEqual(ledger[(FinancialEntryKind.RECEITA_INSCRICAO, None)], 22000)

    def test_registration_form_shows_both_raffles(self):
        page = self.client.get(reverse("checkout:start_registration", args=[self.event.slug]))
        self.assertContains(page, f"extra_raffle_qty__{self.adult.pk}")
        self.assertContains(page, f"extra_raffle_qty__{self.kids.pk}")
        self.assertContains(page, "Sorteio infantil")
        self.assertContains(page, 'data-kind="INFANTIL"')

    def test_public_raffle_page_switches_between_raffles(self):
        page = self.client.get(reverse("events:raffle", args=[self.event.slug]) + f"?sorteio={self.kids.pk}")
        self.assertContains(page, "MXF Ferinha")
        self.assertContains(page, "raffle-switcher")
