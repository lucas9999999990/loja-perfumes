import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# --- Leitura simples de .env (sem dependências extras) -----------------------
_env_file = BASE_DIR / ".env"
if _env_file.exists():
    for _line in _env_file.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if not _line or _line.startswith("#") or "=" not in _line:
            continue
        _key, _value = _line.split("=", 1)
        os.environ.setdefault(_key.strip(), _value.strip().strip('"').strip("'"))


def env(name, default=None):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    return str(os.environ.get(name, default)).strip().lower() in ("1", "true", "yes", "on")


def env_list(name, default=""):
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


# --- Segurança básica --------------------------------------------------------
DEFAULT_INSECURE_KEY = "dev-insecure-change-me"
SECRET_KEY = env("DJANGO_SECRET_KEY", DEFAULT_INSECURE_KEY)
DEBUG = env_bool("DJANGO_DEBUG", True)

if not DEBUG and SECRET_KEY == DEFAULT_INSECURE_KEY:
    raise ImproperlyConfigured("Defina DJANGO_SECRET_KEY em produção.")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

if not DEBUG:
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SSL_REDIRECT", True)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(env("DJANGO_HSTS_SECONDS", 3600))
    SECURE_CONTENT_TYPE_NOSNIFF = True

# --- Apps --------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sitemaps",
    "apps.customers",
    "apps.catalog",
    "apps.inventory",
    "apps.orders",
    "apps.cart",
    "apps.shipping",
    "apps.payments",
]

AUTH_USER_MODEL = "customers.User"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# Sem cron (ex.: PythonAnywhere gratuito), expira pedidos vencidos durante as visitas.
if env_bool("EXPIRE_ORDERS_ON_REQUEST", False):
    MIDDLEWARE.append("apps.orders.middleware.ExpireOrdersMiddleware")

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.catalog.context_processors.store",
                "apps.cart.context_processors.cart",
            ],
        },
    },
]

# --- Banco de dados ----------------------------------------------------------
if env("DB_NAME"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("DB_NAME"),
            "USER": env("DB_USER", "postgres"),
            "PASSWORD": env("DB_PASSWORD", ""),
            "HOST": env("DB_HOST", "localhost"),
            "PORT": env("DB_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Localização -------------------------------------------------------------
LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

# --- Arquivos estáticos e uploads -------------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# --- Regras da loja ----------------------------------------------------------
PENDING_ORDER_TTL_MINUTES = int(env("PENDING_ORDER_TTL_MINUTES", 1440))
LOW_STOCK_THRESHOLD = int(env("LOW_STOCK_THRESHOLD", 3))

# --- Identidade da loja (aparece no site e nos metadados) --------------------
STORE_NAME = env("STORE_NAME", "Perfumaria")
STORE_TAGLINE = env("STORE_TAGLINE", "Perfumes importados")
STORE_DESCRIPTION = env(
    "STORE_DESCRIPTION", "Perfumes importados das melhores marcas, com envio para todo o Brasil."
)

# --- Contas e sessão ----------------------------------------------------------
LOGIN_URL = "customers:login"
LOGIN_REDIRECT_URL = "customers:account"
LOGOUT_REDIRECT_URL = "catalog:home"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14
SESSION_COOKIE_SAMESITE = "Lax"
SECURE_REFERRER_POLICY = "same-origin"

SITE_URL = env("SITE_URL", "http://localhost:8000").rstrip("/")
STORE_LEGAL_NAME = env("STORE_LEGAL_NAME", "")
STORE_CNPJ = env("STORE_CNPJ", "")
STORE_CONTACT_EMAIL = env("STORE_CONTACT_EMAIL", "")
STORE_WHATSAPP = env("STORE_WHATSAPP", "")

# --- E-mail -------------------------------------------------------------------
EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", "")
EMAIL_PORT = int(env("EMAIL_PORT", 587))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", f"{STORE_NAME} <nao-responda@localhost>")
ADMIN_NOTIFY_EMAIL = env("ADMIN_NOTIFY_EMAIL", "")

# --- Mercado Pago -------------------------------------------------------------
MERCADOPAGO_ACCESS_TOKEN = env("MERCADOPAGO_ACCESS_TOKEN", "")
MERCADOPAGO_PUBLIC_KEY = env("MERCADOPAGO_PUBLIC_KEY", "")
MERCADOPAGO_WEBHOOK_SECRET = env("MERCADOPAGO_WEBHOOK_SECRET", "")
PIX_EXPIRATION_MINUTES = int(env("PIX_EXPIRATION_MINUTES", 30))
BOLETO_EXPIRATION_DAYS = int(env("BOLETO_EXPIRATION_DAYS", 3))

# --- Modo demonstração (portfólio) ---------------------------------------------
# Mostra um aviso em todas as páginas. Sem credenciais do Mercado Pago, troca o
# pagamento por um botão que simula a aprovação (nenhuma cobrança real).
DEMO_MODE = env_bool("DEMO_MODE", False)
DEMO_PAYMENTS = DEMO_MODE and not MERCADOPAGO_ACCESS_TOKEN

# --- Melhor Envio -------------------------------------------------------------
MELHOR_ENVIO_TOKEN = env("MELHOR_ENVIO_TOKEN", "")
MELHOR_ENVIO_SANDBOX = env_bool("MELHOR_ENVIO_SANDBOX", True)
MELHOR_ENVIO_CONTACT_EMAIL = env("MELHOR_ENVIO_CONTACT_EMAIL", "") or env("STORE_CONTACT_EMAIL", "contato@example.com")
STORE_ORIGIN_ZIP = "".join(ch for ch in env("STORE_ORIGIN_ZIP", "") if ch.isdigit())
SHIPPING_ALLOWED_SERVICES = env_list("SHIPPING_ALLOWED_SERVICES", "1,2")
SHIPPING_HANDLING_DAYS = int(env("SHIPPING_HANDLING_DAYS", 2))
if env("SHIPPING_FAKE") is not None:
    SHIPPING_FAKE = env_bool("SHIPPING_FAKE")
else:
    SHIPPING_FAKE = DEBUG and not MELHOR_ENVIO_TOKEN

# --- Logs ---------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
}
