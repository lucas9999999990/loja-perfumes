from django.utils.http import url_has_allowed_host_and_scheme


def safe_next(request, default):
    """Devolve o parâmetro ?next= só se ele apontar para este mesmo site."""
    target = request.POST.get("next") or request.GET.get("next") or ""
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return target
    return default
