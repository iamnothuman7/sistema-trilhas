# 9. Operação e servidor

Como o sistema roda em produção, como publicar uma nova versão e o que acontece automaticamente.

> **Segurança.** Esta página não contém senhas, tokens, chaves, conteúdo do `.env` nem endereços de acesso SSH, e nunca deve conter. Ela só diz **onde** cada coisa fica. Acessos ao servidor ficam com o responsável técnico.

## 9.1 Visão geral da produção

```mermaid
flowchart LR
  user[Navegador do participante<br/>ou da organização] -->|HTTPS 443| nginx
  mp[Mercado Pago] -->|webhook assinado| nginx
  nginx -->|/static/ e /media/ públicos| disk[(arquivos)]
  nginx -->|proxy 127.0.0.1:8055| gunicorn[gunicorn<br/>config.wsgi]
  gunicorn --> django[Django]
  django --> db[(SQLite em modo WAL)]
  django --> priv[(private-media)]
  django -->|API| mp
  cron[cron do servidor] -->|manage.py| django
```

| Item | Valor |
|---|---|
| Site | `https://equipemorcego.com` (domínio legado `equipemorcego.nabio.pro` ainda aceito) |
| Sistema operacional | Ubuntu (servidor próprio) |
| Pasta da aplicação | `/var/www/apps/equipemorcego` |
| Usuário do serviço | `morcego-prod` (sem shell de login) |
| Serviço systemd | `equipemorcego.service` |
| Porta interna | `127.0.0.1:8055` (só o nginx acessa) |
| Ambiente Python | `/var/www/apps/equipemorcego/venv` |
| Configuração | `/var/www/apps/equipemorcego/.env` (permissão 600) com `DJANGO_SETTINGS_MODULE=config.settings.production` |
| Banco | arquivo SQLite indicado por `SQLITE_DATABASE_PATH` (permissão 600), em modo WAL |
| Mídia pública | `/var/www/apps/equipemorcego/media/` |
| Mídia privada | `/var/www/apps/equipemorcego/private-media/` (bloqueada no nginx) |
| Estáticos | `/var/www/apps/equipemorcego/staticfiles/` (gerados por `collectstatic`) |
| Site do nginx | `/etc/nginx/sites-available/<domínio>` |
| HTTPS | certbot (Let's Encrypt) |

Fonte: `infra/setup_new_server.sh` (instalação feita na migração para equipemorcego.com, commit `72b5a8b`).

### gunicorn

- O serviço chama `gunicorn --config gunicorn.conf.py --bind 127.0.0.1:8055 ...`.
- Em produção roda com **5 workers × 4 threads**, ajustado no servidor. O repositório não reflete exatamente isso: `gunicorn.conf.py` calcula `workers = CPUs × 2 + 1` e `threads = 2`, e o modelo do serviço em `infra/setup_new_server.sh` passa `--workers 3`. **A confirmar** no arquivo `/etc/systemd/system/equipemorcego.service` (ou em um *drop-in* em `equipemorcego.service.d/`) antes de mudar qualquer coisa.
- Tempo limite por requisição: 60 s; reinício automático de cada worker a cada ~1000 requisições.

### nginx

- `client_max_body_size 25M` (uploads de até 15 MB passam com folga).
- `/static/` servido direto do disco com cache de 30 dias.
- `/media/` público, **exceto** `/media/expenses/receipts/`, `/media/evidences/` e `/private-media/`, que retornam 404.
- Todo o resto vai para o gunicorn com os cabeçalhos `X-Forwarded-*` (o Django usa `SECURE_PROXY_SSL_HEADER`).

## 9.2 Tarefas automáticas (cron)

Configuradas no servidor (não estão no repositório; a localização exata — crontab do root ou do `morcego-prod`, ou arquivo em `/etc/cron.d/` — está **a confirmar**):

| Frequência | O que roda | Para quê |
|---|---|---|
| a cada 10 minutos | `python manage.py expire_checkout_orders` | fecha pedidos não pagos dentro do prazo e libera vagas, camisetas, produtos extras, números e usos de cupom |
| a cada 30 minutos | `python manage.py reconcile_mercadopago` | consulta no Mercado Pago os pagamentos que ficaram pendentes e atualiza o estado local (nunca cria cobrança) |
| todo dia às 03:15 | backup do banco | cópia do SQLite; cada cópia é guardada por 30 dias (pasta de destino a confirmar; o script de endurecimento usa `/var/backups/equipemorcego/`) |

Todos os comandos precisam do ambiente da aplicação. Forma usada nos scripts do repositório:

```bash
cd /var/www/apps/equipemorcego
set -a && . ./.env && set +a
./venv/bin/python manage.py <comando>
```

> Fazer backup de SQLite em modo WAL copiando só o arquivo `.sqlite3` pode perder as últimas gravações. Use a API de backup do SQLite (`sqlite3 origem ".backup destino"` ou `sqlite3.Connection.backup`, como em `infra/harden_server.py`).

## 9.3 Comandos de gerenciamento

| Comando | App | O que faz |
|---|---|---|
| `expire_checkout_orders [--limit 1000]` | payments | libera reservas vencidas de pedidos sem confirmação, inclusive checkouts abandonados sem cobrança |
| `reconcile_mercadopago [--limit 100] [--charge-id UUID]` | payments | consulta pagamentos existentes e reconcilia o estado local; com `--charge-id` confere uma cobrança específica, inclusive já aprovada |
| `check_mercadopago [--verify-account]` | payments | verifica a configuração sem exibir segredos; com `--verify-account` faz consulta somente leitura da conta (`/users/me`) |
| `reset_test_registrations --event-slug slug [--dry-run] [--force]` | core | apaga inscrições, pedidos e reservas **de teste** de um evento; recusa eventos com pedidos reais pagos; sem `--force` pede para digitar ZERAR (também disponível na gestão) |
| `seed_initial_data` | core | carga inicial da Equipe Morcego e do 3º Trilhão; o primeiro administrador usa a senha de `MORCEGO_INITIAL_ADMIN_PASSWORD` |
| `sync_trilhao_2027` | core | sincroniza o 3º Trilhão 2027 (cartaz oficial, subdomínio e molduras) |
| `import_site_backup <pasta> [--dry-run]` | core | importa o backup do site antigo (admin + gestão); usado na migração de servidor. Senhas não vêm no backup |
| `migrate_private_documents [--apply]` | core | move comprovantes antigos para a mídia privada, conferindo SHA-256 |
| `configure_registration_120 --event slug [--apply]` | core | aplica a configuração da inscrição Piloto R$ 120 (sem `--apply` só mostra) |
| `configure_third_trilhao_2027 [--apply]` | events | atualiza datas e local do 3º Trilhão (sem `--apply` só mostra) |
| `apply_meeting_configuration --event slug --actor usuário [--apply]` | events | aplica a configuração combinada em reunião (sem `--apply` só mostra) |

Comandos que mudam dados em massa seguem o padrão **"sem `--apply` é só leitura"**. Rode primeiro sem a opção e confira a saída.

## 9.4 Publicar uma nova versão (deploy)

Não existe pipeline automático. O procedimento é manual, por revisão, sempre com backup antes:

1. **Localmente:** rode os testes ([10](10-testes.md)) e faça commit.
2. **Backup:** faça uma cópia do banco e da pasta `private-media/` no servidor (veja 9.2).
3. **Enviar o código** para `/var/www/apps/equipemorcego` (pacote ou `git pull`, conforme o procedimento do responsável técnico — a confirmar). **Nunca** sobrescreva `.env`, o banco, `media/` nem `private-media/`.
4. **Dependências** (se `requirements.txt` mudou): `./venv/bin/pip install -r requirements.txt`.
5. **Migrações:** `manage.py migrate --noinput` (confira antes com `manage.py migrate --plan`).
6. **Estáticos:** `manage.py collectstatic --noinput`.
7. **Checagem:** `manage.py check --deploy`.
8. **Reiniciar:** `systemctl restart equipemorcego.service`.
9. **Conferir:** `systemctl is-active equipemorcego.service`, abrir o site e a gestão, e conferir os logs.
10. Ajustar permissões se arquivos novos foram criados como root: `chown -R morcego-prod:morcego-prod /var/www/apps/equipemorcego`.

Scripts de referência no repositório:

- `infra/setup_new_server.sh` — instalação **nova** em servidor Ubuntu que já tem nginx e certbot (cria usuário, venv, `.env` inicial sem segredos, serviço e site do nginx; importa backup uma única vez).
- `infra/harden_server.py` — endurecimento do servidor (usuário dedicado, banco privado, *drop-in* de segurança do systemd), com backup e reversão automática.
- `infra/deploy.py` — instalador antigo para o domínio legado; **recusa rodar** em instalação existente.
- `sync_production.py` (raiz) — script local de sincronização com o servidor; contém dados de acesso e **não deve ser lido nem compartilhado**.

## 9.5 Reiniciar e acompanhar

```bash
systemctl restart equipemorcego.service      # reinicia a aplicação
systemctl status equipemorcego.service       # situação
journalctl -u equipemorcego.service -f       # logs da aplicação (gunicorn manda acesso e erros para a saída padrão)
nginx -t && systemctl reload nginx           # recarregar nginx depois de mudar a configuração
```

Logs do nginx: `/var/log/nginx/access.log` e `/var/log/nginx/error.log` (padrão do Ubuntu; a confirmar se o site tem arquivos próprios).

## 9.6 Migrações de banco

- Cada app tem a pasta `migrations/`. Crie com `python manage.py makemigrations <app>` e revise o arquivo gerado.
- Migrações de dados delicadas (ex.: `events/0020_raffles_per_audience`, `catalog/0008_raffles_per_audience`) devem ser testadas numa cópia do banco de produção antes.
- Em produção, rode sempre depois do backup.

## 9.7 Mercado Pago em produção

- Webhook configurado no painel do Mercado Pago para `https://equipemorcego.com/integracoes/mercadopago/webhook/`, evento **Pagamentos**.
- As credenciais ativas são cadastradas pela tela *Gestão > Integrações > Mercado Pago > Conexão* e ficam **gravadas cifradas** no banco (chave de cifra no `.env`). Detalhes em [04](04-inscricoes-e-pagamentos.md).
- Para conferir sem expor segredos: `manage.py check_mercadopago --verify-account`.

## 9.8 Homologação

`config/settings/homologation.py` define uma instalação separada (pasta `equipemorcego-homologacao`, banco `homologation.sqlite3`, cookies próprios) só com credenciais de teste do Mercado Pago. Relatório da homologação feita: `docs/HOMOLOGACAO_MERCADO_PAGO.md`. Se essa instalação ainda existe no servidor novo está **a confirmar**.

## 9.9 E-mail

O site **não envia e-mail** na operação atual. Recuperação de acesso é feita pela gestão, com link enviado por WhatsApp ([11](11-guia-da-organizacao.md)). As variáveis `EMAIL_*` existem em `production.py`, mas o envio só funciona se forem preenchidas.
