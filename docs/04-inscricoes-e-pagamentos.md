# 4. Inscrições e pagamentos

O caminho completo de um pedido: da escolha da modalidade até o dinheiro no caixa e a credencial liberada. Inclui reservas, vagas, lotes, cupons, produtos extras, Mercado Pago, devoluções e a divisão do caixa por tipo.

## 4.1 Fluxo do pedido

```mermaid
flowchart TD
  A[Página do evento<br/>Inscrever-se] --> B{Inscrições abertas?<br/>Event.is_registration_open}
  B -- não --> B1[Mensagem 'Inscrições liberadas em breve. Aguarde!'<br/>ou 'fechadas']
  B -- sim --> C[Formulário: comprador, participantes,<br/>modalidade, camiseta, extras, números, cupom, termos]
  C --> D[reserve_order<br/>apps/checkout/reservations.py]
  D -->|pedido RESERVED<br/>reservas de 35 min| E[Tela de pagamento<br/>Pix ou cartão]
  E --> F[process_payment_attempt<br/>cria ChargeAttempt]
  F -->|pedido AWAITING_PAYMENT| G[Mercado Pago]
  G -->|webhook assinado| H[reconcile_payment<br/>apps/payments/services.py]
  G -.->|consulta a cada 30 min<br/>reconcile_mercadopago| H
  H -->|approved| I[Pedido PAID<br/>vagas confirmadas<br/>lançamentos no caixa<br/>inscrição ACTIVE<br/>números do sorteio emitidos<br/>conta do comprador]
  H -->|algo não bate| R[PAID_NEEDS_REVIEW<br/>revisão da organização]
  E -->|não pagou no prazo| X[expire_checkout_orders<br/>pedido EXPIRED, reservas liberadas]
  I --> J[Tela de resultado:<br/>Acessar minha conta → molduras, credencial]
```

## 4.2 Estados do pedido (`apps/checkout/models.py`, `OrderStatus`)

| Estado | Rótulo | Quando acontece |
|---|---|---|
| `RESERVED` | Vaga reservada (aguardando pagamento) | pedido criado |
| `AWAITING_PAYMENT` | Cobrança gerada | Pix ou cartão enviado ao Mercado Pago |
| `PAID` | Pagamento confirmado | pagamento aprovado e tudo conferido |
| `PAID_NEEDS_REVIEW` | Pago com necessidade de revisão | dinheiro entrou, mas o sistema não liberou sozinho (vaga esgotada, pedido já expirado, divergência, pedido de teste, mediação) |
| `EXPIRED` | Expirado | prazo de pagamento venceu |
| `CANCELED` | Cancelado | cancelado sem pagamento |
| `PARTIALLY_REFUNDED` / `REFUNDED` | Reembolso parcial / integral | devolução registrada ou estorno no Mercado Pago |
| `DRAFT`, `PARTIALLY_PAID` | — | existem no modelo, mas nenhum fluxo atual os usa |

O código do pedido (`merchant_reference`) indica o tipo:

| Prefixo | Tipo |
|---|---|
| `TM-<edição>-<6 caracteres>` | inscrição (pode levar extras e números junto) |
| `EX-…` | só produtos extras, comprados depois da inscrição |
| `SO-…` | só números do sorteio, comprados depois da inscrição |

Os **6 últimos caracteres** do código são usados no acesso por CPF + código ([03](03-site-publico.md#acesso-por-cpf--código-do-pedido)).

## 4.3 Criação do pedido

Rota: `/checkout/inscricao/<slug-do-evento>/` (`checkout:start_registration`, `apps/checkout/views.py`).

1. **Inscrições abertas?** `Event.is_registration_open` exige evento `PUBLISHED`, chave **"Inscrições em breve (bloqueadas)"** (`Event.registration_coming_soon`) desligada e data atual entre `registration_opens_at` e `registration_closes_at`.
2. **Limites de abuso:** 30 envios por IP e 10 por e-mail a cada 15 min; até 60 participantes por IP e 40 por comprador por hora.
3. **Formulário** (`frontend/templates/checkout/registration_form.html`, `frontend/static/js/registration.js`):
   - **Seus dados** (comprador) preenchidos uma vez. A opção **"Eu também vou participar"** vem marcada: os dados do comprador viram o 1º participante.
   - Quem compra para outra pessoa desmarca a opção e preenche o piloto.
   - **Grupo:** "Adicionar participante", até **20 participantes por pedido** (`CHECKOUT_MAX_PARTICIPANTS`).
   - Por participante: modalidade/lote, camiseta, cidade, equipe, veículo.
   - Produtos extras, números extras de cada sorteio, cupom.
   - **Aceite dos termos** obrigatório.
4. **Regra do CPF:** cada CPF só pode ter **uma inscrição viva por evento** (reservada ou ativa), inclusive dentro do mesmo grupo. Garantido também no banco (`unique_live_registration_cpf_event`). Quando uma reserva expira, o CPF é liberado.
5. `reserve_order` cria o pedido, as linhas, as inscrições em `RESERVED` e as reservas de estoque.

## 4.4 Reservas, vagas e lotes

- Prazo de reserva: **35 minutos** (vagas, camisetas, produtos extras, números). No Pix, o pedido é estendido até o vencimento do Pix (mínimo 31 min) + 2 min.
- **Vagas do evento e do lote contam só inscrições confirmadas (pagas).** Pedido aguardando pagamento **não ocupa vaga**. Por isso, se o lote esgotar enquanto alguém ainda está pagando, esse pagamento cai em `PAID_NEEDS_REVIEW` e precisa de decisão da organização (devolver ou abrir vaga).
- **Camisetas, produtos extras e números do sorteio** ficam reservados durante o checkout (reservado + confirmado).
- Recursos controlados (`CapacityResource`, `apps/catalog/models.py`): vagas do evento (`EVENT_OVERALL` = `max_attendees`), por lote (`LOT_TOTAL`), por tamanho de camiseta (`SHIRT_SIZE`), por produto extra (`ADDON_TOTAL`), por sorteio (`RAFFLE_TOTAL`) e leitos (`HOTEL_BEDS`).
- Estados de reserva (`CapacityHold`): `ACTIVE` (checkout em andamento), `COMMITTED` (pago), `EXPIRED`, `RELEASED`, `RETAINED` (camiseta entregue, não volta ao estoque).

### Lotes e modalidades (`apps/catalog/models.py`, `apps/catalog/offers.py`)

- **Produto** = modalidade (`ProductKind`): `PILOTO` (Piloto Completo), `INFANTIL` (Piloto Infantil), `ACOMPANHANTE`, `APOIO`, `EXPEDICAO_VIP`. No 3º Trilhão estão em uso **Piloto (R$ 120)** e **Piloto Infantil (R$ 100, 100 vagas)**.
- **Lote** = preço e janela de venda: `price_cents`, `opens_at`, `closes_at`, `max_quantity`, `current_sold`, `priority`, `active`. Aparece no site se estiver ativo, dentro da janela e não esgotado, por ordem de prioridade.
- Lotes podem ser removidos sem perder o histórico (`gestao/catalog/lot_remove.html`).
- A modalidade fica gravada na linha do pedido (`item_snapshot_json["kind"]`) e decide **em qual sorteio** sai o número grátis ([05](05-sorteios.md)).
- O tipo de veículo é um campo separado da inscrição: UTV, Moto, Quadriciclo, Infantil, Moto de rua, 4x4.

### Camisetas (`apps/catalog/stock.py`)

- Estoque por tamanho (variante). Tamanho **sem total cadastrado vende sem limite**; cadastre as quantidades reais.
- Ao salvar o total, os contadores são recalculados a partir das inscrições válidas; o total não pode ficar menor que reservados + confirmados.
- Troca de tamanho na edição da inscrição move a reserva.
- Camiseta entregue não volta ao estoque, mesmo se a inscrição for cancelada.

## 4.5 Cupons (`apps/catalog/models.py` `Coupon`, `apps/checkout/coupons.py`)

- Código único por evento; tipo **percentual** ou **valor fixo**; limite de usos; validade; ativo/inativo.
- Código inválido, desativado, vencido ou esgotado **interrompe** o pedido com mensagem (nunca cobra o preço cheio sem avisar).
- O cupom vale **só para o valor das inscrições**. Números extras do sorteio e produtos extras são sempre pagos. Se o pedido tem mais de uma inscrição, o desconto é rateado entre elas.
- O desconto é **por pedido**: um cupom de R$ 120,00 cobre uma inscrição de R$ 120,00; a segunda inscrição do mesmo pedido é cobrada.
- O botão **Aplicar cupom** do formulário mostra o desconto antes do envio (`coupon_preview`, com limite de tentativas); o envio confere tudo de novo.
- **Cortesia (patrocinador ou convidado):** quando o cupom cobre tudo, `confirm_coupon_covered_order` confirma na hora, sem Mercado Pago e sem lançamento no caixa. O pedido vai direto para o resultado com comprovante em PDF, QR Code, número grátis do sorteio e conta. Um total zerado sem cupom não é confirmado sozinho.
- Para cancelar uma cortesia: **Cancelar inscrição por cupom** (lista ou ficha da inscrição). Libera a vaga e o uso do cupom, e bloqueia QR Code e números. Não há devolução de dinheiro.
- O código pode ser renomeado depois de usado: cada pedido guarda o código e o desconto da época.
- Pedido expirado ou cancelado **sem nenhum dinheiro** devolve o uso do cupom uma única vez.
- O campo `max_per_buyer` existe, mas não é aplicado pelo código atual.

## 4.6 Produtos extras (boné, copo etc.)

- Modelo `AddOn` (`apps/catalog/models.py`): título, imagem, preço, quantidade máxima, ativo.
- Compra **junto com a inscrição** (fica com o 1º participante) ou **depois**, pela área do participante em `/checkout/inscricao/<id>/extras/` (`checkout:registration_addons`) — exige inscrição paga; pedido `EX-`.
- Ao pagar, vira um direito (`Entitlement` do tipo adicional) entregue no credenciamento pelo mesmo QR.
- O estoque é conferido já na inscrição.

## 4.7 Números extras do sorteio no pedido

Detalhados em [05 – Sorteios](05-sorteios.md). Resumo:

- Na inscrição, um campo por sorteio (adulto e infantil), até 50 números por sorteio; os do sorteio infantil ficam com a 1ª criança do pedido.
- Depois, em `/checkout/inscricao/<id>/sorteio/` (`checkout:raffle_numbers`), com aceite do regulamento; pedido `SO-`.
- Nenhuma cobrança com números extras é aceita a menos de 35 minutos do sorteio.

## 4.8 Mercado Pago

### Pagamento

- Rotas: `/checkout/pedido/<id>/` (opções), `/pagar/` (envio), `/aguardando/` (espera do Pix com contagem regressiva), `/status-api/` (consulta da tela), `/consultar-pagamento/` (botão "já paguei", no máximo 1 vez a cada 30 s), `/resultado/`.
- **Pix:** gera QR Code e código copia-e-cola, com vencimento (`PIX_EXPIRES_MINUTES`, padrão 30; mínimo efetivo 31 min).
- **Cartão:** formulário seguro do Mercado Pago (o número do cartão não passa pelo servidor), de 1 a 12 parcelas conforme a configuração.
- Cada tentativa (`ChargeAttempt`) usa chave de idempotência; não é possível abrir duas cobranças simultâneas para o mesmo pedido.
- Pedido de valor zero não gera cobrança online; precisa de confirmação pela organização.
- Erros de rede ou do Mercado Pago deixam a tentativa como **"em conciliação" (`UNKNOWN`)**, nunca como recusada: a conferência automática resolve depois.

Estados da tentativa (`ChargeState`): `NEW`, `SENT`, `PENDING`, `SUCCEEDED`, `FAILED`, `UNKNOWN`, `CANCELED`.

### Taxas repassadas (`apps/payments/fees.py`)

Tela *Gestão > Integrações > Mercado Pago > Taxas* (`/gestao/integracoes/mercado-pago/taxas/`). Permite repassar a taxa ao comprador, separado para Pix e cartão, com tabela de parcelas. O sistema calcula o valor bruto para que o líquido seja o preço dos itens e assina essa cotação (válida por 30 min). As taxas cadastradas são referência; o caixa usa a tarifa real informada pelo Mercado Pago. Os campos de comissão para outra conta são só cadastro (sem cobrança nem transferência).

### Conexão e contas (`apps/payments/connection.py`, `gateway_config.py`)

- Tela *Gestão > Integrações > Mercado Pago* (`/gestao/integracoes/mercado-pago/`). **Só o proprietário global ou superusuário** altera; o perfil financeiro pode ver.
- Passos: salvar rascunho → verificar (consulta a conta, sem cobrar) → ativar (com as confirmações de conta, ambiente e webhook).
- As credenciais são gravadas **cifradas** no banco. Produção aceita só credenciais reais; homologação, só de teste.
- **Uma conta ativa por vez**, mas cada cobrança fica presa à conta que a criou: consultas, webhooks e devoluções das cobranças antigas continuam usando a conta original. Mantenha o acesso à conta antiga enquanto houver pagamentos dela em andamento.
- Verificação pelo terminal: `manage.py check_mercadopago [--verify-account]`.

### Webhook assinado (`apps/payments/views.py`)

- Endereço: `/integracoes/mercadopago/webhook/` (`payments:webhook`). `GET` mostra só uma página informativa; o processamento é por `POST`.
- Conferências: `data.id` numérico, cabeçalho `x-request-id`, assinatura `x-signature` (`ts=…,v1=…`) validada por **HMAC-SHA256** com o segredo do webhook, idade máxima de 15 min (`MP_WEBHOOK_MAX_AGE_SECONDS`), corpo até 64 KB, só notificações do tipo `payment`.
- **Deduplicação:** cada notificação gera um `ProviderEvent` com chave única; repetidas respondem "já processado".
- O conteúdo do webhook **nunca é confiado**: o sistema sempre relê o pagamento na API do Mercado Pago antes de agir.
- Respostas: 401 (assinatura inválida), 400 (notificação inválida), 422 (não conciliado), 503 (integração indisponível).

### Conciliação (`reconcile_payment`, `apps/payments/services.py`)

Confere referência, conta recebedora, ambiente, moeda BRL, valor (itens + taxa repassada) e meio de pagamento. Cada pagamento do Mercado Pago gera um único `PaymentTransaction`, o que impede efeito em dobro.

| Status no Mercado Pago | Efeito |
|---|---|
| `approved` | lançamentos no caixa, confirmação das vagas, pedido `PAID`, inscrições ativas, extras e números emitidos, conta do comprador criada. Se algo não bater: `PAID_NEEDS_REVIEW` |
| `pending`, `in_process`, `authorized` | tentativa `PENDING` |
| `rejected` / `cancelled` | tentativa `FAILED` / `CANCELED`; o pedido continua podendo ser pago até vencer |
| `refunded`, `charged_back` | pedido `REFUNDED` ou `PARTIALLY_REFUNDED`, inscrições suspensas, vagas liberadas |
| `in_mediation` | `PAID_NEEDS_REVIEW` e inscrições suspensas |

### Tarefas automáticas

| Comando | Frequência em produção | O que faz |
|---|---|---|
| `expire_checkout_orders [--limit N]` | a cada 10 min | pedidos `RESERVED`/`AWAITING_PAYMENT` vencidos viram `EXPIRED`; libera reservas, cancela inscrições reservadas, devolve uso de cupom. Não chama o Mercado Pago. Também roda "de carona" quando alguém abre a inscrição ou o pagamento |
| `reconcile_mercadopago [--limit N] [--charge-id UUID]` | a cada 30 min | reconsulta tentativas `SENT`, `PENDING` ou `UNKNOWN`. Nunca cria cobrança |

Agendamento: veja [09](09-operacao-e-servidor.md#92-tarefas-automáticas-cron).

## 4.9 Caixa separado por tipo

Ao aprovar um pagamento, a receita é dividida em lançamentos (`FinancialEntry`) conforme as linhas do pedido (`_ledger_split`, `apps/payments/services.py`):

| Linha do pedido | Lançamento de receita | Lançamento de estorno |
|---|---|---|
| Inscrição | `RECEITA_INSCRICAO` | `REEMBOLSO` |
| Produto extra | `RECEITA_ADICIONAL` | `REEMBOLSO` |
| Números do sorteio | `RECEITA_SORTEIO`, com o sorteio indicado (adulto e infantil em separado) | `ESTORNO_SORTEIO` |
| Recebimento manual | `RECEITA_MANUAL` | — |

A taxa repassada e as sobras de arredondamento vão para o grupo de maior valor. A tarifa real do Mercado Pago entra como `TAXA_MERCADO_PAGO`. Mais em [08 – Financeiro](08-financeiro.md).

## 4.10 Devoluções

**O sistema não envia dinheiro.** Ele registra devoluções feitas fora dele ou confirma as feitas no Mercado Pago.

Telas (gestão):

| Rota | Nome | Uso |
|---|---|---|
| `eventos/<id>/inscricoes/<inscrição>/devolucao/` | `gestao:registration_refund` | devolução de inscrição |
| `eventos/<id>/financeiro/adicionais/<pedido>/devolucao/` | `gestao:addon_order_refund` | devolução de produtos extras |
| `eventos/<id>/sorteio/pedidos/<pedido>/devolucao/` | `gestao:raffle_order_refund` | devolução de números do sorteio |
| `eventos/<id>/financeiro/devolucoes/<devolução>/conferir/` | `gestao:refund_channel_review` | classificar devoluções antigas sem canal |

Canais (`apps/registrations/refund_channels.py`):

- **Transferência externa:** registra dinheiro já devolvido; exige valor integral, data, referência e motivo (mín. 10 caracteres). Cria a devolução e o lançamento de estorno, marca o pedido como `REFUNDED`, cancela e arquiva as inscrições e libera as vagas.
- **Mercado Pago:** consulta o pagamento na conta original e concilia somente o estorno que o Mercado Pago confirma. Não executa o reembolso; ele é feito no painel do Mercado Pago.

Regras:

- **Não é possível cancelar uma inscrição que tenha extras ou números pagos**: devolva primeiro esses pedidos.
- Devolver só extras ou só números **preserva a inscrição e o QR**; a devolução de números invalida apenas esses números.
- Devoluções antigas sem canal ficam pendentes de classificação (externa, Mercado Pago ou anotação de teste) para evitar lançamento duplicado.

## 4.11 Ativação da inscrição e credencial

- Estados comerciais (`CommercialState`): `RESERVED`, `ACTIVE`, `CANCELED`, `TRANSFERRED`.
- Estados operacionais (`OperationalState`): `NOT_READY` (falta aceite), `READY` (QR liberado), `CHECKED_IN`, `CLOSED`.
- O número da inscrição é sequencial por evento e atribuído no pagamento.
- Requisitos do QR (`apps/registrations/eligibility.py`): evento não cancelado nem arquivado, inscrição `ACTIVE`, pedido `PAID` e termos vigentes aceitos.
- No pagamento aprovado, o sistema registra o aceite feito no formulário de compra (`_activate_registrations`, `apps/payments/services.py`) e libera o QR. O comentário do código diz que o pagamento "não implica aceite"; o comportamento de fato está **a confirmar** com a organização (o aceite do formulário vale como aceite do termo?).
- Credencial (`RegistrationCredential`): token aleatório (só o hash é guardado) e QR. Uma credencial revogada não é recriada automaticamente.

## 4.12 Inscrição manual

Para quem paga em dinheiro ou transferência direto à organização (`apps/registrations/manual.py`):

1. *Inscrições > Nova inscrição manual* (`gestao:manual_registration_create`) — cria o pedido reservado.
2. *Registrar recebimento* (`gestao:manual_registration_payment`) — exige permissão financeira, valor igual ao total e nenhuma cobrança do Mercado Pago iniciada. Lança `RECEITA_MANUAL` e ativa a inscrição.
3. Link de acesso para o participante: `/checkout/acesso-inscricao/<token>/`, válido por 7 dias e de **uso único**; pode ser renovado (`gestao:manual_registration_renew_link`).

**Reservado, sem prazo** (`payment_state="reserved"`): o pedido usa `OPEN_RESERVATION_UNTIL` (ano 2100) como validade, então vaga, camiseta e valor a receber seguem as regras das demais reservas, sem vencer. `Order.is_open_reservation` identifica o caso nas telas. Quem cadastra inscrições pode reservar; confirmar o recebimento exige permissão financeira (`can_receive_manually`).

**Patrocinador sem cobrança** (`confirm_sponsor_registration`): escolha *Inscrição de patrocinador (não cobra)* e informe o nome. Exige permissão financeira. O valor cheio vira desconto, o total fica R$ 0,00, a vaga é confirmada e nenhum `FinancialEntry` ou recebimento é criado. O nome fica em `ManualRegistration.sponsor_name`. Para desfazer, use *Cancelar inscrição de patrocinador*.

**Sem e-mail**: a conta recebe um endereço interno `@sem-email.invalid` (não recebe mensagens) e o piloto entra com CPF + código do pedido. Se a reserva for paga pelo Mercado Pago, `Order.payer_email` envia um endereço técnico do pedido, porque o provedor exige um. No formulário público o e-mail do comprador continua obrigatório.

**Foto com a moldura** (`gestao:registration_art`): abre o editor oficial preenchido com os dados da ficha. Só para piloto com inscrição confirmada; a foto não vai para o servidor.

## 4.13 Zerar inscrições de teste

*Inscrições > Zerar testes* (`gestao:reset_test_data`, `apps/registrations/reset_service.py`) ou `manage.py reset_test_registrations --event-slug <slug> [--dry-run] [--force]`.

- Exige escolher o evento.
- **Recusa** se houver qualquer pedido real com dinheiro (pago, em revisão, devolvido, com lançamento ou evidência).
- Apaga inscrições, pedidos, reservas e números do evento; zera o contador de vendidos dos lotes; mantém evento, lotes, configurações e administradores.
