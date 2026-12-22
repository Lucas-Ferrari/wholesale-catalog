"""
Client links admin (contracts/admin.md § Client links).
"""

from decimal import Decimal
from typing import cast

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.db.models import Count, Max, Q
from django.utils import timezone
from django.utils.html import format_html
from unfold.admin import ModelAdmin, TabularInline
from unfold.decorators import display
from unfold.forms import PaginationInlineFormSet
from unfold.widgets import UnfoldAdminCheckboxSelectMultipleWidget, UnfoldAdminDecimalFieldWidget

from catalog.models import Product
from catalog.pricing import final_price
from catalog.templatetags.money import ars

from .models import DISCOUNT_RANGE_MESSAGE, ClientLink, LinkItem


def public_url(link: ClientLink) -> str:
    return f"{settings.SITE_URL}{link.public_path}"


DISCOUNT_ERROR_MESSAGES = {
    "min_value": DISCOUNT_RANGE_MESSAGE,
    "max_value": DISCOUNT_RANGE_MESSAGE,
    "max_digits": DISCOUNT_RANGE_MESSAGE,
    "max_whole_digits": DISCOUNT_RANGE_MESSAGE,
    "max_decimal_places": "Máximo 2 decimales.",
    "invalid": "Ingresá un número, por ejemplo 15 o 12.5.",
}

BULK_HELP = (
    "Al guardar se agregan todos los productos activos de las marcas y líneas elegidas. Los que ya están en el "
    "link no cambian. Es una foto del momento: los productos que sumes después a una marca o línea no se "
    "agregan solos."
)


# --- Bulk add by brand or line (specs/004-bulk-add-by-brand) ----------------------------------


def _active_choices(field: str) -> list[tuple[str, str]]:
    """(value, "value (n)") for every brand or category that has active products."""
    rows = (
        Product.objects.filter(status=Product.Status.ACTIVE)
        .exclude(**{field: ""})
        .values(field)
        .annotate(total=Count("pk"))
        .order_by(field)
    )
    return [(row[field], f"{row[field]} ({row['total']})") for row in rows]


class ClientLinkForm(forms.ModelForm):
    add_brands = forms.MultipleChoiceField(
        label="marcas", required=False, widget=UnfoldAdminCheckboxSelectMultipleWidget
    )
    add_categories = forms.MultipleChoiceField(
        label="líneas (categoría)", required=False, widget=UnfoldAdminCheckboxSelectMultipleWidget
    )
    add_discount_pct = forms.DecimalField(
        label="descuento % para los agregados",
        required=False,
        max_digits=5,
        decimal_places=2,
        min_value=0,
        max_value=60,
        initial=0,
        widget=UnfoldAdminDecimalFieldWidget,
        error_messages=DISCOUNT_ERROR_MESSAGES,
    )

    class Meta:
        model = ClientLink
        fields = ["client_label", "expires_on", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        cast(forms.MultipleChoiceField, self.fields["add_brands"]).choices = _active_choices("brand")
        cast(forms.MultipleChoiceField, self.fields["add_categories"]).choices = _active_choices("category")

    def clean(self):
        data = super().clean() or {}
        brands, categories = data.get("add_brands"), data.get("add_categories")
        if brands or categories:
            # Kept on the instance so the inline formset can count them as products of the link.
            self.instance.bulk_product_ids = list(
                Product.objects.filter(Q(brand__in=brands or []) | Q(category__in=categories or []))
                .filter(status=Product.Status.ACTIVE)
                .order_by("brand", "name", "pk")
                .values_list("pk", flat=True)
            )
        return data


# --- Inline: products and discounts ----------------------------------------------------------


class LinkItemForm(forms.ModelForm):
    discount_pct = forms.DecimalField(
        label="descuento %",
        max_digits=5,
        decimal_places=2,
        min_value=0,
        max_value=60,
        initial=0,
        error_messages=DISCOUNT_ERROR_MESSAGES,
    )

    class Meta:
        model = LinkItem
        fields = ["product", "discount_pct", "position"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Deleted products can't be picked, but rows whose product was deleted later stay valid.
        allowed = Q(status__in=[Product.Status.ACTIVE, Product.Status.PAUSED])
        if self.instance.pk and self.instance.product_id:
            allowed |= Q(pk=self.instance.product_id)
        cast(forms.ModelChoiceField, self.fields["product"]).queryset = Product.objects.filter(allowed)


class LinkItemFormSet(PaginationInlineFormSet):
    def clean(self):
        super().clean()
        seen: set[int] = set()
        kept = 0
        for form in self.forms:
            data = getattr(form, "cleaned_data", None)
            if not data or data.get("DELETE"):
                continue
            product = data.get("product")
            if product is None:
                continue
            if product.pk in seen:
                form.add_error("product", "Este producto ya está en el link.")
            seen.add(product.pk)
            kept += 1
        if kept == 0 and not self._has_products_outside_the_forms() and not any(form.errors for form in self.forms):
            raise ValidationError("Agregá al menos un producto.")

    def _has_products_outside_the_forms(self) -> bool:
        """Rows on other pages, or products being added by brand or line in this same save."""
        if getattr(self.instance, "bulk_product_ids", None):
            return True
        if not self.instance.pk:
            return False
        on_this_page = [form.instance.pk for form in self.initial_forms]
        return self.instance.items.exclude(pk__in=on_this_page).exists()

    def validate_unique(self):
        # Duplicates are reported per row with our own message in clean(); the DB unique
        # constraint stays as the last line of defense.
        return


class LinkItemInline(TabularInline):
    model = LinkItem
    form = LinkItemForm
    formset = LinkItemFormSet
    # A page at a time: a 400+ row form would exceed DATA_UPLOAD_MAX_NUMBER_FIELDS (specs/004).
    per_page = 50
    template = "admin/links/linkitem_inline.html"
    fields = ["product", "discount_pct", "position", "price_preview"]
    readonly_fields = ["price_preview"]
    autocomplete_fields = ["product"]
    extra = 1
    ordering = ["position", "id"]
    verbose_name = "producto"
    verbose_name_plural = "productos y descuentos (guardá antes de cambiar de página)"

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("product")

    @admin.display(description="precio de lista → con descuento")
    def price_preview(self, obj: LinkItem) -> str:
        if not obj or not obj.pk:
            return "—"
        product = obj.product
        final = final_price(product.base_price, obj.discount_pct)
        marker = ""
        if product.status == Product.Status.DELETED:
            marker = " (producto eliminado)"
        elif product.status == Product.Status.PAUSED:
            marker = " (pausado)"
        return format_html("{} → <strong>{}</strong>{}", ars(product.base_price), ars(final), marker)


# --- Link list --------------------------------------------------------------------------------


class StateFilter(admin.SimpleListFilter):
    title = "estado"
    parameter_name = "estado"

    def lookups(self, request, model_admin):
        return ClientLink.State.choices

    def queryset(self, request, queryset):
        today = timezone.localdate()
        not_expired = Q(expires_on__isnull=True) | Q(expires_on__gte=today)
        match self.value():
            case ClientLink.State.ACTIVE:
                return queryset.filter(Q(is_active=True) & not_expired)
            case ClientLink.State.EXPIRED:
                return queryset.filter(is_active=True, expires_on__lt=today)
            case ClientLink.State.DEACTIVATED:
                return queryset.filter(is_active=False)
        return queryset


@admin.register(ClientLink)
class ClientLinkAdmin(ModelAdmin):
    form = ClientLinkForm
    inlines = [LinkItemInline]
    list_display = ["client_label", "state_badge", "expires_on", "product_count", "copy_url", "updated_at"]
    list_filter = [StateFilter, "expires_on"]
    search_fields = ["client_label", "code"]
    actions = ["deactivate_links", "reactivate_links"]
    readonly_fields = ["code", "full_public_url", "created_at", "updated_at"]
    fieldsets = [
        (None, {"fields": ["client_label", "expires_on", "is_active"]}),
        (
            "Agregar por marca o línea",
            {"fields": ["add_brands", "add_categories", "add_discount_pct"], "description": BULK_HELP},
        ),
        ("Link público", {"fields": ["full_public_url", "code", "created_at", "updated_at"]}),
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_product_count=Count("items"))

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        product_ids = getattr(form.instance, "bulk_product_ids", None)
        if product_ids is not None:
            self._add_products(request, form.instance, product_ids, form.cleaned_data["add_discount_pct"])

    def _add_products(self, request, link: ClientLink, product_ids: list[int], discount: Decimal | None) -> None:
        """Append the products that aren't in the link yet; rows already there keep their discount."""
        present = set(link.items.values_list("product_id", flat=True))
        last = link.items.aggregate(last=Max("position"))["last"]
        start = 0 if last is None else last + 1
        added = LinkItem.objects.bulk_create(
            LinkItem(link=link, product_id=pk, discount_pct=discount or Decimal("0"), position=position)
            for position, pk in enumerate((pk for pk in product_ids if pk not in present), start)
        )
        if added:
            self.message_user(request, f"{len(added)} producto(s) agregados por marca o línea.", messages.SUCCESS)
        else:
            self.message_user(
                request, "No se agregaron productos: los de esa marca o línea ya estaban en el link.", messages.INFO
            )

    @display(
        description="estado",
        label={
            ClientLink.State.ACTIVE.label: "success",
            ClientLink.State.EXPIRED.label: "warning",
            ClientLink.State.DEACTIVATED.label: "danger",
        },
    )
    def state_badge(self, obj: ClientLink) -> str:
        return ClientLink.State(obj.state).label

    @admin.display(description="productos", ordering="_product_count")
    def product_count(self, obj: ClientLink) -> int:
        return obj._product_count  # type: ignore[attr-defined]  # added by annotate() in get_queryset

    @admin.display(description="link")
    def copy_url(self, obj: ClientLink) -> str:
        return _copyable(public_url(obj))

    @admin.display(description="URL pública")
    def full_public_url(self, obj: ClientLink) -> str:
        if not obj or not obj.pk:
            return "Se genera al guardar."
        return _copyable(public_url(obj))

    @admin.action(description="Desactivar")
    def deactivate_links(self, request, queryset):
        updated = queryset.update(is_active=False, updated_at=timezone.now())
        self.message_user(request, f"{updated} link(s) desactivado(s).", messages.SUCCESS)

    @admin.action(description="Reactivar")
    def reactivate_links(self, request, queryset):
        updated = queryset.update(is_active=True, updated_at=timezone.now())
        self.message_user(request, f"{updated} link(s) reactivado(s).", messages.SUCCESS)


def _copyable(url: str) -> str:
    return format_html(
        '<span style="display:inline-flex;gap:6px;align-items:center">'
        '<a href="{0}" target="_blank" rel="noopener">{0}</a>'
        '<button type="button" class="border rounded px-2" '
        "onclick=\"navigator.clipboard.writeText('{0}');this.textContent='¡Copiado!'\">Copiar</button>"
        "</span>",
        url,
    )
