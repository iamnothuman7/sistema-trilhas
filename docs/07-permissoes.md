# 7. Permissões

Quem pode ver e fazer o quê na gestão. Código: `apps/core/permissions.py`, vínculos em `apps/identity/models.py` (`EventMembership`, `RoleChoices`), tela em `apps/identity/views_team.py`.

## 7.1 Conceitos

```mermaid
flowchart LR
  U[Usuário] -->|is_staff / is_superuser| ADM[Administrador<br/>acesso total]
  U --> M[EventMembership]
  M --> R[Papel role_code]
  M --> E[Evento<br/>vazio = todos os eventos]
  M --> P[permissions_json<br/>itens por aba]
  R -->|OWNER ou EVENT_MANAGER| TOT[acesso total ao escopo]
  P -->|perfil personalizado| G[ações liberadas item a item]
  R -->|sem itens salvos| D[itens padrão do papel]
```

- **Administrador** (`is_staff` ou `is_superuser`): acesso a tudo.
- **Vínculo** (`EventMembership`): usuário + papel + evento (ou **todos**, se o evento ficar vazio) + itens de permissão. Revogar marca `revoked_at`, não apaga.
- **Escopo por evento:** valem os vínculos globais e os do evento aberto. `accessible_events` lista só os eventos permitidos. Um evento proibido retorna 403/404 — nunca cai em outro evento sem avisar.

## 7.2 Papéis (`RoleChoices`)

| Código | Nome |
|---|---|
| `OWNER` | Proprietário Geral |
| `EVENT_MANAGER` | Gerente do Evento |
| `FINANCE` | Financeiro / Tesouraria |
| `REGISTRATION_AGENT` | Atendimento / Inscrições |
| `CHECKIN_AGENT` | Operador de Credenciamento |
| `LOGISTICS` | Logística / Quartos / Transporte |
| `CONTENT` | Conteúdo / Mídia / Molduras |
| `SAFETY` | Apoio de Segurança / Ocorrências |
| `CUSTOM` | Personalizado |

`OWNER` e `EVENT_MANAGER` (os "gerentes") têm tudo dentro do seu escopo.

## 7.3 Tela Equipe e Acessos

`/gestao/eventos/<id>/equipe/` (`gestao:team_management`). Só gerentes e administradores.

- Cria ou edita o acesso **para o evento selecionado**.
- Conta nova recebe senha gerada (`Trilha` + 8 caracteres), mostrada uma vez.
- Gerente de evento **não troca a senha de contas existentes**; só superusuário.
- Não é possível editar ou revogar a si mesmo, administradores ou (para quem não é administrador) outros gerentes.
- Ações auditadas: `TEAM_ACCESS_GRANTED`, `TEAM_ACCESS_EDITED` (com papel e permissões), `TEAM_ACCESS_REVOKED`.

### Perfis prontos (`ROLE_PRESETS`)

| Perfil | Papel gravado | O que libera |
|---|---|---|
| Administrador Total | `EVENT_MANAGER` | tudo |
| Vendedor de Ponto (PDV) | `REGISTRATION_AGENT` | painel; inscrições: ver, emitir, imprimir |
| Vendedor / Inscrições Balcão | `REGISTRATION_AGENT` | como PDV + ver catálogo, extras, camisetas, sorteio, ranking e molduras |
| Operador de Credenciamento (Portaria) | `CHECKIN_AGENT` | inscrições: ver e imprimir; credenciamento completo; sorteio: ver e buscar |
| Caixa / Financeiro | `FINANCE` | painel (ver, exportar); inscrições (ver, exportar); financeiro completo; patrocinadores (ver, valores); ver catálogo, extras, camisetas, sorteio e ranking |
| Fiscal de Pista / Apoio & Sorteio | `SAFETY` | credenciamento (scanner, busca); sorteio (ver, buscar, apurar); ver inscrições, ranking e molduras |
| Personalizado | `CUSTOM` | marcar item a item |

## 7.4 Abas e itens de permissão (`TAB_DEFINITIONS`)

| Aba | Código | Itens (código — rótulo) |
|---|---|---|
| Painel Geral | `dashboard` | `view` — Visualizar Métricas · `export` — Exportar Relatórios |
| Inscrições | `registrations` | `view` — Visualizar · `create` — Nova Inscrição / Emitir · `edit` — Editar Dados & Camiseta · `cancel` — Cancelar / Estornar Vendas · `print` — Imprimir Comprovante · `export` — Exportar CSV |
| Credenciamento | `checkin` | `scan` — Scanner QR · `search` — Busca Manual · `checkin` — Confirmar Check-in · `deliver_kit` — Entregar Kit / Camiseta · `deliver_addon` — Entregar Produtos Extras |
| Lotes & Cupons | `catalog` | `view` · `create` · `edit` — Editar Valores e Prazos · `delete` — Excluir Lotes |
| Produtos Extras | `addons` | `view` · `create` · `edit` — Editar Preço e Estoque · `delete` |
| Camisetas | `shirts` | `view` — Grade & Balanço · `adjust` — Lançar Entrada Fornecedor |
| Sorteio da Moto | `raffle` | `view` · `search` — Buscar Número / Ganhador · `draw` — Realizar Apuração · `export` — Exportar Lista / Globo · `config` — Configurar Regras & Prêmios |
| Equipes & Ranking | `rankings` | `view` · `unify` — Unificar Nomes de Equipes |
| Financeiro & Caixa | `finance` | `view` — Ver Saldo & Extrato · `view_expenses` — Ver Despesas · `add_expense` — Lançar Despesa · `pay_expense` — Dar Baixa em Despesa · `view_income` — Ver Receitas · `add_income` — Lançar Receita / Entrada · `refund` — Autorizar Estornos · `export` — Exportar Relatórios Financeiros |
| Patrocinadores | `sponsors` | `view` — Ver Patrocinadores · `edit` — Cadastrar e Editar · `receive` — Valores e Recebimentos · `delete` — Excluir Patrocinadores |
| Molduras Digitais | `frames` | `view` · `upload` — Cadastrar Molduras PNG · `delete` |

## 7.5 Como os itens viram acesso às telas

As telas checam "ações amplas" (`can_manage_event`); algumas operações checam também o item específico (`has_event_permission`).

| Ação ampla | Liberada por (perfil personalizado) | Telas |
|---|---|---|
| `registrations` | qualquer item de Inscrições **ou** de Ranking | inscrições, ranking |
| `checkin` | qualquer item de Credenciamento | credenciamento |
| `finance` | qualquer item de Financeiro | visão financeira, relatórios, financeiro do sorteio |
| `finance_expenses` | `view_expenses`, `add_expense` ou `pay_expense` | despesas, fornecedores |
| `finance_income` | `view_income` ou `add_income` | entradas e transferências (lançar exige `add_income`) |
| `catalog` | qualquer item de Lotes, Extras ou Camisetas | catálogo, extras, camisetas |
| `content` | qualquer item de Molduras | molduras, aparência |
| `sponsors` | qualquer item de Patrocinadores | ver patrocinadores, banco, interessados |
| `sponsors_edit` | `sponsors.edit` | criar, editar, vincular, interessados |
| `sponsors_finance` | `sponsors.receive` | acordo, recebimento, estorno, histórico |
| `sponsors_delete` | `sponsors.delete` | excluir (e `receive`, se houver valor ou pagamento) |
| `events`, `team`, `audit` | **nunca** para perfil personalizado | configurar evento, **telas do sorteio**, equipe, auditoria |

Itens conferidos individualmente: `checkin.checkin`, `checkin.deliver_kit` / `deliver_addon`, `finance.add_expense`, `finance.pay_expense` (na lista), `finance.add_income`, `finance.export`, `registrations.create`, `registrations.edit`, `registrations.cancel`, `registrations.export`.

> **Importante:** como o sorteio usa a ação `events`, **as telas do sorteio só abrem para gerentes e administradores** (exceto o financeiro do sorteio, que usa `finance`). Os itens da aba "Sorteio da Moto" hoje não liberam essas telas para perfis personalizados. Vários itens (como `refund`, `catalog.delete`, `shirts.adjust`, `raffle.draw`) não são conferidos individualmente: o acesso é decidido pela ação ampla.

Regras especiais:

- **Mercado Pago:** só superusuário ou vínculo `OWNER` global altera a conta (`apps/payments/connection.py`). Gerentes, financeiro e personalizados podem ver.
- **Fornecedores** são compartilhados entre eventos: editar exige acesso financeiro a todos os eventos da organização.
- **Métricas de acesso** e **Recuperar acesso**: só administradores (a recuperação, só superusuário).
- **Criar evento:** administrador ou vínculo global de proprietário/gerente.
- **Perfil personalizado sem nenhum item marcado** não tem acesso amplo (corrigido em `6307e6f`).
- Registrar recebimento de patrocínio provavelmente exige também algum item de Financeiro (a função `lock_sponsorship` confere `finance`) — **a confirmar** em teste.

## 7.6 Papéis sem itens salvos

Se o vínculo não tem itens salvos, valem os itens padrão do papel (`get_user_event_permissions`):

| Papel | Itens padrão |
|---|---|
| `REGISTRATION_AGENT` | painel (ver, exportar); inscrições completo; credenciamento completo; ranking |
| `CHECKIN_AGENT` | painel (ver); credenciamento completo |
| `FINANCE` | painel (ver, exportar); inscrições (ver, exportar); financeiro completo; patrocinadores (ver, valores) |
| `CONTENT` | painel (ver); molduras completo; patrocinadores (ver, editar) |
| `SAFETY` | credenciamento (scanner, busca); sorteio (ver, buscar, apurar) |
| `LOGISTICS` | painel (ver) |

> Caso de borda a confirmar: um papel não personalizado salvo com **todas** as caixas desmarcadas pode receber os itens padrão em uma checagem e nenhum acesso em outra (`can_manage_event` × `get_user_event_permissions`).

## 7.7 Regra de perfis antigos (antes da separação de nov/2026)

Em 30/11/2026 (`92a234e`) entraram a aba **Patrocinadores** e a separação do **Financeiro em despesas e receitas**. Para não tirar acesso de ninguém, `saved_before_permission_split` (`apps/core/permissions.py`) trata como **perfil antigo** o vínculo personalizado que tem itens salvos, mas **não tem a chave `sponsors`** (a tela nova sempre grava todas as abas).

Para um perfil antigo:

| Se o perfil tinha… | Passa a ter |
|---|---|
| qualquer item de Financeiro | o financeiro inteiro para ver: despesas, receitas e lançar entradas (`view_expenses`, `view_income`, `add_income`). `add_expense` e `pay_expense` continuam só se estavam marcados |
| Financeiro **ou** Molduras | ver Patrocinadores |
| Molduras | cadastrar/editar e excluir patrocinadores |
| Financeiro | valores e recebimentos de patrocinadores |

**Ao salvar o perfil de novo na tela Equipe e Acessos**, a chave `sponsors` passa a existir e valem as regras novas, item a item. Teste: `tests/test_permissions_split.py::test_profile_saved_before_split_keeps_old_access`.
