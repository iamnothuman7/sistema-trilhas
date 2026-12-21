# 8. Financeiro

Como o dinheiro do evento é registrado: pagamentos automáticos, despesas, entradas avulsas, transferências, patrocínios e sorteio. Código em `apps/finance/`, telas em *Gestão > Financeiro* (`/gestao/eventos/<id>/financeiro/`).

## 8.1 Princípio: livro-caixa que não se apaga

- Cada movimento de dinheiro é um **lançamento** (`FinancialEntry`, `apps/finance/models.py`), com valor em centavos e sinal (+ entrada, − saída).
- Lançamentos **nunca são editados nem apagados**. Uma correção gera lançamentos de compensação (estorno do valor antigo na data original + novo lançamento na data corrigida).
- Cada lançamento tem uma `source_reference` única, o que impede lançar o mesmo fato duas vezes.
- Valores e exportações usam o histórico completo; a tela "Movimentações atuais" esconde o que foi substituído ou excluído.

## 8.2 Tipos de lançamento (`FinancialEntryKind`)

| Código | Nome | De onde vem |
|---|---|---|
| `RECEITA_INSCRICAO` | Receita de inscrição | pagamento Mercado Pago (parte da inscrição) |
| `RECEITA_ADICIONAL` | Receita de item adicional | pagamento Mercado Pago (produtos extras) |
| `RECEITA_SORTEIO` | Recebimento de bilhete de sorteio | pagamento Mercado Pago (números), repasse de vendedor, baixa de bilhete de papel |
| `ESTORNO_SORTEIO` | Reversão de bilhete de sorteio | devolução ou cancelamento de números pagos |
| `RECEITA_MANUAL` | Receita manual confirmada | inscrição manual paga, entrada avulsa |
| `RECEITA_PATROCINIO` | Recebimento de patrocínio | ficha do patrocinador |
| `ESTORNO_PATROCINIO` | Reversão de recebimento de patrocínio | estorno/correção na ficha do patrocinador |
| `TAXA_MERCADO_PAGO` | Tarifa do Mercado Pago | tarifa real informada pelo Mercado Pago |
| `REEMBOLSO` | Estorno / reembolso | devolução de inscrição ou de produtos extras |
| `DESPESA` | Despesa operacional / fornecedor | despesa paga |
| `TRANSFERENCIA_BANCO` | Transferência entre contas | transferência própria (**não entra no resultado**) |

## 8.3 Pagamentos automáticos e caixa separado por tipo

Quando o Mercado Pago aprova um pagamento, a receita é dividida pelas linhas do pedido (`_ledger_split`, `apps/payments/services.py`):

```mermaid
flowchart LR
  P[Pagamento aprovado<br/>pedido TM-] --> R1[RECEITA_INSCRICAO<br/>MP-id-REVENUE-REG]
  P --> R2[RECEITA_ADICIONAL<br/>MP-id-REVENUE-ADDON]
  P --> R3[RECEITA_SORTEIO adulto<br/>MP-id-REVENUE-RAFFLE…]
  P --> R4[RECEITA_SORTEIO infantil<br/>MP-id-REVENUE-RAFFLE…]
  P --> T[TAXA_MERCADO_PAGO<br/>FEE-…]
```

- Divisão proporcional ao valor líquido de cada linha; sobra de arredondamento e taxa repassada ficam no grupo de maior valor.
- Pedido de um único tipo gera um único lançamento `MP-<id>-REVENUE`.
- A tarifa só é ligada ao sorteio em pedidos só de números.

Outras referências: `MANUAL-<evidência>` (recebimento manual), `SPONSOR-<pagamento>` (patrocínio), `RAFFLE-<bilhete>-SALE|VOID|EDIT` (papel), `EXPENSE-<id>…` (despesas), `MANUAL-<id>-<revisão>-POST|REVERSAL` (entradas e transferências).

## 8.4 Resultado

`apps/reporting/selectors.get_financial_summary`:

- **Receitas** = soma das `RECEITA_*` e dos estornos de sorteio/patrocínio.
- **Líquido** = receitas − reembolsos − tarifas − despesas pagas.
- Transferências próprias **não** entram no resultado.
- Também mostra despesas a pagar (por vencimento), patrocínio combinado × recebido e a diferença de conciliação de despesas.
- A visão geral mostra "Saldo em caixa", "Entradas" e "Saídas".

## 8.5 Despesas (`Expense`, `apps/finance/services.py`)

- Situação: **A pagar** (`PENDING`), **Paga** (`PAID`), **Cancelada** (`CANCELED`).
- Categorias: Kits e camisetas, Alimentação, Estrutura, Premiações, Resgate, Marketing, Taxas e licenças, Outros.
- Pode ser marcada como "Esta saída pertence ao sorteio da moto".
- Fornecedor opcional.

| Ação | Efeito no caixa |
|---|---|
| Criar já paga | lançamento `DESPESA` (−) na data do pagamento |
| Criar a pagar | nenhum, até a baixa |
| Dar baixa (pagar) | lançamento `DESPESA`; data não pode ser futura |
| Tocar na situação (Paga ↔ A pagar) | reabrir gera compensação na data original; pagar de novo gera nova baixa. **Nenhum dinheiro é enviado ou estornado** |
| Editar valor/data de despesa paga | estorno do valor antigo + novo lançamento; exige motivo (mín. 10 caracteres) |
| Anular despesa paga | compensação (+); motivo e confirmação |
| Cancelar despesa a pagar | sem lançamento; motivo obrigatório |
| Excluir | anula se paga, cancela se a pagar |
| Restaurar | volta como **A pagar**, com documentos e histórico |

Cadastro protegido contra envio duplo (chave de envio) e contra abas desatualizadas (versão).

## 8.6 Entradas avulsas e transferências (`ManualMovement`, `apps/finance/movements.py`)

Tela *Financeiro > Entradas e transferências* (`gestao:movement_list`).

- **Entrada avulsa recebida** → `RECEITA_MANUAL` (+).
- **Transferência entre contas próprias** → `TRANSFERENCIA_BANCO` (−); exige origem e destino; não afeta o resultado.
- Formas: Pix, transferência, dinheiro, cartão, outro. Data não pode ser futura.
- Editar valor, tipo ou data gera estorno + novo lançamento (motivo mín. 5 caracteres). Excluir arquiva e compensa; restaurar reaplica uma vez.

## 8.7 Fornecedores (`Vendor`)

Tela *Financeiro > Fornecedores* (`gestao:vendor_list`). Nome, categoria, contato, telefone, e-mail, chave Pix. Compartilhados entre os eventos da organização (editar exige acesso financeiro a todos). Nome duplicado é recusado, inclusive entre excluídos. Excluir e restaurar não desfazem despesas.

## 8.8 Patrocínios no caixa (`apps/finance/sponsorships.py`, `SponsorPayment`)

- **Acordo:** valor combinado, vencimento e observações; o valor não pode ficar abaixo do já recebido.
- **Recebimento:** valor > 0 e até o saldo pendente, data não futura, confirmação → `RECEITA_PATROCINIO`.
- **Estorno:** motivo (5–500 caracteres) → `ESTORNO_PATROCINIO`.
- **Correção:** estorno na data original + novo recebimento.
- Histórico de edições anteriores fica separado e **não** conta como receita.
- Mais detalhes: `docs/sponsor-finance.md`.

## 8.9 Sorteio no caixa

- Receita online por sorteio (adulto e infantil separados), repasses de vendedores e baixas de bilhetes de papel entram como `RECEITA_SORTEIO`.
- Tela própria *Sorteio > Financeiro* (`gestao:raffle_finance`) com recebido, devoluções, tarifas, custos e líquido de cada sorteio.

## 8.10 Comprovantes (documentos privados)

`apps/finance/receipts.py`, `apps/core/private_storage.py`, `apps/core/private_documents.py`; histórico em `docs/private-financial-documents.md`.

- PDF, JPG, PNG ou WebP até 15 MB, com conteúdo validado; SHA-256 registrado na auditoria.
- Pode ser anexado na criação, na baixa ou depois; **uma vez anexado não é substituído**.
- Gravado em `PRIVATE_MEDIA_ROOT` (fora das pastas públicas, permissão 600), **sem endereço público**.
- Download em `/gestao/eventos/<id>/documentos/<tipo>/<id>/` (`despesa`, `movimentacao`, `pagamento`, `reembolso`), com permissão financeira; auditado.

## 8.11 Exportações

- *Financeiro > Exportar* (`export_financial`): CSV com data/hora, tipo, valor, referência e descrição (exige `finance.export`).
- *Relatórios* (`gestao:reports`): CSVs por assunto e ZIP completo ([06](06-gestao.md#relatórios)).
- Todos em UTF-8, separador `;`, protegidos contra injeção de fórmulas, e auditados.

## 8.12 Permissões do financeiro

Financeiro separado em **despesas** (`view_expenses`, `add_expense`, `pay_expense`) e **receitas** (`view_income`, `add_income`). Quem não tem despesas não vê os painéis de despesas; quem só vê receitas não lança entradas. Veja [07](07-permissoes.md#75-como-os-itens-viram-acesso-às-telas).

> As telas de editar, pagar, anular e mudar situação de despesa conferem apenas o acesso a despesas, não os itens `pay_expense`/`add_expense` específicos. Só os botões "Lançar despesa" e "Dar baixa" da visão geral conferem o item.
