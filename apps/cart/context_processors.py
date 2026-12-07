from .cart import Cart


def cart(request):
    if not hasattr(request, "session"):
        return {"cart_count": 0}
    return {"cart_count": Cart(request).count}
