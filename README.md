# Perfumaria: loja virtual em Django

Loja virtual completa feita do zero, sem plataformas prontas: catálogo, carrinho, contas de cliente,
checkout com frete calculado, pagamento (Pix, cartão e boleto pelo Mercado Pago), painel administrativo
com controle de estoque, e-mails transacionais e deploy.

> **Projeto de portfólio.** A loja publicada roda em modo demonstração: nenhum pedido é real e nada é cobrado.

## Demonstração

**https://lucas061.pythonanywhere.com**

| Acesso | Login | Senha |
|---|---|---|
| Loja (cliente) | crie uma conta em *Entrar → Cadastre-se* | a sua |
| Painel (somente leitura) | `avaliador@demo.com` | `Avaliar-e9ZGIo` |

Painel: https://lucas061.pythonanywhere.com/painel/

Para ver o fluxo completo: crie uma conta (o CPF precisa ser válido; `529.982.247-25` é um CPF de teste),
cadastre um endereço, coloque um perfume no carrinho, finalize o pedido e clique em
**Simular pagamento aprovado**. O pedido muda para *Pago* pelo mesmo caminho de um pagamento real.

Na versão publicada, o frete usa valores fixos de teste, porque o plano gratuito da hospedagem bloqueia
APIs externas. Rodando localmente com um token do Melhor Envio, a cotação vem em tempo real.

## Destaques técnicos

- **Frete recalculado no servidor.** O valor que chega do navegador nunca é usado: ao fechar o pedido,
  o frete é cotado de novo no Melhor Envio com peso, medidas e valor declarado de cada item.
- **Estoque sem venda duplicada.** O estoque é reservado na criação do pedido, com bloqueio de linha
  (`select_for_update`), e devolvido quando o pedido é cancelado ou expira. Toda movimentação fica num
  histórico somente leitura, que serve de auditoria.
- **Pagamentos conciliados com segurança:**
  - o webhook do Mercado Pago tem a assinatura validada (HMAC-SHA256);
  - cada cobrança vai com chave de idempotência;
  - um pagamento com valor menor que o do pedido não o marca como pago;
  - um pagamento aprovado depois de um cancelamento gera alerta ao administrador.
- **Cartão sem dados sensíveis no servidor.** O formulário é o Card Payment Brick do Mercado Pago, e o
  servidor recebe só um token.
- **Ciclo de vida do pedido:** aguardando pagamento → pago → em separação → enviado (com rastreio) →
  entregue, com cancelamento e estorno pelo painel.
- **Modo demonstração** (`DEMO_MODE`): aviso em todas as páginas e pagamento simulado quando não há
  credenciais do gateway.
- **Front-end sem framework:** CSS e JS próprios, sem etapa de build. É mobile first, tem tema escuro
  automático e cuida de acessibilidade (link de pular para o conteúdo, rótulos ARIA, foco visível).
- **SEO:** dados estruturados (JSON-LD), sitemap, robots e URLs canônicas.
- **66 testes automatizados** (`python manage.py test`).

## Tecnologias

| Camada | Uso |
|---|---|
| Back-end | Python 3.13, Django 5.2 |
| Banco | PostgreSQL (produção) e SQLite (desenvolvimento) |
| Pagamento | Mercado Pago: Pix, boleto e cartão (Card Payment Brick), webhook |
| Frete | Melhor Envio (API de cotação) |
| Front-end | Templates do Django, CSS e JavaScript puros |
| Infraestrutura | Docker Compose: Gunicorn, PostgreSQL e Caddy (HTTPS automático); PythonAnywhere na demonstração |

## Rodando no seu computador

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
python manage.py migrate
python manage.py createsuperuser   # login por e-mail
python manage.py runserver
```

- Loja: http://localhost:8000/ · Painel: http://localhost:8000/painel/
- Sem credenciais, o projeto já funciona: o frete usa valores de teste, o pagamento é simulado
  (`DEMO_MODE=True`) e os e-mails aparecem no terminal.
- Testes: `python manage.py test`

## Configuração (`.env`)

| Variável | Para que serve |
|---|---|
| `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` | Básico do Django |
| `SITE_URL` | URL pública, usada nos e-mails e no webhook |
| `DEMO_MODE` | Aviso de loja demonstrativa e pagamento simulado |
| `MERCADOPAGO_ACCESS_TOKEN`, `MERCADOPAGO_PUBLIC_KEY`, `MERCADOPAGO_WEBHOOK_SECRET` | Pagamentos reais (use as credenciais de teste) |
| `MELHOR_ENVIO_TOKEN`, `MELHOR_ENVIO_SANDBOX`, `STORE_ORIGIN_ZIP` | Frete em tempo real |
| `SHIPPING_ALLOWED_SERVICES` | Serviços oferecidos (1 = PAC, 2 = SEDEX) |
| `EXPIRE_ORDERS_ON_REQUEST` | Expira pedidos vencidos durante as visitas, para hospedagens sem cron |
| `EMAIL_*` | SMTP em produção |

### Mercado Pago (modo de teste)
1. Em *Suas integrações*, crie uma aplicação e copie a **Public Key** e o **Access Token** de teste.
2. O webhook precisa de uma URL pública com HTTPS (em desenvolvimento, use o ngrok). Coloque a URL em
   `SITE_URL` e cadastre `https://SUA-URL/pagamentos/webhook/mercadopago/` com o evento **Pagamentos**.
3. Copie a assinatura secreta para `MERCADOPAGO_WEBHOOK_SECRET`.

### Melhor Envio (sandbox)
Gere um token com a permissão `shipping-calculate`. Depois preencha `MELHOR_ENVIO_TOKEN` e o CEP de origem
(`STORE_ORIGIN_ZIP`), e cadastre peso e medidas reais em cada produto.

## Deploy

**Docker (VPS):**
```bash
cp .env.example .env     # SECRET_KEY, DOMAIN, POSTGRES_PASSWORD, SITE_URL (https), DJANGO_DEBUG=False
docker compose up -d --build
docker compose exec web python manage.py createsuperuser
```
O Caddy emite o HTTPS sozinho, e o serviço `cron` roda `expire_orders` a cada 5 minutos.

**PythonAnywhere (versão de demonstração):** web app com Python 3.13, virtualenv próprio, arquivos estáticos
e fotos mapeados em `/static/` e `/media/`, *Force HTTPS* ligado e `EXPIRE_ORDERS_ON_REQUEST=True`, já que o
plano gratuito não tem tarefas agendadas.

## Limitações conhecidas

- Não emite nota fiscal e não compra a etiqueta de frete automaticamente.
- Ajustar o estoque no painel enquanto um cliente fecha um pedido do mesmo produto pode sobrescrever a reserva.
- A busca diferencia acentos (no PostgreSQL, dá para ativar a extensão `unaccent`).
- Não há bloqueio de tentativas de login (sugestão: `django-axes` ou Cloudflare).
- As fotos são servidas no tamanho original, sem miniaturas.

## Estrutura

```
config/            configurações e URLs
apps/catalog/      marcas, produtos, fotos, vitrine, SEO
apps/inventory/    histórico de movimentação de estoque
apps/customers/    clientes, endereços, conta
apps/cart/         carrinho em sessão
apps/orders/       pedidos, regras de estado, checkout, e-mails
apps/payments/     Mercado Pago (cliente, serviços, webhook) e pagamento simulado
apps/shipping/     Melhor Envio (cotação)
templates/ static/ visual (CSS e JS próprios, sem build)
deploy/            Caddyfile
```
