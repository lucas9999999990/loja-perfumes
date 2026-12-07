import json

from django.db.models import Count, Q
from django.utils.safestring import mark_safe
from django.views.generic import DetailView, ListView, TemplateView

from .filters import DEFAULT_SORT, SORTS, apply_filters, parse_filters
from .models import Brand, Product


def active_products():
    return Product.objects.filter(is_active=True).select_related("brand").prefetch_related("images")


def brands_with_products():
    return Brand.objects.annotate(n=Count("products", filter=Q(products__is_active=True))).filter(n__gt=0)


class HomeView(TemplateView):
    template_name = "catalog/home.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["latest"] = active_products().filter(stock__gt=0).order_by("-created_at", "-id")[:8]
        ctx["brands"] = brands_with_products().order_by("-n", "name")[:8]
        ctx["genders"] = Product.Gender.choices
        return ctx


class ProductListView(ListView):
    template_name = "catalog/product_list.html"
    context_object_name = "products"
    paginate_by = 12

    def get_queryset(self):
        self.brands = list(brands_with_products())
        self.volumes = list(
            Product.objects.filter(is_active=True).order_by("volume_ml").values_list("volume_ml", flat=True).distinct()
        )
        self.filters = parse_filters(
            self.request.GET, brand_slugs={b.slug for b in self.brands}, volumes=set(self.volumes)
        )
        return apply_filters(active_products(), self.filters)

    def _chips(self):
        """Filtros ativos, cada um com o link que o remove."""
        f, request = self.filters, self.request

        def url_without(key, value=None):
            query = request.GET.copy()
            query.pop("page", None)
            if value is None:
                query.pop(key, None)
            else:
                query.setlist(key, [v for v in query.getlist(key) if v != str(value)])
            encoded = query.urlencode()
            return request.path + ("?" + encoded if encoded else "")

        brand_names = {b.slug: b.name for b in self.brands}
        genders, concs = dict(Product.Gender.choices), dict(Product.Concentration.choices)
        chips = []
        if f["q"]:
            chips.append({"label": f"Busca: {f['q']}", "url": url_without("q")})
        chips += [{"label": brand_names[s], "url": url_without("marca", s)} for s in f["marca"]]
        chips += [{"label": genders[v], "url": url_without("publico", v)} for v in f["publico"]]
        chips += [{"label": concs[v], "url": url_without("concentracao", v)} for v in f["concentracao"]]
        chips += [{"label": f"{v} ml", "url": url_without("volume", v)} for v in f["volume"]]
        if f["preco_min"] is not None:
            chips.append({"label": f"A partir de R$ {f['preco_min']}", "url": url_without("preco_min")})
        if f["preco_max"] is not None:
            chips.append({"label": f"Até R$ {f['preco_max']}", "url": url_without("preco_max")})
        if f["disponivel"]:
            chips.append({"label": "Somente em estoque", "url": url_without("disponivel")})
        return chips

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        f, page = self.filters, ctx["page_obj"]
        chips = self._chips()
        ctx.update(
            brands=self.brands,
            volumes=self.volumes,
            genders=Product.Gender.choices,
            concentrations=Product.Concentration.choices,
            sorts=[(key, label) for key, (label, _) in SORTS.items()],
            filters=f,
            selected={k: set(f[k]) for k in ("marca", "publico", "concentracao", "volume")},
            chips=chips,
            total=page.paginator.count,
            noindex=bool(chips) or page.number > 1 or f["ordem"] != DEFAULT_SORT,
            page_links=[
                {"n": n, "ellipsis": n == page.paginator.ELLIPSIS, "current": n == page.number}
                for n in page.paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1)
            ],
        )
        return ctx


class ProductDetailView(DetailView):
    template_name = "catalog/product_detail.html"
    context_object_name = "product"

    def get_queryset(self):
        return active_products()

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        product = self.object
        related = active_products().exclude(pk=product.pk)
        same_brand = list(related.filter(brand=product.brand, stock__gt=0)[:4])
        if len(same_brand) < 4:
            ids = [p.pk for p in same_brand]
            same_brand += list(related.filter(gender=product.gender, stock__gt=0).exclude(pk__in=ids)[: 4 - len(same_brand)])
        ctx["related"] = same_brand

        request = self.request
        images = [request.build_absolute_uri(i.image.url) for i in product.images.all()]
        data = {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": f"{product.name} {product.volume_ml}ml",
            "sku": product.sku,
            "brand": {"@type": "Brand", "name": product.brand.name},
            "description": product.description or f"{product.name} - {product.get_concentration_display()}",
            "offers": {
                "@type": "Offer",
                "url": request.build_absolute_uri(product.get_absolute_url()),
                "priceCurrency": "BRL",
                "price": str(product.price),
                "availability": "https://schema.org/InStock" if product.in_stock else "https://schema.org/OutOfStock",
            },
        }
        if images:
            data["image"] = images
        # "<" escapado para o JSON nunca fechar a tag <script>
        ctx["jsonld"] = mark_safe(json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))
        return ctx
