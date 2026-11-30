"""Acesso simples para quem paga: um toque após o pagamento e CPF + código do pedido em outro aparelho."""
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.checkout.models import Order
from apps.identity.models import EventMembership, RoleChoices, User
from apps.payments.services import reconcile_payment
from tests import test_payments as payment_fixtures
from tests.test_payments import MP_TEST_SETTINGS

CPF = "52998224725"


@override_settings(**MP_TEST_SETTINGS)
class OneTapAccessTests(TestCase):
    setUp_base = payment_fixtures.PaymentReconciliationTests.setUp
    payment = payment_fixtures.PaymentReconciliationTests.payment

    def setUp(self):
        self.setUp_base()
        Order.objects.filter(pk=self.order.pk).update(merchant_reference="TM-03-ABC123", purchaser_document="529.982.247-25")
        self.order.refresh_from_db()

    def paid(self):
        reconcile_payment(self.payment(external_reference=self.order.merchant_reference))
        self.order.refresh_from_db()
        return self.order.purchaser_user

    def test_buyer_session_enters_account_with_one_tap_and_no_password(self):
        user = self.paid()
        self.assertFalse(user.has_usable_password())
        url = reverse("identity:purchase_access", args=[self.order.pk])
        page = self.client.get(url)
        self.assertContains(page, "Acessar minha conta")
        self.assertNotContains(page, "new_password1")
        response = self.client.post(url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.session["_auth_user_id"], str(user.pk))
        self.assertGreater(self.client.session.get_expiry_age(), 30 * 24 * 3600)

    def test_another_browser_cannot_use_the_one_tap_button(self):
        self.paid()
        stranger = Client()
        response = stranger.post(reverse("identity:purchase_access", args=[self.order.pk]))
        self.assertNotEqual(response.status_code, 302)
        self.assertNotIn("_auth_user_id", stranger.session)

    def test_cpf_and_order_code_open_the_account_on_another_phone(self):
        user = self.paid()
        phone = Client()
        response = phone.post(reverse("identity:order_code_access"), {"cpf": "529.982.247-25", "code": "tm-03-abc123"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(phone.session["_auth_user_id"], str(user.pk))
        # Só o final do código também funciona (pessoa digitou sem o prefixo).
        other = Client()
        self.assertEqual(other.post(reverse("identity:order_code_access"), {"cpf": CPF, "code": "ABC123"}).status_code, 302)

    def test_wrong_cpf_or_code_does_not_enter(self):
        self.paid()
        phone = Client()
        for data in ({"cpf": "111.444.777-35", "code": "TM-03-ABC123"}, {"cpf": CPF, "code": "TM-03-ABC124"}, {"cpf": "", "code": ""}):
            self.assertEqual(phone.post(reverse("identity:order_code_access"), data).status_code, 400)
        self.assertNotIn("_auth_user_id", phone.session)

    def test_code_login_is_rate_limited(self):
        self.paid()
        phone = Client()
        statuses = [phone.post(reverse("identity:order_code_access"), {"cpf": CPF, "code": f"TM-03-00000{i % 10}"}).status_code for i in range(16)]
        self.assertEqual(statuses[-1], 429)

    def test_unpaid_order_code_does_not_enter(self):
        phone = Client()
        self.assertEqual(phone.post(reverse("identity:order_code_access"), {"cpf": CPF, "code": "TM-03-ABC123"}).status_code, 400)

    def test_team_accounts_never_enter_by_code(self):
        user = self.paid()
        EventMembership.objects.create(user=user, event=self.event, role_code=RoleChoices.CHECKIN_AGENT)
        phone = Client()
        self.assertEqual(phone.post(reverse("identity:order_code_access"), {"cpf": CPF, "code": "TM-03-ABC123"}).status_code, 400)

    def test_result_page_shows_code_and_one_tap_button(self):
        self.paid()
        page = self.client.get(reverse("checkout:order_result", args=[self.order.pk]))
        self.assertContains(page, "TM-03-ABC123")
        self.assertContains(page, "Acessar minha conta")
