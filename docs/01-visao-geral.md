# 1. Visão geral

## 1.1 O que é

O **Sistema Trilhas** é o site e o sistema de gestão da **Equipe Morcego** (Tianguá – CE), publicado em **https://equipemorcego.com**. Ele foi feito para organizar trilhões e expedições off-road e hoje é usado no **3º Trilhão Tianguá Off Road**, em março de 2027 (20–21/03/2027 na configuração atual do site; o comando `configure_third_trilhao_2027` usa 19–21/03/2027 — datas oficiais **a confirmar**).

Em um só lugar, o sistema:

- divulga o evento (página, programação, percurso, regulamento, patrocinadores, ranking de equipes e cidades);
- vende **inscrições** (Piloto e Piloto Infantil) com pagamento online por **Pix e cartão** (Mercado Pago) e confirmação automática;
- vende e controla os **sorteios das motos** (um adulto e um infantil);
- dá ao participante uma **área própria** sem senha, com credencial (QR), comprovante e **molduras "Piloto confirmado"** para Story e Feed;
- faz o **credenciamento** no dia, lendo o QR pelo celular;
- organiza o **financeiro** (receitas automáticas, despesas, patrocínios, relatórios);
- controla a **equipe** com permissões por item.

## 1.2 Situação atual (30/11/2026)

- Sistema em produção em servidor próprio.
- **Inscrições e venda de números estão em "em breve"** até a organização liberar ([11 – Guia da organização](11-guia-da-organizacao.md#liberar-tudo)).
- Inscrições: **Piloto R$ 120** e **Piloto Infantil R$ 100** (100 vagas).
- Sorteios: **adulto – MXF 270** (números a R$ 20, 3 por R$ 50, 10 por R$ 100) e **infantil – MXF Ferinha 49cc** (R$ 5 cada). Cada inscrição ganha 1 número grátis no sorteio do seu público.

Valores e vagas são configurados na gestão e podem mudar; a fonte da verdade é o próprio sistema.

## 1.3 Quem usa

| Público | O que faz | Onde |
|---|---|---|
| Visitante | conhece o evento, vê sorteios e patrocinadores | site público |
| Comprador / piloto | se inscreve, paga, acessa a conta, baixa a credencial, faz o Story/Feed, compra números e extras | site público, `/checkout/`, `/minha-conta/` |
| Organização (administrador geral) | configura tudo, libera inscrições, gerencia equipe e Mercado Pago | `/gestao/` |
| Equipe com permissões | atendimento, caixa/financeiro, vendedores, credenciamento, conteúdo | `/gestao/` (só o que o perfil permite) |
| Vendedor do sorteio | vende números presencialmente (registrado pela gestão) | `/gestao/` |
| Mercado Pago | confirma pagamentos por webhook | `/integracoes/mercadopago/webhook/` |

## 1.4 Módulos

```mermaid
flowchart TB
  subgraph Site público
    A1[Início e agenda]
    A2[Página do evento]
    A3[Inscrição e pagamento]
    A4[Sorteios]
    A5[Molduras Story/Feed]
    A6[Minha conta]
  end
  subgraph Gestão
    B1[Painel]
    B2[Eventos]
    B3[Inscrições]
    B4[Catálogo: ofertas, lotes, cupons,<br/>extras, camisetas]
    B5[Sorteio Adulto/Infantil]
    B6[Patrocinadores]
    B7[Financeiro e relatórios]
    B8[Credenciamento]
    B9[Equipe e acessos]
    B10[Integrações Mercado Pago]
  end
  MP[(Mercado Pago)]
  A3 --> MP --> B7
  A3 --> B3
  B3 --> B8
  A3 --> A6
  A6 --> A5
  B5 --> A4
```

| Módulo | Documento |
|---|---|
| Tecnologia e código | [02 – Arquitetura](02-arquitetura.md) |
| Páginas públicas, molduras, área do participante, acesso sem senha | [03 – Site público](03-site-publico.md) |
| Pedido, vagas, lotes, cupons, extras, Mercado Pago, devoluções | [04 – Inscrições e pagamentos](04-inscricoes-e-pagamentos.md) |
| Sorteios adulto e infantil | [05 – Sorteios](05-sorteios.md) |
| Telas da gestão | [06 – Gestão](06-gestao.md) |
| Perfis e permissões | [07 – Permissões](07-permissoes.md) |
| Caixa, despesas, receitas, patrocínios | [08 – Financeiro](08-financeiro.md) |
| Servidor, deploy, cron, backup | [09 – Operação e servidor](09-operacao-e-servidor.md) |
| Testes automatizados | [10 – Testes](10-testes.md) |
| Passo a passo para a organização | [11 – Guia da organização](11-guia-da-organizacao.md) |

## 1.5 Glossário

| Termo | Significado |
|---|---|
| **Evento** | uma edição (ex.: 3º Trilhão Tianguá Off Road 2027), com página, datas, vagas e configurações próprias |
| **Modalidade / produto** | tipo de inscrição: Piloto, Piloto Infantil (e outras disponíveis no código: Acompanhante, Apoio, Expedição VIP) |
| **Lote** | preço e período de venda de uma modalidade, com quantidade máxima |
| **Oferta** | combinação modalidade + lote à venda no site |
| **Pedido** | compra feita por um comprador; pode ter vários participantes, extras e números. Código `TM-…` (inscrição), `EX-…` (extras) ou `SO-…` (números) |
| **Código do pedido** | o `merchant_reference`; os 6 últimos caracteres servem para entrar com CPF + código |
| **Comprador** | quem preenche "Seus dados" e paga |
| **Participante / piloto** | quem vai ao evento; pode ser o próprio comprador ("Eu também vou participar") |
| **Inscrição** | a vaga de um participante; tem número sequencial no evento |
| **Reserva (hold)** | bloqueio temporário (35 min) de camiseta, produto extra ou número enquanto o pagamento não sai |
| **Vaga confirmada** | só inscrições pagas ocupam vaga do evento e do lote |
| **Cupom** | código de desconto percentual ou em reais |
| **Produto extra (adicional)** | boné, copo etc., comprados junto ou depois da inscrição, entregues pelo QR |
| **Credencial / QR** | código da inscrição lido no credenciamento; liberado com pagamento e termos aceitos |
| **Direito (entitlement)** | o que o participante tem a receber: kit, camiseta, refeição, produto extra |
| **Sorteio (adulto / infantil)** | sorteio de moto por público, com numeração, caixa e resultado próprios |
| **Número grátis** | 1 número no sorteio do público da inscrição, emitido no pagamento |
| **Números extras / pacotes** | números comprados; preço unitário ou pacotes com desconto |
| **Vendedor / ponto de venda** | quem vende números presencialmente; presta contas por **repasse** |
| **Bilhete de papel** | número impresso com canhoto, de uma faixa reservada |
| **Lançamento** | registro no livro-caixa; nunca é apagado, só compensado |
| **Webhook** | aviso automático do Mercado Pago de que um pagamento mudou |
| **Conciliação** | conferência do pagamento direto na API do Mercado Pago |
| **PAID_NEEDS_REVIEW** | pago, mas precisa de decisão da organização (ex.: vaga esgotou) |
| **Em breve** | chave "Inscrições em breve (bloqueadas)" do evento |
| **Gestão** | painel da organização em `/gestao/` |
| **Perfil antigo** | perfil de permissões salvo antes da separação de Patrocinadores e Financeiro (nov/2026) |
| **htmx** | biblioteca que troca partes da página sem recarregar, usada na gestão |
