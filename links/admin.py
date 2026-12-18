"""
Client links admin (contracts/admin.md § Client links).
"""

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.contrib.admin.widgets import AutocompleteSelect
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.forms.models import BaseInlineFormSet
from django.utils import timezone
from django.utils.html import format_html
from unfold.admin import ModelAdmin, TabularInline
from unfold.decorators import display

from catalog.models import Product
from catalog.pricing import final_price
from catalog.templatetags.money import ars

from .models import DISCOUNT_RANGE_MESSAGE, ClientLink, LinkItem


def public_url(link: ClientLink) -> str:
    return f"{settings.SITE_URL}{link.public_path}"


# --- Inline: products and discounts ----------------------------------------------------------


class PreloadedAutocompleteSelect(AutocompleteSelect):
    """Autocomplete that renders the selected option from an already-loaded object.

    Django's AutocompleteSelect runs one query per rendered widget to fetch the selected
    option's label, so a link with N items cost N queries. LinkItemForm hands it the row's
    product (loaded by LinkItemInline.get_queryset with its factory) so the label needs none.
    """

    preloaded = None

    def optgroups(self, name, value, attr=None):
        obj = self.preloaded
        selected = [str(v) for v in value if str(v) not in self.choices.field.empty_values]
        if obj is None or selected != [str(obj.pk)]:
            return super().optgroups(name, value, attr)
        options = []
        if not self.is_required:
            options.append(self.create_option(name, "", "", False, 0))
        label = self.choices.field.label_from_instance(obj)
        options.append(self.create_option(name, obj.pk, label, True, len(options)))
        return [(None, options, 0)]


class LinkItemForm(forms.ModelForm):
    discount_pct = forms.DecimalField(
        label="descuento %",
        max_digits=5,
        decimal_places=2,
        min_value=0,
        max_value=60,
        initial=0,
        error_messages={
            "min_value": DISCOUNT_RANGE_MESSAGE,
            "max_value": DISCOUNT_RANGE_MESSAGE,
            "max_digits": DISCOUNT_RANGE_MESSAGE,
            "max_whole_digits": DISCOUNT_RANGE_MESSAGE,
            "max_decimal_places": "Máximo 2 decimales.",
            "invalid": "Ingresá un número, por ejemplo 15 o 12.5.",
        },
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
        self.fields["product"].queryset = Product.objects.filter(allowed).select_related("factory")
        widget = getattr(self.fields["product"].widget, "widget", self.fields["product"].widget)
        if isinstance(widget, PreloadedAutocompleteSelect) and self.instance.product_id:
            widget.preloaded = self.instance.product


class LinkItemFormSet(BaseInlineFormSet):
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
        if kept == 0 and not any(form.errors for form in self.forms):
            raise ValidationError("Agregá al menos un producto.")

    def validate_unique(self):
        # Duplicates are reported per row with our own message in clean(); the DB unique
        # constraint stays as the last line of defense.
        return


class LinkItemInline(TabularInline):
    model = LinkItem
    form = LinkItemForm
    formset = LinkItemFormSet
    fields = ["product", "discount_pct", "position", "price_preview"]
    readonly_fields = ["price_preview"]
    autocomplete_fields = ["product"]
    extra = 1
    ordering = ["position", "id"]
    verbose_name = "producto"
    verbose_name_plural = "productos y descuentos"

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "product":
            kwargs["widget"] = PreloadedAutocompleteSelect(db_field, self.admin_site, using=kwargs.get("using"))
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_queryset(self, request):
        # Row labels use LinkItem.__str__ → "{product} en {link}" → product.factory (research.md §4).
        return super().get_queryset(request).select_related("product__factory", "link")

    @admin.display(description="precio actual → final")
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
    inlines = [LinkItemInline]
    list_display = ["client_label", "state_badge", "expires_on", "product_count", "copy_url", "updated_at"]
    list_filter = [StateFilter, "expires_on"]
    search_fields = ["client_label", "code"]
    actions = ["deactivate_links", "reactivate_links"]
    readonly_fields = ["code", "full_public_url", "created_at", "updated_at"]
    fieldsets = [
        (None, {"fields": ["client_label", "expires_on", "is_active"]}),
        ("Link público", {"fields": ["full_public_url", "code", "created_at", "updated_at"]}),
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_product_count=Count("items"))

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
        return obj._product_count

    @admin.display(description="link")
    def copy_url(self, obj: ClientLink) -> str:
        return _copyable(public_url(obj))

    @admin.display(description="URL pública")
    def full_public_url(self, obj: ClientLink) -> str:
        if not obj or not obj.pk:
            return "Se genera al guardar."
        return _copyable(public_url(obj))

    @admin.action(description="Desactivar", permissions=["change"])
    def deactivate_links(self, request, queryset):
        updated = queryset.update(is_active=False, updated_at=timezone.now())
        self.message_user(request, f"{updated} link(s) desactivado(s).", messages.SUCCESS)

    @admin.action(description="Reactivar", permissions=["change"])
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
