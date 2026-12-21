# 6. Gestão (painel da organização)

O painel fica em `/gestao/`. As rotas estão em `apps/core/urls_gestao.py` (todos os nomes começam com `gestao:`), o menu lateral em `frontend/templates/gestao/base_gestao.html` e as regras de acesso em `apps/core/permissions.py` ([07](07-permissoes.md)).

## 6.1 Como a gestão funciona

- **Login:** `/login/`. Só entra quem é administrador (`is_staff`/`is_superuser`) ou tem um vínculo de equipe ativo (`EventMembership`).
- **Evento selecionado:** quase tudo é por evento. O seletor no topo (`gestao:switch_event`, `apps/core/management_navigation.py`) guarda a escolha na sessão. Só o banco de patrocinadores e a auditoria aceitam "Todos os eventos".
- **Toda tela tem uma regra de acesso.** O decorador `@management_required` procura a view em `VIEW_ACTIONS`; uma view sem regra retorna 403 ("Operação sem política de acesso definida").
- **Navegação htmx:** o conteúdo troca sem recarregar a página; depois de salvar, a página é recarregada por inteiro.
- **Cadastros com versão:** edições conferem a versão do registro para recusar abas desatualizadas. Exclusões arquivam (com restauração) em vez de apagar, e as correções financeiras geram lançamentos de compensação.
- Itens do menu aparecem só para quem tem a permissão correspondente.

## 6.2 Módulos

### Geral

| Menu | Rota | Nome | O que faz |
|---|---|---|---|
| Painel | `/gestao/` | `dashboard` | indicadores do evento (inscrições, vagas, bruto, recebido, taxas, despesas, líquido, camisetas, patrocínios); últimos pedidos (com permissão de financeiro ou inscrições) e últimos check-ins (com permissão de credenciamento). Pedidos de teste não entram |
| Como usar | `como-usar/` | `usage_guide` | guia de uso interno (`gestao/usage_guide.html`) |
| Métricas de acesso | `metricas/` | `analytics` | visitas ao site por período, dispositivo, navegador e origem (Instagram, WhatsApp etc.). **Só administradores** |
| Auditoria | `auditoria/` | `audit_log` | histórico de ações (veja 6.3) |
| Recuperar acesso | `acessos/` | `access_recovery` | **só superusuário**: busca a conta e gera link de nova senha (uso único, 72 h) para enviar pelo WhatsApp; não gera para si mesmo; auditado |
| Integrações > Mercado Pago | `integracoes/mercado-pago/` | `mercadopago_connection` | conta recebedora (rascunho → verificar → ativar). Só proprietário global ou superusuário altera |
| Integrações > Taxas | `integracoes/mercado-pago/taxas/` | `mercadopago_fees` | repasse de taxas ao comprador, simulador e conferência taxa prevista × real |

### Eventos

| Rota | Nome | O que faz |
|---|---|---|
| `eventos/` | `event_list` | lista de eventos |
| `eventos/novo/` | `event_create` | cria evento em **rascunho** com tema padrão (administrador ou vínculo global de proprietário/gerente) |
| `eventos/<id>/` | `event_detail` | "Configurações" do evento |
| `eventos/<id>/editar/` | `event_edit` | dados, datas, janela de inscrições, status, chave **"Inscrições em breve (bloqueadas)"**, termos |
| `eventos/<id>/aparencia/` | `event_appearance` | cores, banner, logo, capa 16:9, imagem quadrada |
| `eventos/<id>/duplicar/` | `event_duplicate` | copia tema, produtos, variantes, lotes e blocos com datas +365 dias, como rascunho (sem inscrições nem pagamentos) |
| `eventos/<id>/excluir/`, `restaurar/` | `event_remove`, `event_restore` | excluir arquiva; restaurar volta como rascunho |

### Inscrições

| Rota (`eventos/<id>/inscricoes/…`) | Nome | O que faz |
|---|---|---|
| `` | `registration_list` | busca por nome, telefone, equipe, cidade, número ou CPF; filtros por situação; `?removed=1` mostra as arquivadas; 40 por página |
| `<inscrição>/` | `registration_detail` | ficha: direitos, termos, entregas, devoluções, pedidos de extras |
| `<inscrição>/status/` | `registration_change_status` | muda situação; bloqueia em pedido pago (use devolução), pedido em aberto ou ativação sem pagamento |
| `<inscrição>/editar/` | `registration_edit` | edita dados e camiseta |
| `<inscrição>/devolucao/` | `registration_refund` | registra devolução ([04](04-inscricoes-e-pagamentos.md#410-devoluções)) |
| `<inscrição>/remover/` | `registration_remove` | arquiva **reserva não paga** e libera a vaga; recusa se houver qualquer dinheiro |
| `manual/` | `manual_registration_create` | inscrição manual |
| `<inscrição>/recebimento/` | `manual_registration_payment` | confirma recebimento manual (financeiro) |
| `<inscrição>/renovar-acesso/` | `manual_registration_renew_link` | novo link de acesso de uso único |
| `<inscrição>/foto/` | `registration_art` | foto do piloto confirmado com a moldura oficial |
| `zerar-testes/` | `reset_test_data` | apaga dados de teste de um evento (digitar `ZERAR`); recusa se houver dinheiro real |

Devoluções também em `financeiro/devolucoes/<id>/conferir/` (`refund_channel_review`), `financeiro/adicionais/<pedido>/devolucao/` (`addon_order_refund`) e `sorteio/pedidos/<pedido>/devolucao/` (`raffle_order_refund`).

Exportações: `exportar/inscritos/` (`export_participants`) e `exportar/financeiro/` (`export_financial`).

### Catálogo (Inscrições / Ofertas)

`apps/catalog/views_management.py`, `views_stock.py`:

| Rota (`eventos/<id>/…`) | Nome | O que faz |
|---|---|---|
| `catalogo/` | `catalog` | produtos (modalidades), lotes e cupons ativos |
| `catalogo/<tipo>/novo/`, `catalogo/<tipo>/<id>/editar/` | `catalog_create`, `catalog_edit` | tipos: `produto`, `lote`, `adicional`, `tamanho` (camiseta), `cupom` |
| `catalogo/lotes/<lote>/remover/` | `lot_remove` | lote sem pedidos é apagado; lote usado é desativado |
| `catalogo/excluidos/` | `catalog_trash` | lixeira com restauração |
| `catalogo/<tipo>/<id>/excluir|restaurar/` | `catalog_remove`, `catalog_restore` | |
| `produtos-extras/` | `addons` | produtos extras, preço e estoque |
| `camisetas/` | `shirt_stock` | estoque por tamanho: total, reservadas, confirmadas, entregues |

### Sorteio

Telas em `eventos/<id>/sorteio/…`, com seletor **Adulto / Infantil** no topo. Descritas em [05 – Sorteios](05-sorteios.md#59-telas-do-sorteio-na-gestão). O menu mostra "Sorteio da moto" quando o evento tem sorteio.

### Ranking de equipes e cidades

`eventos/<id>/ranking/` (`ranking_management`, `apps/events/views_rankings.py`):

- O ranking conta cada inscrição ativa e paga uma vez, por equipe (`team_name`) e por cidade/UF.
- Nomes são comparados sem acento, maiúsculas ou espaços; nomes parecidos **não** são unidos automaticamente.
- A gestão cria apelidos (`TeamAlias`, `CityAlias`) para unificar grafias. Tudo auditado.
- O site mostra os 10 primeiros.

### Patrocinadores

`apps/events/views_sponsors.py`, `views_sponsor_leads.py`:

| Rota | Nome | O que faz |
|---|---|---|
| `patrocinadores/` | `sponsor_bank` | **banco de marcas** reutilizável entre eventos (`SponsorProfile`); editar a marca atualiza todas as participações |
| `patrocinadores/novo/`, `<id>/editar/`, `excluir/`, `restaurar/` | `sponsor_profile_*` | cadastro da marca; nome duplicado (inclusive arquivado) é recusado |
| `eventos/<id>/patrocinadores/` | `sponsor_list` | participações no evento, agrupadas por cota (Ouro, Prata, Bronze, outras, sem vínculo), com situação do pagamento e observações do acordo |
| `…/novo/`, `…/vincular/` | `sponsor_create`, `sponsor_link` | nova participação ou vincular marca existente |
| `…/<id>/`, `…/<id>/editar/` | `sponsor_detail`, `sponsor_edit` | ficha (logo, cota, Instagram, WhatsApp, público/oculto) |
| `…/<id>/acordo/` | `sponsor_agreement` | valor combinado, vencimento e observações |
| `…/<id>/receber/` | `sponsor_receipt` | registra recebimento (entra no caixa como `RECEITA_PATROCINIO`) |
| `…/<id>/recebimentos/<pag>/reverter|editar/` | `sponsor_reversal`, `sponsor_payment_edit` | estorno ou correção do recebimento |
| `…/<id>/excluir|restaurar/` | `sponsor_remove`, `sponsor_restore` | arquiva (fica oculto no site) |
| `…/interessados/` | `sponsor_leads` | **interessados e visitas**: contato, endereço, próxima visita, situação (a contatar, visita agendada, em negociação, confirmado, não confirmado, recusou), valores de edições anteriores |
| `…/interessados/<id>/confirmar/` | `sponsor_lead_convert` | converte o interessado em participação (não pública, sem pagamento) |
| `…/marcas/<marca>/historico/` | `sponsor_history` | histórico de edições anteriores (não conta como receita atual) |

Situações de pagamento exibidas: Valor a definir, Apoio sem cobrança, Quitado, Em atraso, Pago parcialmente, A receber, Excluído. Logos são convertidas para prévia WebP (até 800 px).

### Financeiro

Detalhado em [08 – Financeiro](08-financeiro.md). Rotas principais (`eventos/<id>/financeiro/…`): visão geral (`finance`), despesas (`add_expense`, `expense_edit`, `expense_status`, `expense_pay`, `expense_void`, `expense_remove`…), entradas e transferências (`movement_list`, `movement_create`…), fornecedores (`vendor_list`…), documentos privados (`private_document_download`).

### Relatórios

`eventos/<id>/relatorios/` (`reports`, `apps/reporting/views.py`; permissão financeira). Exportações CSV (UTF-8, separador `;`, protegidas contra fórmulas) por `?export=`: `participants`, `financial`, `orders`, `expenses`, `checkins`, `benefits`, `deliveries`, `sponsorships`, `sponsor_receipts`, `extras`, `raffle`, agregados (`statuses`, `categories`, `shirts`, `teams`, `cities`, `daily`), `summary` e `all` (ZIP com `LEIA-ME.txt`). Cada exportação é auditada.

### Credenciamento (dia do evento)

`eventos/<id>/credenciamento/` (`credenciamento`, template `gestao/credenciamento/scanner.html`, script `frontend/static/js/scanner.js`). Mais em `docs/OPERACAO_SCANNER.md`.

- Mostra confirmados, presentes, pendentes e os últimos 10 check-ins.
- **Leitura do QR** pela câmera (traseira preferida), com o leitor nativo do navegador ou jsQR. Exige HTTPS. Botão **"Tirar foto do QR"** usa a câmera nativa (aceita fotos do iPhone HEIC/24 MP); dentro do WhatsApp/Instagram orienta abrir no Safari/Chrome.
- **Busca manual** por número da inscrição ou nome (mín. 2 letras).
- APIs: `credenciamento/lookup-api/` (consulta), `confirm-api/` (check-in), `deliver-benefit-api/` (entrega).
- **Check-in** só com inscrição paga, termos aceitos e credencial válida; não registra duas vezes.
- **Entregas** separadas do check-in: produto extra, kit, camiseta, refeição, acesso à pista, troféu, medalha; aceita entrega parcial; não entrega duas vezes.
- QR de outro evento é recusado.

### Molduras

| Rota | Nome | O que faz |
|---|---|---|
| `eventos/<id>/molduras/` | `frames` | prévia da moldura oficial; envio e exclusão de molduras PNG próprias (não usadas pelo estúdio atual) |
| `…/molduras/oficiais/` | `official_frame_preview` | estúdio oficial em modo interno |
| `…/molduras/equipes/` | `team_frame_editor` | arte por equipe, com sugestões das equipes confirmadas (nada é gravado no servidor) |

### Equipe e Acessos

`eventos/<id>/equipe/` (`team_management`, `apps/identity/views_team.py`). Detalhes em [07 – Permissões](07-permissoes.md#73-tela-equipe-e-acessos).

## 6.3 Auditoria

- Modelo `AuditLog` (`apps/core/models.py`): quem, quando, IP, evento, ação, entidade, diferenças e motivo. Não pode ser editado nem apagado (nem pelo admin do Django).
- Tela `gestao:audit_log`: busca por ação, e-mail, tipo, ID ou motivo; 40 por página. Só administradores e proprietário/gerente; não administradores veem apenas os próprios eventos.
- Exemplos de ações registradas: `EVENT_CREATED`, `EVENT_UPDATED`, `REGISTRATION_STATUS_CHANGED`, `MANUAL_PAYMENT_CONFIRMED`, `EXPENSE_*`, `MANUAL_MOVEMENT_*`, `VENDOR_*`, `SPONSOR_PAYMENT_*`, `TEAM_ACCESS_*`, `ACCESS_LINK_GENERATED`, `MP_CONNECTION_ACTIVATED`, `PAYMENT_FEE_POLICY_UPDATED`, `PRIVATE_DOCUMENT_DOWNLOADED`, `EXPORT_*`, `ORDER_CODE_LOGIN`, `CHECKOUT_ACCOUNT_ONE_TAP`.

## 6.4 O que existe no código, mas não tem tela

- **Expedições** (`apps/expeditions`): dias, quartos, transporte — só pelo admin do Django; a rota `/gestao/eventos/<id>/expedicao/` retorna 404 (há teste garantindo isso).
- **Comunicações** (`apps/communications`): fila de notificações.
- **Registros de pista e ocorrências** (`apps/operations`: `FieldRecord`, `OccurrenceRecord`).
- **Admin do Django** em `/admin/`, para uso técnico.

## 6.5 Pontos de atenção encontrados no código

Comportamentos atuais que merecem revisão (não alteram esta documentação até serem corrigidos):

| Ponto | Onde | Efeito |
|---|---|---|
| `PermissionDenied` usado sem importar | `apps/registrations/views_management.py` (editar e devolver inscrição) | quem não tem o item vê erro 500 em vez de "acesso negado" |
| Entrega de camiseta confere `"SHIRT"`, mas o tipo é `CAMISETA` | `apps/core/views_gestao.py` (linha ~584) | entregar camiseta exige o item "Entregar Produtos Extras" em vez de "Entregar Kit / Camiseta" |
| "Zerar testes" confere a ação `delete` em Inscrições, que não existe | `views_cleanup.py` | na prática só administradores conseguem |
| Rótulo "DIGITAL" para papel e vendedor no PDF do globo | `apps/events/raffle_pdf.py` | rótulo impreciso |
| Patrocinadores ordenados pelo texto da cota | página pública | ordem Bronze, Ouro, Prata |
| Sorteio infantil não pode ser criado pela tela | `apps/events/forms_raffles.py` | precisa de ajuste técnico em evento novo |
| `sync_trilhao_2027` usa datas 20–21/03/2027 e outro local; `configure_third_trilhao_2027` usa 19–21/03/2027 no Mix Mateus | comandos | rodar um depois do outro sobrescreve; datas oficiais **a confirmar** |
