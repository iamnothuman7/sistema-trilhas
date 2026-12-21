# 5. Sorteios

O evento pode ter **um sorteio por público**: adulto e infantil. No 3º Trilhão são dois:

| Sorteio | Prêmio | Quem ganha número grátis | Números extras |
|---|---|---|---|
| **Adulto** | MXF 270 | cada inscrição **Piloto** (e qualquer modalidade que não seja infantil) | 1 por R$ 20, 3 por R$ 50, 10 por R$ 100 |
| **Infantil** | MXF Ferinha 49cc | cada inscrição **Piloto Infantil** | R$ 5 cada |

Cada sorteio tem **numeração, preço, regulamento, caixa e resultado próprios**; os dois começam no número 1. Os preços acima são os configurados na gestão hoje (fonte: `PASSO_A_PASSO_ABRIR_INSCRICOES.md`) e podem ser alterados na tela do sorteio.

## 5.1 Relação entre inscrições e sorteios

```mermaid
flowchart LR
  subgraph Pedido de inscrição TM-
    P[Inscrição Piloto]
    I[Inscrição Piloto Infantil]
    EA[Números extras adulto]
    EI[Números extras infantil]
  end
  P -- 1 número grátis --> A[(Sorteio Adulto<br/>MXF 270)]
  EA --> A
  I -- 1 número grátis --> C[(Sorteio Infantil<br/>MXF Ferinha)]
  EI -- ficam com a 1ª criança do pedido --> C
  SO[Pedido SO- só de números<br/>site ou área do participante] --> A
  SO --> C
  V[Vendedores<br/>venda presencial] --> A
  V --> C
  PP[Bilhetes de papel] --> A
  PP --> C
```

## 5.2 Modelos (`apps/events/models_raffles.py`)

### `MotorcycleRaffle` (o sorteio)

| Grupo | Campos |
|---|---|
| Identidade | `event`, `audience` (`ADULTO` ou `INFANTIL`). Restrição `one_raffle_per_audience`: no máximo um sorteio por público em cada evento |
| Apresentação | `title`, `motorcycle_model`, `description`, `primary_image`, `secondary_image`, `image_style` (recorte ou foto), `motorcycle_count` (1–10; cada moto é um prêmio), `is_public`, `interest_enabled` |
| Autorização | `authorization_reference` (**opcional**), `provider_review_reference` (opcional) |
| Venda | `online_sales_enabled`, `operation_review_confirmed`, `quota_price_cents` (preço unitário), `quota_quantity` (limite de números vendidos online), `package_prices` (pacotes `{qty, cents}`) |
| Sorteio | `draw_at` (data e hora), `rules_text` (regulamento) |
| Numeração | `registration_tickets_enabled` (número grátis por inscrição, ligado por padrão), `paper_start` / `paper_end` (faixa do papel, padrão 2000–3000) |

### Outros modelos

- **`RaffleTicket`** — um número. `source`: `REGISTRATION` (grátis), `ONLINE` (comprado no site), `SELLER` (vendedor), `PAPER` (papel). `state`: `AVAILABLE`, `DISTRIBUTED`, `SOLD`, `VOID`. Liga-se à inscrição (número grátis), ao beneficiário (extras de um piloto), à linha do pedido ou ao ponto de venda.
- **`RaffleSalesPoint`** — vendedor ou ponto de venda.
- **`RaffleSellerSettlement`** — repasse do vendedor; cada repasse gera um lançamento no caixa.
- **`RaffleInterest`** — "tenho interesse" (não compra nem reserva nada).
- **`RaffleResult`** — resultado registrado: ganhadores, lista de elegíveis com hash SHA-256, responsável e observações.

## 5.3 Seletor Adulto / Infantil (`apps/events/raffle_selection.py`)

- `selected_raffle(request, event)` escolhe o sorteio por: parâmetro `?sorteio=<id>` → campo `sorteio` do formulário → última escolha guardada na sessão (`raffle_selected_<evento>`). Sem escolha, abre o **adulto**.
- Todas as telas do sorteio na gestão e a página pública usam essa função. Na gestão, o topo (`gestao/raffles/_tabs.html`) mostra o seletor quando o evento tem mais de um sorteio.
- `raffle_for_registration(reg)` decide o sorteio de uma inscrição pela modalidade gravada no pedido: `INFANTIL` → infantil; as demais → adulto.
- `Event.motorcycle_raffle` devolve o sorteio adulto; `Event.public_raffles` lista os públicos.

> **Criação do sorteio infantil:** o campo `audience` não aparece no formulário da gestão nem no do admin. Uma tela vazia cria sempre o sorteio **adulto**. O sorteio infantil do 3º Trilhão foi criado pela migração `events/0020_raffles_per_audience` ou diretamente nos dados — **a confirmar**. Para um evento novo com sorteio infantil, hoje é preciso um ajuste técnico.

## 5.4 Número grátis por inscrição

`issue_registration_ticket()` (`apps/events/raffle_operations.py`) emite 1 número quando:

- a inscrição está ativa e o pedido pago;
- o sorteio tem "número grátis por inscrição" ligado;
- não há resultado registrado;
- a inscrição não está arquivada e o pedido não é de teste.

É chamado no pagamento (`apps/payments/services.py`), ao salvar a configuração do sorteio (completa quem ficou sem número) e pelo comando `apply_meeting_configuration`. Funciona mesmo com a venda online fechada, e não conta no limite online. Se o evento não tiver sorteio infantil, a inscrição infantil não recebe número.

## 5.5 Números extras: preço e pacotes (`apps/events/raffle_sales.py`)

- Preço unitário + pacotes no formato `"3=50,00; 10=100,00"`. Cada pacote tem de 2 a 100 números, sem quantidade repetida, e precisa dar desconto real em relação ao unitário.
- `price_cents()` calcula **a combinação mais barata** de pacotes e unidades para a quantidade pedida. O mesmo preço vale no site, na inscrição e nos vendedores.
- Máximo de 100 números por venda (`MAX_PER_SALE`); na inscrição, até 50 por sorteio; depois da inscrição, até 20 por compra.
- Limite online (`quota_quantity`) controlado por `CapacityResource` do tipo `RAFFLE_TOTAL`.

### Canais de venda

| Canal | Onde | Pedido | Regras |
|---|---|---|---|
| Junto da inscrição | formulário de inscrição | `TM-` | um campo por sorteio; extras infantis ficam com a 1ª criança |
| Depois da inscrição | `/checkout/inscricao/<id>/sorteio/` (área do participante) | `SO-` | exige inscrição paga, login e aceite do regulamento; se o regulamento mudar, a compra é recusada |
| Compra avulsa no site | `/eventos/<slug>/sorteio/comprar/` | `SO-` | qualquer pessoa; nome, WhatsApp e e-mail; aceite do regulamento; concorre no sorteio mesmo sem inscrição |
| Vendedor | *Gestão > Sorteio > Vendedores* | — | números gerados na hora, já vendidos |
| Papel | *Gestão > Sorteio > Números* (operação) | — | lote de bilhetes impressos, distribuídos a pontos de venda |

Os números comprados online só são **emitidos após o pagamento aprovado** (`activate_purchased_numbers`).

## 5.6 Abertura e fechamento da venda

`purchase_available` (venda online aberta) exige **tudo**:

- sem resultado registrado;
- **"Abrir a venda de números pelo site"** marcado (`online_sales_enabled`);
- nada pendente em `sales_pending_requirements`: preço, limite online, regulamento, conferência marcada, sorteio público e data do sorteio no futuro;
- data do sorteio a mais de **35 minutos**;
- evento publicado, com vendas encerradas ou em andamento, e ainda não terminado.

O **número da autorização é opcional**: não bloqueia a venda; se preenchido, aparece na página do sorteio. A responsabilidade pela autorização é da organização.

- Novas compras online fecham **35 minutos antes do sorteio**; nenhuma cobrança com números extras é aceita nesse intervalo.
- Venda por vendedor fica bloqueada se houver resultado, faltar preço ou regulamento, ou a data não for futura (não exige venda online aberta).
- Pedidos iniciados antes de desligar a venda mantêm o preço e podem ser pagos dentro do prazo.

## 5.7 Numeração (`raffle_sales.next_number`)

- Próximo número = maior número não-papel + 1, começando em 1 em cada sorteio.
- Se já existem bilhetes de papel, a faixa `paper_start..paper_end` é pulada.
- Números cancelados (`VOID`) **nunca são reutilizados**.
- O lote de papel (`create_paper_batch`) cria até 5.000 bilhetes na faixa e falha se já houver número digital dentro dela.

## 5.8 Vendedores e repasses (`apps/events/views_raffle_sellers.py`)

Tela *Gestão > Sorteio > Vendedores* (`gestao:raffle_sellers`):

- **Cadastrar vendedor** (ou reativar).
- **Registrar venda:** cria os números já vendidos, com uma referência comum, e gera mensagem de WhatsApp com os números para o comprador.
- **Registrar repasse** (exige permissão financeira; data não pode ser futura): cria lançamento `RECEITA_SORTEIO` no caixa. **As vendas do vendedor só entram no caixa pelos repasses.**
- **Cancelar venda:** motivo com no mínimo 10 caracteres; não é possível depois do resultado; os números viram `VOID`.
- Ficha do vendedor (`gestao:raffle_seller_detail`): vendas, repasses e **saldo pendente** (vendido − repassado).

## 5.9 Telas do sorteio na gestão

Prefixo `/gestao/eventos/<evento>/sorteio/`. Abas no topo (`gestao/raffles/_tabs.html`): seletor de público, **Resumo · Configurar · Vendedores · Números vendidos · Dinheiro · Dia do sorteio**.

| Rota | Nome | Conteúdo |
|---|---|---|
| `` | `raffle_management` | **Configurar** em 4 passos: (1) prêmio, texto e foto; (2) preço e pacotes; (3) regulamento, data e conferência; (4) público e "Abrir a venda de números pelo site". Mostra "o que falta para abrir a venda" |
| `visao-geral/` | `raffle_overview` | números por origem, receita do site, vendido e pendente dos vendedores, saldo online, próximo passo |
| `vendedores/`, `vendedores/<id>/` | `raffle_sellers`, `raffle_seller_detail` | vendedores e repasses |
| `operacao/` | `raffle_operations` | lote de papel, pontos, distribuição, baixa de bilhete de papel, cancelamento, busca por número, telefone ou nome |
| `financeiro/` | `raffle_finance` | lançamentos do sorteio, totais, despesas do sorteio, CSV (permissão financeira) |
| `resultado/` | `raffle_result` | **dia do sorteio**: checklist, lista para o globo, registro dos ganhadores |
| `imprimir.pdf` | `raffle_print` | PDF dos bilhetes de papel (canhoto + participante, 6 por página) ou `?formato=globo` (todos os números elegíveis, 40 por página, para recortar) |
| `pedidos/<pedido>/devolucao/` | `raffle_order_refund` | devolução de números |
| `pontos/<id>/editar|excluir/`, `bilhetes/<id>/editar|excluir/` | `raffle_point_*`, `raffle_ticket_*` | correções auditadas |

> No PDF do globo, bilhetes de papel e de vendedor aparecem com o rótulo "DIGITAL" — comportamento atual do código (`apps/events/raffle_pdf.py`), possivelmente a corrigir.

## 5.10 Resultado (`apps/events/raffle_results.py`)

O sistema **não sorteia**: ele registra o resultado do sorteio físico, conforme o regulamento.

- Entrada: números vencedores, separados por vírgula, na ordem dos prêmios.
- Exige observações (mín. 10 caracteres), confirmação, data do sorteio já passada, regulamento preenchido e exatamente `motorcycle_count` números distintos, todos **elegíveis**.
- Elegíveis: números vendidos e pagos de qualquer origem (papel pago, inscrição ativa e paga, vendedor, online com pedido pago e não de teste).
- Grava ganhadores (nome, telefone, origem), a lista elegível e o hash SHA-256. Fecha a venda online. **Não pode ser desfeito**; reenviar os mesmos números não duplica.
- Depois: links de parabéns por WhatsApp na gestão; a página pública mostra o primeiro nome e a inicial do sobrenome do ganhador.
- Recebimentos que chegarem depois ficam no financeiro para análise, sem mudar o resultado.

## 5.11 Página pública

- `/eventos/<slug>/sorteio/` (`events:raffle`) — detalhes, preços, pacotes com economia, autorização (se houver), regulamento e ganhadores. Seletor Adulto / Infantil.
- `/eventos/<slug>/sorteio/comprar/` (`events:raffle_buy`) — compra avulsa.
- `/sorteio/` — atalho para o sorteio do evento publicado mais recente.
- Na página do evento, a seção **"Sorteios das motos"** (`#sorteios`) mostra um cartão por sorteio público, com público, foto, preço e "Venda de números aberta" ou "em breve".

## 5.12 Financeiro do sorteio

- Receitas: `RECEITA_SORTEIO`, com o sorteio indicado (adulto e infantil em separado); estornos: `ESTORNO_SORTEIO`.
- Lançamentos antigos sem sorteio indicado contam para o adulto.
- Despesas podem ser marcadas como "pertence ao sorteio".
- Mais em [08 – Financeiro](08-financeiro.md).
