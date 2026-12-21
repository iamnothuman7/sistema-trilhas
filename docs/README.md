# Documentação do Sistema Trilhas — Equipe Morcego

Site e sistema de gestão do **3º Trilhão Tianguá Off Road** (março de 2027), da **Equipe Morcego**, em **https://equipemorcego.com**.

**Última atualização:** 30/11/2026 — referente ao commit `2841d06` (*feat(evento): seções separadas de inscrições e sorteios*).

---

## Por onde começar

| Você é… | Leia |
|---|---|
| Da organização, sem conhecimento técnico | [11 – Guia da organização](11-guia-da-organizacao.md) e [01 – Visão geral](01-visao-geral.md) |
| Responsável pelo financeiro | [08 – Financeiro](08-financeiro.md), [04 – Inscrições e pagamentos](04-inscricoes-e-pagamentos.md) |
| Quem vai configurar equipe e acessos | [07 – Permissões](07-permissoes.md) |
| Desenvolvedor que vai mexer no código | [02 – Arquitetura](02-arquitetura.md), depois o módulo que vai alterar, e [10 – Testes](10-testes.md) |
| Responsável pelo servidor | [09 – Operação e servidor](09-operacao-e-servidor.md) |

## Índice

| Nº | Documento | Assunto |
|---|---|---|
| 01 | [Visão geral](01-visao-geral.md) | o que é, situação atual, quem usa, módulos, glossário |
| 02 | [Arquitetura](02-arquitetura.md) | Django 5, apps, templates, estáticos, htmx, SQLite (WAL), configurações |
| 03 | [Site público](03-site-publico.md) | páginas, inscrição, molduras Story/Feed, área do participante, acesso sem senha e por CPF + código |
| 04 | [Inscrições e pagamentos](04-inscricoes-e-pagamentos.md) | fluxo do pedido, reservas e vagas, lotes, cupons, extras, Mercado Pago, webhook, conciliação, expiração, devoluções, caixa por tipo |
| 05 | [Sorteios](05-sorteios.md) | sorteio adulto e infantil, número grátis, extras e pacotes, vendedores e repasses, numeração, resultado |
| 06 | [Gestão](06-gestao.md) | cada módulo do painel `/gestao/`, auditoria, pontos de atenção |
| 07 | [Permissões](07-permissoes.md) | papéis, perfis prontos, abas e itens, regra de perfis antigos |
| 08 | [Financeiro](08-financeiro.md) | lançamentos, tipos, despesas, receitas, transferências, patrocínios, comprovantes |
| 09 | [Operação e servidor](09-operacao-e-servidor.md) | produção, gunicorn e nginx, cron, backup, comandos, deploy, logs, migrações |
| 10 | [Testes](10-testes.md) | como rodar, situação atual (testes desatualizados conhecidos) |
| 11 | [Guia da organização](11-guia-da-organizacao.md) | passo a passo: liberar inscrições, abrir venda de números, revisar sorteios, recuperar acesso, credenciamento |
| — | [CHANGELOG](CHANGELOG.md) | histórico de mudanças por data |

### Documentos anteriores (referência)

Arquivos mais antigos que continuam nesta pasta, com detalhes de assuntos específicos. Em caso de divergência, **vale o que está nos documentos 01–11**, que foram conferidos com o código atual.

| Arquivo | Assunto |
|---|---|
| [MERCADO_PAGO.md](MERCADO_PAGO.md) | integração Mercado Pago |
| [HOMOLOGACAO_MERCADO_PAGO.md](HOMOLOGACAO_MERCADO_PAGO.md) | relatório da homologação com credenciais de teste |
| [OPERACAO_SCANNER.md](OPERACAO_SCANNER.md) | operação do scanner de credenciamento |
| [comprovante-e-recuperacao.md](comprovante-e-recuperacao.md) | comprovante e recuperação de acesso |
| [catalogo-inscricao-120.md](catalogo-inscricao-120.md) | configuração da inscrição de R$ 120 |
| [private-financial-documents.md](private-financial-documents.md) | documentos financeiros privados |
| [sponsor-finance.md](sponsor-finance.md) | financeiro de patrocínios |
| [ranking-equipes-cidades.md](ranking-equipes-cidades.md) | ranking de equipes e cidades |
| [2026-10-26-temas-e-inscricoes.md](2026-10-26-temas-e-inscricoes.md), [identidade-trilha-2026.md](identidade-trilha-2026.md), [padroes-navie-painel.md](padroes-navie-painel.md) | identidade visual e padrões de interface |
| [auditoria-*.md](auditoria-trilhao-legado.md) | auditorias de sistemas de referência |

Também na raiz do repositório: `README.md` (apresentação geral; a parte de Docker/Caddy/PostgreSQL está desatualizada) e `PASSO_A_PASSO_ABRIR_INSCRICOES.md` (incorporado ao [guia 11](11-guia-da-organizacao.md)).

## Mapa rápido do sistema

```mermaid
flowchart LR
  V[Visitante] --> S[Site público]
  S --> I[Inscrição]
  I --> MP[Mercado Pago<br/>Pix / cartão]
  MP -->|webhook| SYS[Confirmação automática]
  SYS --> C[Conta do participante<br/>sem senha]
  C --> M[Molduras Story/Feed]
  C --> Q[Credencial QR]
  SYS --> F[Financeiro]
  SYS --> R[Números do sorteio]
  G[Organização] --> GE[Gestão /gestao/]
  GE --> F
  GE --> R
  GE --> CR[Credenciamento] --> Q
```

## Como manter esta documentação

Esta documentação faz parte do sistema. **Toda mudança no sistema deve atualizar a documentação no mesmo commit.**

1. **Ache o arquivo do assunto** pela tabela do índice e atualize o trecho que mudou (regras, rotas, telas, campos, valores, comandos).
2. **Registre no [CHANGELOG](CHANGELOG.md):** uma entrada no topo, com a data, o que muda para quem usa o sistema em linguagem simples e o código do commit.
3. **Atualize a "Última atualização"** no topo deste README (data e commit).
4. Se a mudança afetar a rotina da organização (liberar, configurar, operar no dia), atualize também o [Guia da organização](11-guia-da-organizacao.md).
5. Se criar um assunto novo, crie um arquivo numerado (`12-...md`) e acrescente-o ao índice.

Regras de escrita:

- **Documente só o que existe no código.** Quando não tiver certeza, escreva **"a confirmar"**, em vez de supor. Ao confirmar, remova a marcação.
- Cite o caminho do arquivo (`apps/.../arquivo.py`) e o nome da rota (`gestao:nome`) para quem for mexer no código.
- Use tabelas, listas e diagramas Mermaid quando ajudarem.
- **Nunca** coloque nesta pasta senhas, tokens, chaves, conteúdo do `.env`, endereços de acesso ao servidor ou dados pessoais de participantes. Diga apenas onde ficam.
- Português do Brasil, frases curtas, termos iguais aos usados nas telas.

### Pendências "a confirmar" (30/11/2026)

- Datas oficiais do 3º Trilhão: 20–21/03/2027 (`sync_trilhao_2027`) ou 19–21/03/2027 no estacionamento do Mix Mateus (`configure_third_trilhao_2027`).
- Configuração real do gunicorn em produção (5 workers × 4 threads informados; o repositório traz outros valores).
- Local exato do cron (expiração, conciliação e backup), pasta de destino dos backups e procedimento de envio do código ao servidor.
- Se o banco de produção está de fato em modo WAL (`PRAGMA journal_mode;`).
- Como o sorteio infantil foi criado (a tela não permite escolher o público).
- Se o aceite dos termos no formulário de compra deve valer como aceite para liberar o QR (o código faz isso; um comentário diz o contrário).
- Se registrar recebimento de patrocínio exige também algum item de Financeiro.
- Se a instalação de homologação ainda existe no servidor novo.
- Arquivos de log próprios do nginx para o site.
