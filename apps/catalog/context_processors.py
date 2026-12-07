from django.conf import settings


def store(request):
    return {
        "STORE_NAME": settings.STORE_NAME,
        "STORE_TAGLINE": settings.STORE_TAGLINE,
        "STORE_DESCRIPTION": settings.STORE_DESCRIPTION,
        "STORE_LEGAL_NAME": settings.STORE_LEGAL_NAME,
        "STORE_CNPJ": settings.STORE_CNPJ,
        "STORE_CONTACT_EMAIL": settings.STORE_CONTACT_EMAIL,
        "STORE_WHATSAPP": settings.STORE_WHATSAPP,
        "DEMO_MODE": settings.DEMO_MODE,
    }
