"""Permissões separadas: aba Patrocinadores e Financeiro dividido em despesas e receitas."""
from django.test import TestCase
from django.urls import reverse

from apps.core.permissions import can_manage_event, has_event_permission, TAB_DEFINITIONS
from apps.identity.models import EventMembership, RoleChoices, User
from tests import test_system as _fixtures


def profile(**tabs):
    """Perfil salvo pela tela nova: sempre tem todas as abas, inclusive patrocinadores."""
    base = {tab["id"]: [] for tab in TAB_DEFINITIONS}
    base.update(tabs)
    return base


class PermissionSplitTests(TestCase):
    def setUp(self):
        _fixtures.SistemaTrilhasTests.setUp(self)
        self.member = User.objects.create_user(email="membro@example.test", password="Example-test-2026", full_name="Membro")

    def give(self, perms):
        EventMembership.objects.filter(user=self.member).delete()
        EventMembership.objects.create(user=self.member, event=self.event, role_code=RoleChoices.CUSTOM, permissions_json=perms)
        self.client.force_login(self.member)

    def get(self, name):
        return self.client.get(reverse(f"gestao:{name}", args=[self.event.pk]))

    def test_team_screen_lists_sponsors_and_split_finance(self):
        tabs = {tab["id"]: [a[0] for a in tab["actions"]] for tab in TAB_DEFINITIONS}
        self.assertIn("sponsors", tabs)
        for act in ("view_expenses", "add_expense", "pay_expense", "view_income", "add_income"):
            self.assertIn(act, tabs["finance"])

    def test_sponsor_view_only(self):
        self.give(profile(sponsors=["view"]))
        self.assertEqual(self.get("sponsor_list").status_code, 200)
        self.assertEqual(self.get("sponsor_create").status_code, 403)
        self.assertFalse(can_manage_event(self.member, self.event, "sponsors_finance"))
        self.assertFalse(can_manage_event(self.member, self.event, "sponsors_delete"))

    def test_sponsor_edit_without_finance_or_delete(self):
        self.give(profile(sponsors=["view", "edit"]))
        self.assertEqual(self.get("sponsor_create").status_code, 200)
        self.assertFalse(can_manage_event(self.member, self.event, "sponsors_finance"))
        self.assertFalse(can_manage_event(self.member, self.event, "sponsors_delete"))
        self.assertFalse(can_manage_event(self.member, self.event, "finance"))

    def test_no_sponsor_tab_means_no_sponsors(self):
        self.give(profile(finance=["view", "view_expenses"]))
        self.assertEqual(self.get("sponsor_list").status_code, 403)

    def test_expenses_only(self):
        self.give(profile(finance=["view", "view_expenses", "add_expense"]))
        self.assertEqual(self.get("vendor_list").status_code, 200)
        self.assertEqual(self.get("movement_list").status_code, 403)
        page = self.get("finance")
        self.assertEqual(page.status_code, 200)
        self.assertTrue(page.context["can_view_expenses"])
        self.assertFalse(page.context["can_add_income"])
        self.assertNotContains(page, "Salvar receita")

    def test_income_only(self):
        self.give(profile(finance=["view", "view_income", "add_income"]))
        self.assertEqual(self.get("movement_list").status_code, 200)
        self.assertEqual(self.get("movement_create").status_code, 200)
        self.assertEqual(self.get("vendor_list").status_code, 403)
        page = self.get("finance")
        self.assertFalse(page.context["can_view_expenses"])
        self.assertFalse(any(p.get("kind") == "expenses" for p in page.context["finance_primary_panels"]))
        self.assertContains(page, "Salvar receita")
        self.assertNotContains(page, "Despesas pendentes")

    def test_view_income_without_add_income_cannot_create_entries(self):
        self.give(profile(finance=["view", "view_income"]))
        self.assertEqual(self.get("movement_list").status_code, 200)
        self.assertEqual(self.get("movement_create").status_code, 403)

    def test_profile_saved_before_split_keeps_old_access(self):
        # Perfil antigo: sem a chave "sponsors" e com o financeiro no formato antigo.
        self.give({"finance": ["view", "add_expense"], "frames": ["view"]})
        self.assertEqual(self.get("movement_list").status_code, 200)
        self.assertEqual(self.get("vendor_list").status_code, 200)
        self.assertEqual(self.get("sponsor_list").status_code, 200)
        self.assertTrue(has_event_permission(self.member, self.event, "finance", "add_income"))
