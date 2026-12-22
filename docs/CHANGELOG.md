# Histórico de mudanças (CHANGELOG)

Histórico do Sistema Trilhas montado a partir do `git log` do repositório, agrupado por data (mais recente primeiro) e escrito em linguagem simples. O código curto entre parênteses é o commit correspondente: `git show <código>` mostra o que mudou.

> **Como registrar uma mudança nova:** acrescente uma entrada no topo, com a data, um resumo do que muda para quem usa o sistema e o código do commit. Veja [Como manter esta documentação](README.md#como-manter-esta-documentação).

---

## 22/12/2026

- **Inscrição manual: "Reservado — recebe depois, sem prazo"**: guarda a vaga e a camiseta até a equipe confirmar o recebimento ou remover a reserva. Aparece como "a receber" e só entra no caixa na confirmação. Pix ou cartão cancelado ou recusado não impede receber depois no balcão.
- **Listas de seleção personalizadas** em todo o site e na gestão: no celular a lista sobe do rodapé com opções grandes; no computador abre junto do campo. Listas longas têm busca, e as sugestões de cidade, equipe e patrocinador usam o mesmo visual.
- **Link de pagamento na inscrição manual**: nova opção "Enviar link de pagamento", com botão de WhatsApp e mensagem pronta na ficha. A vaga fica guardada sem prazo; o link abre quantas vezes for preciso até o pagamento e pode ser trocado ou cancelado. Pix vencido é consultado no Mercado Pago antes de liberar outra cobrança.
- **Veículo na inscrição manual**: o campo existia no cadastro, mas não aparecia na tela. Agora é obrigatório e aparece na ficha e na lista. Inscrições antigas sem veículo mostram "Não informado" e podem ser corrigidas em *Editar cadastro*. O estado virou lista e a cidade tem sugestões.
- **Correção do botão do link**: o acesso enviado pela organização respondia "Proibido (403)" no navegador por causa da política de privacidade da página (`Referrer-Policy`).
- **Foto com moldura guardada na ficha**: ao baixar a arte (piloto) ou tocar em "Salvar na ficha" (equipe), a cópia já emoldurada aparece na ficha da inscrição. Fica em `private-media`, só para quem acessa inscrições.
- **Lista de inscrições**: Ver ficha, editar e cancelar na mesma linha e com a mesma altura.
- **Data na moldura do piloto corrigida** para 20 e 21 de março (artes v9 de Story e Feed).
- **Local do evento corrigido** para Estacionamento do Mix Mateus, Tianguá/CE. O comprovante passa a mostrar também a cidade.
- **Comprovante com o nome do piloto**: o arquivo baixado passa a se chamar, por exemplo, `comprovante-Joao-da-Silva-inscricao-27.pdf`; o cartão em imagem segue o mesmo padrão.

## 21/12/2026

- **Inscrição manual: patrocinador, foto com moldura e e-mail opcional**:
  - nova situação "Inscrição de patrocinador (não cobra)": confirma a vaga na hora, com kit, comprovante e QR Code, sem recebimento e sem lançamento no caixa; pede o nome do patrocinador e exige permissão financeira;
  - botão "Cadastrar e criar foto" e, na ficha de qualquer piloto confirmado, "Criar foto com a moldura", com nome, cidade e equipe já preenchidos;
  - o e-mail deixou de ser obrigatório na inscrição manual: sem ele, o piloto entra com o CPF e o código do pedido.
- **Inscrição por cupom sem pagamento e auditoria geral**:
  - cupom que cobre todo o valor (ex.: R$ 120,00 para patrocinador) confirma a inscrição na hora, sem mostrar Pix ou cartão, com comprovante, QR Code, número do sorteio e conta;
  - botão "Aplicar cupom" mostra o desconto antes do envio; o cupom passa a valer só para a inscrição, nunca para números extras ou produtos;
  - gestão: "Cancelar inscrição por cupom" e situação exata na lista de cupons (Válido, Vencido, Esgotado, Ainda não começou);
  - correção: devolução de inscrição com números extras no mesmo pedido estava bloqueada; agora funciona e separa o valor entre inscrição e sorteio;
  - textos: a tela de confirmação não sugere mais o print da tela, que não tem o QR Code.

## 30/11/2026

- **Página do evento com seções separadas** (`2841d06`): a página do evento passa a ter a seção "Inscrições" (só as modalidades, com o número grátis no sorteio certo) e a seção "Sorteios das motos" (adulto e infantil, com a foto da moto quando houver).
- **Inscrição infantil, sorteio infantil e moldura de Feed** (`4553de8`):
  - o evento pode ter um sorteio por público (adulto e infantil), cada um com numeração, preço, caixa e resultado próprios; seletor **Adulto / Infantil** na gestão e na página pública do sorteio;
  - nova modalidade **Piloto Infantil**: a inscrição infantil ganha 1 número grátis no sorteio infantil; a de piloto, no adulto;
  - um mesmo pedido de inscrição pode levar números extras dos dois sorteios; o caixa separa a receita de cada sorteio, e os extras infantis ficam com a criança do pedido;
  - moldura "Piloto confirmado" no formato Feed 3:4 (1080 × 1440) e botão Feed de volta no editor.
- **Inscrições "em breve" e guia de liberação** (`74749e2`):
  - nova chave do evento "Inscrições em breve (bloqueadas)": bloqueia novas inscrições e mostra "Inscrições liberadas em breve. Aguarde!" no site, na página do evento e no formulário;
  - o número da autorização do sorteio passa a ser opcional (fica o aviso de responsabilidade); a venda abre com preço, limite, data, regulamento e conferência;
  - `PASSO_A_PASSO_ABRIR_INSCRICOES.md` atualizado.
- **Acesso sem senha, câmera no iPhone e permissões separadas** (`92a234e`):
  - botão "Acessar minha conta" logo após pagar (entra sem senha e o celular fica conectado) e entrada em outro aparelho com **CPF + código do pedido**; o código aparece no comprovante e na tela de confirmação;
  - credenciamento: botão "Tirar foto do QR" com a câmera nativa, fotos do iPhone (HEIC/24 MP) aceitas e orientação quando o Safari bloqueia a câmera;
  - Equipe e Acessos: nova aba **Patrocinadores** (ver, editar, valores, excluir) e **Financeiro separado em despesas e receitas**; perfis salvos antes mantêm o acesso antigo até serem editados;
  - responsividade: menus sem rolagem lateral e mais tabelas em cartões no celular e tablet.
- **Números extras mais claros na inscrição** (`ce1dd0a`): número grátis em destaque, pacotes em botões (com a economia), resumo ao vivo do total de números e aviso de "em breve" enquanto a venda estiver fechada. Pedido de inscrição com números extras deixa de ser tratado como compra só de números. O bloqueio perto da data do sorteio continua valendo para qualquer pedido com números extras.

## 29/11/2026

- **Botão Voltar em todas as páginas** (`0117ab1`): setinha "Voltar" no site, na gestão e no login. Observações do acordo de patrocínio aparecem no cartão da lista do evento. Equipe e Acessos usa a largura toda.
- **Correção na tela Equipe e Acessos** (`b3f15bf`): as caixas de permissão e as abas não respondiam quando a tela era aberta pelo menu (navegação htmx). Corrigido.

## 28/11/2026

- **Conta do comprador após o pagamento e sorteio guiado** (`869add6`): a conta do comprador passa a ser criada antes do vínculo por e-mail (o comprador volta a cair no primeiro acesso e no editor do Story). "Zerar testes" também zera o contador de vendidos dos lotes. Configuração do sorteio em 4 passos, com "o que falta para abrir a venda" e pacotes em tabela.
- **Dados preenchidos uma vez e moldura "Piloto confirmado"** (`d7d60ac`): "Eu também vou participar" vem marcado por padrão; o script da inscrição volta a carregar (total, grupo e cópia dos dados do comprador). Nova arte "Piloto confirmado" v7 (Story), com campo Cidade separado de Equipe. Criado o passo a passo para abrir as inscrições.

## 25/11/2026

- **Auditoria de segurança e de caixa** (`6307e6f`): "Zerar testes" recusa eventos com pedidos reais pagos; gerente de evento não troca mais senha de contas existentes; perfil personalizado sem permissões marcadas deixa de ter acesso amplo; correção de XSS na tela de equipe; métricas de acesso só para a administração geral; retorno do financeiro limitado ao próprio evento; estoque de produtos extras conferido já na inscrição; pagamento dividido no caixa entre inscrição, produtos extras e sorteio.
- **Venda digital do sorteio** (`c6d4182`): preço por pacotes; vendedores com registro de venda presencial, mensagem de WhatsApp, cancelamento e acerto de repasses (o repasse entra no caixa); telas reorganizadas (visão geral, configuração, vendedores, números, financeiro e dia do sorteio); página pública com preços, autorização e ganhadores.
- **Recuperar acesso por link no WhatsApp** (`a501fe5`): o site não envia e-mail; o administrador geral gera em *Gestão > Recuperar acesso* um link de nova senha de uso único e envia pelo WhatsApp. Cada link gerado fica na auditoria.
- **Recarga após salvar formulários na gestão** (`0f9a4d7`): corrige erro no Safari do iPhone depois de cadastrar patrocinador.

## 23/11/2026

- **Migração para equipemorcego.com** (`72b5a8b`): domínio configurável por `SITE_DOMAIN`, com `equipemorcego.nabio.pro` mantido como domínio legado; comando `import_site_backup`; script `infra/setup_new_server.sh`.
- **Molduras oficiais 2027** (`2eaa1d1`): Feed e Story com fundo natural e campos alinhados.
- **Ajustes visuais da gestão** (`025795a`): barra de navegação centralizada, remoção de emojis, perfil PDV e melhorias no fluxo de inscrição.

## 12 e 13/11/2026

- Cartões de patrocinadores e do financeiro que abrem na hora, com agrupamento por cota e histórico separado do movimento atual (`5472428`, `2ef9c1b`).
- Ações de cadastro em ícones à direita, cartões com contagem financeira real e botão "Registrar movimentação" (`352ea65`); ajustes de espaçamento (`316e881`).
- Tela de login deixa de exibir credenciais do administrador (`9850c2f`, após `6576f4e`).

## 05 e 06/11/2026

- Edição do acordo de patrocínio e bloqueio de marca duplicada (`bad1f3e`).
- Controles da gestão no celular e fluxo de visitas a patrocinadores (`acf9220`).

## 26 a 30/10/2026

- Relatórios líquidos corretos para patrocinadores arquivados e números do sorteio cancelados (`90a3057`).
- Cadastro completo (criar, editar, excluir, restaurar) em todos os módulos da gestão, com correções auditadas (`076fef5`); financeiro completo e ciclo de vida dos interessados em patrocinar (`4c4cd70`).
- Operação do evento, estoque de camisetas e fluxos compactos (`8391eb2`).
- Histórico de cupons, devoluções e telas no celular (`9d4b666`); validação da compra de números e preservação das contas Mercado Pago (`8aafc6f`).
- Venda e financeiro do sorteio, comprovantes privados e vagas contadas só por inscrição confirmada (`a34225f`); taxas configuráveis, produtos extras e operação do sorteio (`e94be25`).
- Artes do evento unificadas e abas da gestão preservadas com htmx (`a52da19`); gestão organizada por evento e remoção de lotes sem perder histórico (`d3067ee`).
- Jornada do participante simplificada e confirmação da própria inscrição antes dos termos (`9d1f968`, `71e9bc1`).
- Molduras: área da foto maior, Story e Feed liberados após a inscrição (`192d627`, `eba17ea`, `f7e3b16`).
- Patrocinadores reutilizáveis entre eventos e financeiro de patrocínio (`c9dfc97`, `6b2d594`).
- Inscrição manual, checkout e conexão Mercado Pago simplificados (`ecfd184`).
- Endurecimento de acesso, documentos privados, uploads e isolamento de produção (`0879b05`, `09c4cf4`).
- Edição do catálogo, exportação completa de relatórios, máscaras de campos e guia de uso interno (`9d97c33`, `95f56e2`).
- Temas claro e escuro e regra de inscrição paga de piloto (`aff0a78`); outros ajustes de layout (`6b42f6e`, `78e88a5`, `b53eac1`).

## 22 a 24/10/2026

- Diálogos de pagamento com contagem regressiva do Pix e confirmação de recebimento (`8332153`); correções de CSRF e de layout no celular (`18a4486`, `c754ae3`, `4751f9f`).
- Perfil isolado de homologação do Mercado Pago e relatório de teste (`ccfc9b7`, `d307ee5`).
- Área do participante, operação de kits, rankings e conexão Mercado Pago (`cee3f91`); experiência móvel da trilha (`bf1a95f`).
- Identidade visual escura off-road, prévias de patrocinadores, preparação do sorteio, painel, financeiro, relatórios e checkout seguro (`2799b02`, `96e179e`, `8b00a77`).
- Identidade do cartaz do 3º Trilhão 2027, microsite por subdomínio e molduras Feed/Story (`e9dd0d8`).
- Script de deploy e remoção de credenciais do deploy (`42b2723`, `662c7eb`).
- **Primeira versão completa do Sistema Trilhas** (`b70e72f`).
