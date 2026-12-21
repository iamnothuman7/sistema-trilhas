# 10. Testes

## 10.1 Onde ficam

| Tipo | Pasta | Ferramenta |
|---|---|---|
| Testes Python (Django) | `tests/test_*.py` (cerca de 80 arquivos, 799 testes) | `django.test.TestCase` |
| Testes de JavaScript | `tests/js/*.test.cjs` e `tests/*.test.cjs` | `node:test` (Node.js 18+; sem `package.json`) |
| Dados de apoio | `tests/fixtures/` (ex.: `scanner_qr_matrix.json`) | |

Os testes usam um banco temporário: **não tocam no `db.sqlite3`**.

## 10.2 Como rodar

Com o ambiente virtual ativado (`.\.venv\Scripts\activate` no Windows):

```powershell
python manage.py test tests
```

Um arquivo ou um teste:

```powershell
python manage.py test tests.test_two_raffles
```

```powershell
python manage.py test tests.test_permissions_split.PermissionSplitTests
```

JavaScript:

```powershell
node --test tests/js/ tests/navigation_ui.test.cjs tests/registration_ui.test.cjs tests/scanner_ui.test.cjs tests/team_frame_editor.test.cjs
```

A suíte Python completa leva cerca de 8 minutos.

## 10.3 Situação atual (rodada em 30/11/2026)

**Python:** 799 testes — **77 falhas e 7 erros** (os demais passam).

**JavaScript:** 48 testes — **12 falhas** (em `registration_ui.test.cjs` e `scanner_ui.test.cjs`).

As falhas são de **testes desatualizados**: o comportamento do sistema mudou em commits recentes (dados preenchidos uma vez, "Eu também vou participar" marcado por padrão, inscrição infantil, moldura Feed 3:4, botão "Tirar foto do QR", textos novos) e os testes ainda esperam o comportamento anterior. Nenhuma das falhas foi analisada individualmente nesta documentação; antes de confiar em um teste vermelho como "desatualizado", confira o motivo.

Arquivos com falhas ou erros (Python):

| Arquivo | Falhas + erros |
|---|---|
| `test_cpf_and_pilot_art.py` | 24 |
| `test_registration_offers.py` | 11 |
| `test_checkout_limits.py` | 9 |
| `test_payments.py` | 4 |
| `test_participant_journey.py` | 4 |
| `test_internal_frame_catalog.py` | 4 |
| `test_checkout_reuse.py` | 4 |
| `test_checkout_account.py` | 4 |
| `test_public_templates.py` | 3 |
| `test_manual_registration.py` | 3 |
| `test_management_crud_complete.py` | 3 |
| `test_artwork_journey.py` | 3 |
| `test_meeting_workflows.py` | 2 |
| `test_shirt_stock.py`, `test_purchase_to_kit.py`, `test_public_calendar.py`, `test_mediaframe_security.py`, `test_identity_hardening.py`, `test_coupon_usage_lifecycle.py` | 1 cada |

> Atualize esta tabela sempre que corrigir testes. O objetivo é voltar a ter a suíte toda verde, para que uma falha nova signifique um problema de verdade.

## 10.4 Testes de referência por assunto

| Assunto | Arquivos |
|---|---|
| Dois sorteios (adulto/infantil) | `test_two_raffles.py` |
| Inscrições "em breve" | `test_registration_coming_soon.py` |
| Acesso sem senha | `test_one_tap_access.py`, `test_participant_access.py`, `test_access_recovery.py` |
| Permissões | `test_permissions_split.py`, `test_granular_team_permissions.py`, `test_management_access.py` |
| Pagamentos e webhook | `test_payments.py`, `test_payment_recovery.py`, `test_payment_connection.py`, `test_payment_accounts.py`, `test_webhook_browser.py`, `test_raffle_online_payments.py` |
| Vagas e estoque | `test_confirmed_seat_capacity.py`, `test_shirt_stock.py`, `test_checkout_limits.py` |
| Cupons | `test_coupon_usage_lifecycle.py`, `test_coupon_editor_regressions.py`, `test_coupon_courtesy.py` |
| Devoluções | `test_refund_channels.py`, `test_addon_refunds.py` |
| Sorteio | `test_raffles.py`, `test_raffle_sellers.py`, `test_raffle_result.py`, `test_raffle_checkout_experience.py` |
| Financeiro | `test_finance_*.py`, `test_expense_status.py`, `test_reporting_finance.py`, `test_sponsorship_finance.py` |
| Patrocinadores | `test_sponsor*.py` |
| Credenciamento | `test_scanner_operations.py`, `scanner_ui.test.cjs` |
| Molduras | `test_team_frames.py`, `test_artwork_journey.py`, `test_mediaframe_security.py` |
| Documentos privados | `test_private_documents.py` |

## 10.5 Boas práticas

- Toda mudança de regra de negócio deve vir com teste novo ou ajuste do existente.
- Rode pelo menos os testes do assunto antes de publicar, e a suíte completa antes de mudanças grandes.
- Não use o banco de produção para testar; para pagamento real, use o perfil de homologação ([09](09-operacao-e-servidor.md#98-homologação)) ou um valor simbólico com devolução registrada pelo sistema.
