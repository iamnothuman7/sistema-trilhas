# 2. Arquitetura

Como o sistema é montado: tecnologia, organização do código, banco de dados e como as requisições chegam até ele.

## 2.1 Tecnologias

| Camada | Tecnologia | Onde está |
|---|---|---|
| Linguagem | Python 3 (3.11+ recomendado) | `.venv/` (local), `venv/` (servidor) |
| Framework web | Django 5 (`Django>=5.0,<5.3`) | `requirements.txt` |
| API JSON | Django REST Framework (sessão, sem token) | `config/settings/base.py` (`REST_FRAMEWORK`) |
| Páginas | Templates Django renderizados no servidor | `frontend/templates/` |
| Interatividade | **htmx** (navegação parcial na gestão) + JavaScript próprio sem framework | `frontend/static/vendor/htmx/`, `frontend/static/js/` |
| Ícones | Lucide | `frontend/static/vendor/lucide/` |
| Leitura de QR no navegador | jsQR | `frontend/static/vendor/jsqr/` |
| Recorte de foto / rosto nas molduras | MediaPipe (navegador) e U2Net (servidor, opcional) | `frontend/static/vendor/mediapipe/`, `apps/mediaframes/background.py` |
| Imagens | Pillow (conversão para WebP, cartões PNG) | `apps/events/raffle_images.py`, `apps/registrations/card_image.py` |
| PDFs | ReportLab | `apps/registrations/pdf.py`, `apps/events/raffle_pdf.py` |
| QR Code | `qrcode` | credenciais de inscrição |
| Criptografia | `cryptography` (chaves do Mercado Pago gravadas cifradas) | `apps/payments/gateway_config.py` |
| Pagamentos | API de Pagamentos do Mercado Pago via `requests` | `apps/payments/gateway.py` |
| Estáticos em produção | WhiteNoise (manifesto comprimido) + nginx servindo `/static/` | `config/settings/base.py` |
| Banco | SQLite (produção e local) | `db.sqlite3` |
| Servidor de aplicação | gunicorn | `gunicorn.conf.py` |
| Proxy / HTTPS | nginx + certbot | servidor (veja [09](09-operacao-e-servidor.md)) |

> O `README.md` da raiz e a pasta `infra/` ainda mencionam Docker, Caddy e PostgreSQL (`infra/Dockerfile`, `infra/docker-compose.yml`, `infra/Caddyfile`). Esses arquivos são de uma proposta inicial; **a produção atual roda com SQLite, gunicorn e nginx, sem Docker**. O código ainda aceita PostgreSQL se `DATABASE_URL` começar com `postgres` (e `dj_database_url` estiver instalado), mas esse caminho não é usado hoje.

## 2.2 Organização do repositório

```
SISTEMA TRILHAS/
├── apps/                 # aplicações Django (regras de negócio)
├── config/               # settings, urls raiz, wsgi/asgi
│   └── settings/         # base.py, local.py, production.py, homologation.py
├── frontend/
│   ├── templates/        # todos os templates HTML
│   └── static/           # CSS, JS, imagens, fontes, bibliotecas de terceiros
├── tests/                # testes Python (Django) e JavaScript (node:test)
├── infra/                # scripts de instalação do servidor
├── docs/                 # esta documentação
├── manage.py
├── gunicorn.conf.py
└── requirements.txt
```

## 2.3 Aplicações (`apps/`)

```mermaid
flowchart LR
  core[core<br/>organização, auditoria,<br/>gestão, site institucional]
  identity[identity<br/>usuários, pessoas,<br/>equipe, acesso]
  events[events<br/>eventos, sorteios,<br/>patrocinadores, rankings]
  catalog[catalog<br/>ofertas, lotes, cupons,<br/>camisetas, produtos extras]
  checkout[checkout<br/>pedidos e reservas]
  payments[payments<br/>Mercado Pago]
  registrations[registrations<br/>inscrições, credencial,<br/>área do participante]
  operations[operations<br/>credenciamento]
  finance[finance<br/>caixa e lançamentos]
  reporting[reporting<br/>relatórios e CSV]
  mediaframes[mediaframes<br/>molduras Story/Feed]
  checkout --> catalog
  checkout --> payments
  payments --> registrations
  payments --> finance
  registrations --> operations
  registrations --> events
  events --> finance
  reporting --> finance
  mediaframes --> registrations
```

| App | Responsabilidade | Arquivos principais |
|---|---|---|
| `core` | Organização, auditoria (`AuditLog`), outbox, navegação e rotas da gestão, páginas institucionais, permissões, limites de requisição, documentos privados | `models.py`, `permissions.py`, `urls_gestao.py`, `views_gestao.py`, `urls_public.py`, `middleware.py`, `rate_limits.py`, `private_documents.py` |
| `identity` | Usuário customizado (`identity.User`), pessoa (CPF), vínculo de equipe por evento, login, acesso sem senha, recuperação de senha, tela Equipe e Acessos | `models.py`, `views_access.py`, `views_checkout.py`, `views_team.py`, `authentication.py`, `password_recovery.py` |
| `events` | Evento, aparência, cronograma, percurso, documentos legais, sorteios, vendedores, patrocinadores, interessados, rankings | `models.py`, `models_raffles.py`, `models_sponsors.py`, `raffle_*.py`, `views*.py` |
| `catalog` | Produtos/ofertas (modalidades), lotes, variantes de camiseta, cupons, recursos de capacidade e reservas | `models.py`, `offers.py`, `stock.py` |
| `checkout` | Pedido, linhas, participantes, cupons aplicados, reservas temporárias, compra de números do sorteio e de produtos extras | `models.py`, `views.py`, `reservations.py`, `coupons.py`, `addons.py`, `raffle_purchases.py` |
| `payments` | Integração Mercado Pago: cobrança Pix/cartão, webhook, conexão de contas, taxas, conciliação, expiração | `gateway.py`, `services.py`, `connection.py`, `fees.py`, `views.py`, `management/commands/` |
| `registrations` | Inscrição, estado comercial e operacional, credencial com QR, direitos (camiseta, kit, refeição), inscrição manual, devoluções, área "Minha conta" | `models.py`, `views_minha_conta.py`, `manual.py`, `refund_channels.py`, `pdf.py`, `card_image.py` |
| `operations` | Registros do credenciamento (check-in e entregas) | `models.py` |
| `finance` | Lançamentos (livro-caixa), despesas, entradas avulsas, transferências, fornecedores, comprovantes, patrocínios no caixa | `models.py`, `services.py`, `movements.py`, `views_*.py` |
| `reporting` | Painel de relatórios e exportações CSV protegidas contra injeção de fórmula | `selectors.py`, `exports.py`, `views.py` |
| `mediaframes` | Molduras "Piloto confirmado" (Story e Feed), artes de equipe, remoção de fundo | `models.py`, `access.py`, `events_config.py`, `views.py` |
| `expeditions` | Estrutura para expedições (roteiros, hospedagem, transporte) — pouco usada no Trilhão | `models.py` |
| `communications` | Fila de notificações e links de WhatsApp | `models.py` |

## 2.4 Rotas (URLs)

O roteamento raiz está em `config/urls.py`:

| Prefixo | Inclui | Uso |
|---|---|---|
| `admin/` | Django Admin | uso técnico |
| `integracoes/mercadopago/webhook/` | `apps/payments/urls.py` | notificações do Mercado Pago |
| `gestao/` | `apps/core/urls_gestao.py` | painel da organização |
| `minha-conta/` | `apps/registrations/urls_minha_conta.py` | área do participante |
| `""` | `apps/identity/urls.py` | login, cadastro, acesso sem senha, recuperação |
| `checkout/` | `apps/checkout/urls.py` | inscrição e pagamento |
| `""` | `apps/mediaframes/urls.py` | API das molduras |
| `sorteio/` | atalho para o sorteio do evento atual | |
| `""` | `apps/events/urls.py` | páginas dos eventos |
| `""` | `apps/core/urls_public.py` | início, sobre, contato, privacidade |

Detalhes de cada página: [03 – Site público](03-site-publico.md) e [06 – Gestão](06-gestao.md).

## 2.5 Middlewares próprios

Registrados em `config/settings/base.py` (`MIDDLEWARE`):

- `apps.identity.middleware.AuthenticationRateLimitMiddleware` — limita tentativas de login e de acesso.
- `apps.core.middleware.EventSubdomainMiddleware` — se o endereço for um subdomínio (ex.: `trilhao.equipemorcego.com`), encontra o evento pelo campo `subdomain` ou `slug` e coloca em `request.current_event`. Desligado no perfil de homologação.
- `apps.core.middleware.TrafficAnalyticsMiddleware` — registra visualizações de forma leve, para as métricas de acesso da gestão.
- `apps.core.middleware.HtmxNavigationMiddleware` — em requisições htmx (`HX-Request: true`) transforma redirecionamentos em `HX-Location` (interno) ou `HX-Redirect` (recarga completa). Depois de salvar formulários da gestão a página é recarregada por inteiro (correção do Safari do iPhone, commit `0f9a4d7`).

## 2.6 htmx na gestão

- Configuração em `frontend/templates/includes/htmx_head.html`: sem cache de histórico, só requisições para o próprio site, sem `eval`, tempo limite de 30 s.
- A gestão troca o conteúdo central sem recarregar a página inteira. Por isso, **scripts de telas da gestão não podem depender só de `DOMContentLoaded`** — esse evento não acontece na navegação htmx (foi a causa do bug corrigido em `b3f15bf`).
- Rascunhos de formulário e posição de rolagem são preservados entre módulos (`frontend/static/js/management-state.js`).

## 2.7 Banco de dados

- **SQLite** em `db.sqlite3` (local) ou no caminho de `SQLITE_DATABASE_PATH` (produção).
- Conexões abertas com `timeout=30` e `transaction_mode='IMMEDIATE'` (`config/settings/base.py`): toda transação pega o bloqueio de escrita logo no início. Isso substitui o `SELECT … FOR UPDATE`, que o SQLite não tem, e impede venda acima do estoque/vagas.
- Em produção o banco está em **modo WAL** (leituras não bloqueiam a escrita). Essa configuração fica gravada no próprio arquivo do banco no servidor e não aparece no código; a confirmar com `PRAGMA journal_mode;` no servidor.
- Regras do código: blocos `atomic` curtos e **nenhuma chamada HTTP externa (Mercado Pago) dentro de transação**.
- Valores em dinheiro são guardados em **centavos inteiros** (campos `*_cents`); `apps/core/utils.py` tem `cents_to_reais` e afins.

## 2.8 Configurações (settings)

| Arquivo | Uso |
|---|---|
| `config/settings/base.py` | comum a todos: apps, middlewares, banco, Mercado Pago, prazos |
| `config/settings/local.py` | desenvolvimento (`DEBUG=True`, e-mail no console). É o padrão de `manage.py` e `wsgi.py` |
| `config/settings/production.py` | produção: exige `DJANGO_SECRET_KEY` forte, HTTPS, HSTS, cookies seguros |
| `config/settings/homologation.py` | instalação isolada para testar pagamentos com credenciais de teste; recusa rodar fora da pasta `equipemorcego-homologacao` ou fora do modo sandbox |

Variáveis de ambiente lidas do `.env` (os **nomes** estão em `config/settings/*.py` e `infra/.env.example`; os valores nunca vão para o repositório nem para esta documentação). Prazos de negócio configuráveis:

| Variável | Padrão | Significado |
|---|---|---|
| `QUOTE_TTL_MINUTES` | 5 | validade de uma cotação de preço |
| `HOLD_TTL_MINUTES` | 35 | duração de uma reserva (vaga, camiseta, número) enquanto o pagamento não sai |
| `PIX_EXPIRES_MINUTES` | 30 | validade do Pix gerado |
| `MP_WEBHOOK_MAX_AGE_SECONDS` | 900 | idade máxima aceita para uma notificação assinada |
| `CHECKOUT_MAX_PARTICIPANTS` | 20 (fixo em `base.py`) | participantes por pedido |
| `TIME_ZONE` | `America/Fortaleza` | fuso horário |

## 2.9 Arquivos de mídia

- `media/` — arquivos públicos (logos, banners, fotos das motos, artes). O nginx serve `/media/`, mas **bloqueia** `/media/expenses/receipts/`, `/media/evidences/` e `/private-media/`.
- `private-media/` (ou `PRIVATE_MEDIA_ROOT`) — comprovantes financeiros e documentos privados, baixados só por rota com permissão (`apps/core/private_documents.py`, `apps/core/private_storage.py`).
- Uploads de imagem são validados e convertidos para WebP (até 15 MB).

## 2.10 Domínios

- Domínio principal em `SITE_DOMAIN` (padrão `equipemorcego.com`).
- `LEGACY_SITE_DOMAINS` (padrão `equipemorcego.nabio.pro`) continua aceito para links antigos.
- Cada evento pode ter um subdomínio próprio (campo `subdomain`), tratado pelo `EventSubdomainMiddleware`.
