# Loja de perfumes importados (Django)

Loja virtual feita do zero, sem plataformas prontas: catálogo, carrinho, cadastro de clientes, checkout,
pagamento (Mercado Pago: Pix, cartão e boleto), frete (Melhor Envio), painel administrativo, e-mails e deploy.

## O que tem

| Área | O que faz |
|---|---|
| **Vitrine** `/` `/perfumes/` | Home, busca, filtros (marca, público, concentração, volume, preço, estoque), ordenação, paginação, página do produto, SEO (JSON-LD, sitemap, robots) |
| **Carrinho** `/carrinho/` | Guardado na sessão, limitado ao estoque, revalidado a cada acesso |
| **Conta** `/conta/` | Cadastro (CPF validado), login por e-mail, recuperação de senha, dados, endereços (CEP preenche sozinho via ViaCEP), histórico de pedidos |
| **Checkout** `/checkout/` | Endereço → frete (cotado na hora) → forma de pagamento. O frete é recalculado no servidor ao criar o pedido |
| **Pagamento** | Pix (QR + copia e cola), boleto, cartão (Card Payment Brick: os dados do cartão não passam pelo seu servidor). Confirmação por webhook com assinatura validada, mais consulta de reforço |
| **Pedidos** | Estoque reservado ao criar; devolvido ao cancelar/expirar. Estados: aguardando pagamento → pago → em separação → enviado → entregue |
| **Painel** `/painel/` | Produtos (fotos, preço/estoque na listagem, alerta de estoque baixo), histórico de estoque, clientes, pedidos com ações: separar, enviar (com rastreio), entregar, consultar pagamento, cancelar com estorno |
| **E-mails** | Pedido recebido, pagamento confirmado, pedido enviado, recuperação de senha, aviso ao administrador |
| **Deploy** | Dockerfile + docker-compose (app, PostgreSQL, Caddy com HTTPS automático, rotina de expiração) |

## Rodando no seu computador

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # ajuste os valores
python manage.py makemigrations customers catalog orders inventory
python manage.py migrate
python manage.py createsuperuser   # login por e-mail
python manage.py runserver
```

- Loja: http://localhost:8000/ · Painel: http://localhost:8000/painel/
- Versione as pastas `migrations/` no Git. Rode `makemigrations` **antes** do primeiro `migrate` (o projeto usa usuário próprio).
  Se você já tinha rodado as migrações das etapas anteriores, rode `python manage.py makemigrations` de novo: os campos novos do pedido entram numa migração 0002.
- Em desenvolvimento, sem token do Melhor Envio, o frete usa valores de teste (PAC R$ 25 e SEDEX R$ 45) e os e-mails aparecem no terminal.
- Testes: `python manage.py test`

## Configurando as integrações

### Mercado Pago
1. Crie uma aplicação em *Suas integrações* e copie a **Public Key** e o **Access Token** de **teste** para o `.env`.
2. Em desenvolvimento use um túnel HTTPS (ex.: ngrok) e coloque a URL em `SITE_URL`.
3. Em *Webhooks*, cadastre `https://SEU-DOMINIO/pagamentos/webhook/mercadopago/` com o evento **Pagamentos** e copie a **assinatura secreta** para `MERCADOPAGO_WEBHOOK_SECRET`. Sem o segredo, o webhook só funciona com `DEBUG=True`.
4. Teste Pix, boleto e cartão com as contas e cartões de teste do Mercado Pago. Só depois troque para as credenciais de produção.

### Melhor Envio
1. Gere um token (sandbox para testar) e preencha `MELHOR_ENVIO_TOKEN`, `MELHOR_ENVIO_SANDBOX`, `MELHOR_ENVIO_CONTACT_EMAIL` e `STORE_ORIGIN_ZIP` (CEP de onde você envia).
2. `SHIPPING_ALLOWED_SERVICES` define quais serviços aparecem (1 = PAC, 2 = SEDEX; confira os IDs no sandbox). `SHIPPING_HANDLING_DAYS` soma dias de separação ao prazo.
3. Cadastre peso e medidas reais da embalagem em cada produto: o frete é calculado com elas.
4. A etiqueta é comprada e impressa no painel do Melhor Envio; depois informe o código de rastreio no pedido (painel > Pedidos > marcar como enviado).

### E-mail
Em produção use SMTP (variáveis `EMAIL_*` no `.env`). Sem isso nenhum e-mail sai do servidor.

## Colocando no ar (Docker)

```bash
cp .env.example .env     # preencha SECRET_KEY, DOMAIN, POSTGRES_PASSWORD, SITE_URL (https), integrações
docker compose up -d --build
docker compose exec web python manage.py createsuperuser
```

Aponte o DNS do domínio para o servidor (portas 80 e 443 abertas): o Caddy emite o HTTPS sozinho.
O serviço `cron` roda `expire_orders` a cada 5 minutos (devolve o estoque de pedidos não pagos).

Backup (rode todo dia, guarde fora do servidor):

```bash
docker compose exec -T db pg_dump -U perfumaria perfumaria | gzip > backup-$(date +%F).sql.gz
docker run --rm -v loja-perfumes_media_data:/media -v "$PWD":/out alpine tar czf /out/media-$(date +%F).tgz -C /media .
```

## Antes de abrir para clientes (checklist)

- [ ] Testou Pix, boleto e cartão (aprovado e recusado) com credenciais de teste, e o webhook chegando
- [ ] Trocou para credenciais de produção do Mercado Pago e do Melhor Envio
- [ ] `DJANGO_DEBUG=False`, `DJANGO_SECRET_KEY` única, `SITE_URL` com https, e-mail SMTP funcionando
- [ ] Preencheu `STORE_LEGAL_NAME`, `STORE_CNPJ`, contato; **revisou com um advogado** as páginas de Termos, Privacidade e Trocas (são modelos genéricos)
- [ ] Definiu com seu contador como emitir NF-e (a loja não emite nota fiscal)
- [ ] Cadastrou peso/medidas de todos os produtos; fez um pedido real de ponta a ponta
- [ ] Backup diário configurado e testado (restaurou uma vez)
- [ ] Criou um usuário de painel só para você (não use o mesmo e-mail de cliente) com senha forte

## Limitações conhecidas

- Não emite nota fiscal e não compra etiqueta de frete automaticamente.
- Ajustar o estoque no painel enquanto um cliente fecha um pedido do mesmo produto pode sobrescrever a reserva.
- A busca diferencia acentos (em PostgreSQL dá para ativar a extensão `unaccent`).
- Não há bloqueio de tentativas de login: use o Cloudflare (ou similar) na frente do site e considere `django-axes`.
- Fotos são servidas no tamanho original; gerar miniaturas é uma melhoria futura.

## Estrutura

```
config/            configurações e URLs
apps/catalog/      marcas, produtos, fotos, vitrine, SEO
apps/inventory/    histórico de movimentação de estoque
apps/customers/    clientes, endereços, conta
apps/cart/         carrinho em sessão
apps/orders/       pedidos, regras de estado, checkout, e-mails
apps/payments/     Mercado Pago (cliente, serviços, webhook)
apps/shipping/     Melhor Envio (cotação)
templates/ static/ visual (CSS e JS próprios, sem build)
deploy/            Caddyfile
```
