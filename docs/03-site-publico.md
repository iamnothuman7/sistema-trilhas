# 3. Site público

Tudo o que o visitante e o participante veem sem entrar na gestão.

## 3.1 Mapa de páginas

```mermaid
flowchart TD
  H[Início /] --> L[Agenda /eventos/]
  H --> E[Página do evento /eventos/slug/]
  L --> E
  E --> INS[Inscrição /checkout/inscricao/slug/]
  E --> S[Sorteio /eventos/slug/sorteio/]
  E --> PR[Programação] & PE[Percurso] & PA[Patrocinadores] & RG[Regulamento]
  E --> M[Molduras /eventos/slug/molduras/]
  INS --> PG[Pagamento /checkout/pedido/id/]
  PG --> RES[Resultado do pedido]
  RES --> ACC[Acessar minha conta<br/>/compra/id/acesso/]
  ACC --> MC[Minha conta /minha-conta/]
  ACC --> M
  LOGIN[Entrar /login/] --> MC
  CPF[Entrar com CPF + código<br/>/entrar-com-pedido/] --> MC
```

## 3.2 Páginas institucionais (`apps/core/urls_public.py`, `apps/core/views_public.py`)

| Endereço | Nome | Conteúdo |
|---|---|---|
| `/` | `core:home` | Evento em destaque ("Acontecendo agora", "Inscrições abertas" ou "Próximo encontro"), próximos eventos, até 4 eventos anteriores, manifesto da equipe. **Em um subdomínio de evento** (ex.: `3trilhaotiangua.equipemorcego.com`), mostra direto a página do evento |
| `/sobre/` | `core:about` | Sobre a Equipe Morcego |
| `/contato/` | `core:contact` | Telefone, WhatsApp, e-mails, redes sociais, "Já fez sua inscrição?" |
| `/privacidade/` | `core:privacy` | Política de privacidade (LGPD): responsável, dados da inscrição, pagamento online, molduras (foto processada no navegador), contato |

## 3.3 Páginas do evento (`apps/events/urls.py`, `apps/events/views.py`)

Um evento em **rascunho** retorna 404 para quem não pode gerenciá-lo.

| Endereço | Nome | Conteúdo |
|---|---|---|
| `/eventos/` | `events:list` | Agenda: "Próximos eventos" (publicados, com vendas encerradas ou em andamento, ainda não terminados; os em andamento primeiro) e "Edições anteriores" |
| `/eventos/<slug>/` | `events:detail` | Página principal do evento (veja 3.4) |
| `/eventos/<slug>/programacao/` | `events:schedule` | Cronograma (`EventScheduleItem`) ou "Programação em preparação" |
| `/eventos/<slug>/percurso/` | `events:route` | Percursos públicos com distância, dificuldade e pontos de controle |
| `/eventos/<slug>/regulamento/` | `events:rules` | Documentos legais vigentes (versão, data, conteúdo, início do hash SHA-256) ou o resumo do regulamento |
| `/eventos/<slug>/ranking/` | `events:ranking_snapshot` | JSON do ranking de equipes e cidades; a página atualiza a cada 60 s (`static/js/rankings.js`) |
| `/eventos/<slug>/patrocinadores/` | `events:sponsors` | Patrocinadores públicos com logo, cota, Instagram e WhatsApp; sem patrocinadores mostra "Sua marca pode estar aqui" |
| `/eventos/<slug>/molduras/` | `events:frames` | Estúdio de molduras (veja 3.6) |
| `/eventos/<slug>/sorteio/` | `events:raffle` | Sorteio (veja [05](05-sorteios.md)) |
| `/eventos/<slug>/sorteio/comprar/` | `events:raffle_buy` | Compra avulsa de números |
| `/eventos/<slug>/sorteio/interesse/` | `events:raffle_interest` | "Tenho interesse" (exige login) |
| `/sorteio/` | `raffle_root_shortcut` | Atalho para o sorteio do evento publicado mais recente |

Menu do evento (`frontend/templates/events/_event_navigation.html`): O evento · Inscrição · Equipes e cidades · Programação · Percurso · Patrocinadores · Sorteio da moto (se houver sorteio público) · Regulamento.

Em todas as páginas há a setinha **Voltar** (`frontend/static/js/back-button.js`) e a troca de tema claro/escuro (`theme.js`).

## 3.4 Página do evento

Template `frontend/templates/events/detail.html`. Seções, de cima para baixo:

1. **Topo** com datas, local e botão de inscrição.
2. **Detalhes:** início, ponto de encontro, "Até N pilotos" (`max_attendees`), término.
3. **Inscrições** (`#inscricao`): só as modalidades à venda, cada uma indicando em qual sorteio vem o número grátis.
4. **Sorteios das motos** (`#sorteios`): um cartão por sorteio público (adulto e infantil), com foto da moto quando houver, preço e "Venda de números aberta" ou "em breve".
5. **Ranking** de equipes e cidades (`#ranking`).
6. Instruções de retirada do kit.
7. Patrocinadores.
8. Atalhos para programação, percurso e contato.
9. Link "Criar story e feed" para quem está logado e tem inscrição paga de piloto.

### Campos do evento que controlam o site (`apps/events/models.py`)

| Campo | Efeito |
|---|---|
| `status` | `DRAFT` (oculto), `PUBLISHED`, `SALES_CLOSED`, `IN_PROGRESS` (aparecem como próximos), `FINISHED`, `ARCHIVED` (edições anteriores), `CANCELED` |
| `registration_coming_soon` — **"Inscrições em breve (bloqueadas)"** | bloqueia novas inscrições e mostra "Inscrições liberadas em breve. Aguarde!" no site (faixa global via `apps/core/context_processors.py`), na página do evento e no formulário |
| `registration_opens_at` / `registration_closes_at` | janela de inscrições |
| `subdomain` | subdomínio próprio do evento |
| `starts_at`, `ends_at`, `venue`, `city`, `state`, `max_attendees`, `description`, `rules_summary` | conteúdo exibido |
| Tema (`EventTheme`): cores, `hero_banner`, `logo_image`, `cover_image` (16:9, catálogo e compartilhamento), `square_image` (cartão da agenda e da home) | aparência; editável em *Gestão > Evento > Aparência* |
| `Route.public_flag`, `Sponsor.is_public`, `MotorcycleRaffle.is_public` | o que aparece em percurso, patrocinadores e sorteios |

> Na página de patrocinadores a ordenação usa o texto da cota, o que resulta em ordem alfabética (BRONZE, OURO, PRATA). Comportamento atual, possivelmente a corrigir.

## 3.5 Inscrição e pagamento

Rota `/checkout/inscricao/<slug>/`. O fluxo completo está em [04 – Inscrições e pagamentos](04-inscricoes-e-pagamentos.md). Do ponto de vista do participante:

1. Toca em **Inscrever-se** na página do evento.
2. Preenche **Seus dados** uma vez. "Eu também vou participar" vem marcado; quem compra para outra pessoa desmarca e preenche o piloto.
3. Escolhe modalidade (Piloto ou Piloto Infantil), camiseta, cidade e equipe. Pode adicionar participantes (até 20 por pedido), produtos extras e números extras de cada sorteio (com o número grátis em destaque e os pacotes em botões).
4. Aceita os termos e toca em **Conferir pedido**.
5. Paga com **Pix** (QR e copia-e-cola, contagem regressiva) ou **cartão**.
6. Na tela de resultado aparecem o **código do pedido** e o botão **"Acessar minha conta"**.

Enquanto a chave "Inscrições em breve" estiver ligada, o formulário não aceita pedidos.

## 3.6 Molduras "Piloto confirmado" (Story e Feed)

Página `/eventos/<slug>/molduras/` (`events:frames`, template `events/frames.html`, scripts `frontend/static/js/story_studio.js` e `photo-draft.js`; configuração em `apps/mediaframes/events_config.py`).

| Formato | Tamanho | Arte |
|---|---|---|
| **Story** | 1080 × 1920 | `frontend/static/img/frames/piloto-confirmado-story-2027-v7.webp` |
| **Feed** | 1080 × 1440 (3:4) | `frontend/static/img/frames/piloto-confirmado-feed-2027-v7.webp` (ativo: `FEED_ENABLED = True`) |

- **Tudo acontece no navegador** (Canvas 2D): a foto do participante **não é enviada ao servidor**. Aceita JPG, PNG ou WebP até 15 MB / 40 MP, reduz para no máximo 2048 px, permite arrastar e dar zoom, e gera PNG para baixar ou compartilhar (no celular, pelo menu de compartilhar).
- **Quem tem inscrição paga de piloto** (Piloto ou Piloto Infantil, pedido pago, evento ativo — regra em `apps/mediaframes/access.py`) e está logado recebe **nome, cidade e equipe preenchidos**. Logo após o pagamento o participante cai direto no editor (`?origem=compra`), com a mensagem "Pagamento confirmado. Você está dentro!" e link do comprovante.
- Para os demais, a página é aberta e os campos são livres (até 32 caracteres).
- Opção "Manter minha foto" guarda um rascunho **no próprio aparelho** por 7 dias.
- Versão única hoje: "Fogo & Terra (Oficial)", rotulada "Moldura Oficial 2027".

Observações técnicas:

- O enum `FrameFormat` (`apps/mediaframes/models.py`) e a gestão de molduras ainda usam 1080 × 1350 para o Feed; o estúdio usa 1080 × 1440.
- As APIs de servidor em `apps/mediaframes/urls.py` (remoção de fundo com U2Net, backup e download de montagens) existem, mas o estúdio atual **não as usa**. As molduras PNG enviadas em *Gestão > Molduras* também não aparecem no estúdio atual.

## 3.7 Área do participante ("Minha conta")

Rotas em `apps/registrations/urls_minha_conta.py` (prefixo `/minha-conta/`):

| Endereço | Nome | O que faz |
|---|---|---|
| `/minha-conta/` | `minha_conta:dashboard` | inscrições compradas e das pessoas vinculadas (sem as arquivadas) |
| `inscricao/<id>/` | `registration_detail` | detalhes, situação, extras, números do sorteio |
| `inscricao/<id>/aceitar-termos/` | `accept_terms` | aceite dos termos pelo titular (guarda hash, IP e navegador) |
| `inscricao/<id>/credencial/` | `credential_view` | credencial com QR |
| `inscricao/<id>/cartao.png` | `credential_image` | cartão de credenciamento em PNG (1080 × 1540) |
| `inscricao/<id>/comprovante.pdf` | `registration_pdf` | comprovante em PDF (gerado na hora) |
| `inscricao/<id>/compartilhar/` | `create_claim` | gera link para outro piloto do grupo assumir a inscrição (válido por 7 dias, uso único) |
| `inscricao/<id>/confirmar-titular/` | `claim_own_registration` | o comprador logado confirma que ele é o participante |
| `reivindicar/<token>/` | `claim_ticket` | abre o link de reivindicação (exige login) |

Também a partir da inscrição paga: comprar **produtos extras** (`/checkout/inscricao/<id>/extras/`) e **números do sorteio** (`/checkout/inscricao/<id>/sorteio/`).

O QR só é liberado com inscrição ativa, pedido pago e termos aceitos ([04](04-inscricoes-e-pagamentos.md#411-ativação-da-inscrição-e-credencial)).

## 3.8 Acesso sem senha

O participante **não precisa criar senha**. Há três formas de entrar:

### Um toque, logo após pagar

- Rota `/compra/<pedido>/acesso/` (`identity:purchase_access`, `apps/identity/views_checkout.py`).
- No pagamento aprovado o sistema cria a conta do comprador (sem senha) se ainda não existir conta com aquele e-mail (`apps/identity/onboarding.py`).
- O botão **"Acessar minha conta"** entra direto, desde que: seja o mesmo navegador que fez a compra, o pedido esteja pago e a conta tenha sido criada por essa compra (sem senha, sem ser da equipe).
- Se já existia conta com aquele e-mail, pede a senha dessa conta (digitar um e-mail não dá acesso a uma conta existente).
- A sessão dura **180 dias**: o celular fica conectado.

### Acesso por CPF + código do pedido

- Rota `/entrar-com-pedido/` (`identity:order_code_access`).
- Para entrar em outro aparelho: **CPF do comprador** + **código do pedido** (aparece no comprovante e na tela de confirmação). Só os **6 últimos caracteres** do código contam (ex.: `TM-03-ABC123` → `ABC123`).
- Exige pedido pago, conta ativa e que não seja da equipe. Sessão de 180 dias.
- Limite: 15 tentativas por IP e 8 por código a cada 15 minutos.

### Login com senha e recuperação

- `/login/` para quem tem senha (equipe e participantes que definiram senha).
- **O site não envia e-mail.** Se alguém perder o acesso, o administrador geral gera em *Gestão > Recuperar acesso* (`/gestao/acessos/`) um link de nova senha, de uso único e válido por 72 h, e envia pelo WhatsApp ([11](11-guia-da-organizacao.md#recuperar-o-acesso-de-um-participante)).

### Limites de tentativas (`apps/core/rate_limits.py`)

| Ação | Por IP | Por conta/identificador | Janela |
|---|---|---|---|
| Login | 40 | 10 | 15 min |
| Cadastro | 20 | 5 por e-mail | 15 min |
| Recuperar senha | 10 | 1 por e-mail | 5 min |
| Acesso um toque | 40 | 20 (sem senha) / 10 (com senha) | 15 min |
| CPF + código | 15 | 8 por código | 15 min |
| Envio da inscrição | 30 | 10 por e-mail | 15 min |
| Compra de extras / números | 30 | 15 por usuário | 15 min |

## 3.9 Privacidade (LGPD)

- Fotos das molduras ficam no aparelho do participante.
- O credenciamento mostra só o mínimo necessário (nome, equipe, categoria, cidade, camiseta, situação).
- Comprovantes financeiros ficam em armazenamento privado, sem endereço público.
- Exportações CSV são protegidas contra injeção de fórmulas.
