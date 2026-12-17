"""
Products and factories admin (contracts/admin.md § Products, § Factories).
"""

from django import forms
from django.contrib import admin, messages
from django.contrib.admin.options import ActionLocation
from django.contrib.auth.models import Group, User
from django.urls import reverse
from django.utils.html import format_html
from unfold.admin import ModelAdmin, TabularInline

from .models import Factory, Product, ProductImage
from .templatetags.money import ars

# Accounts exist only via `createsuperuser` / `changepassword` (constitution IV):
# no user or group screens in the admin.
admin.site.unregister(User)
admin.site.unregister(Group)


def _thumbnail(image: ProductImage | None, size: int = 56) -> str:
    if image is None or not image.rendition_480:
        return "—"
    url = reverse("rendition", args=[image.rendition_480_filename])
    return format_html(
        '<img src="{}" alt="" width="{}" height="{}" style="object-fit:cover;border-radius:6px">',
        url,
        size,
        size,
    )


@admin.register(Factory)
class FactoryAdmin(ModelAdmin):
    """Minimal registration (tasks.md T008); the full factory screen comes with US1."""

    search_fields = ["name"]
    ordering = ["name_key"]


class StatusFilter(admin.SimpleListFilter):
    """Default view hides deleted products; "Eliminados" shows only them (FR-002)."""

    title = "estado"
    parameter_name = "estado"

    def lookups(self, request, model_admin):
        return [
            (Product.Status.ACTIVE, "Activos"),
            (Product.Status.PAUSED, "Pausados"),
            (Product.Status.DELETED, "Eliminados"),
        ]

    def choices(self, changelist):
        # The first choice is Django's "All"; here it means "everything except deleted".
        for index, choice in enumerate(super().choices(changelist)):
            if index == 0:
                choice["display"] = "Todos (sin eliminados)"
            yield choice

    def queryset(self, request, queryset):
        value = self.value()
        if value is None:
            return queryset.not_deleted()
        return queryset.filter(status=value)


class ProductImageInline(TabularInline):
    model = ProductImage
    fields = ["preview", "original", "position"]
    readonly_fields = ["preview"]
    extra = 1
    max_num = 5
    ordering = ["position", "id"]
    verbose_name = "imagen"
    verbose_name_plural = "imágenes (la primera es la portada)"

    @admin.display(description="vista previa")
    def preview(self, obj: ProductImage) -> str:
        return _thumbnail(obj if obj and obj.pk else None, size=72)

    def get_formset(self, request, obj=None, **kwargs):
        formset = super().get_formset(request, obj, **kwargs)
        formset.validate_max = True
        return formset


class ProductAdminForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = "__all__"

    def clean_status(self):
        new = self.cleaned_data["status"]
        if self.instance.pk and not Product.can_transition(self.instance.status, new):
            current = Product.Status(self.instance.status).label
            target = Product.Status(new).label
            raise forms.ValidationError(
                f"No se puede pasar de «{current}» a «{target}». "
                "Un producto eliminado primero se restaura (queda pausado) y después se reactiva."
            )
        return new


@admin.register(Product)
class ProductAdmin(ModelAdmin):
    form = ProductAdminForm
    inlines = [ProductImageInline]
    list_display = ["cover_thumbnail", "name", "factory", "price", "status", "updated_at"]
    list_display_links = ["name"]
    list_filter = [StatusFilter, "factory", "category"]
    search_fields = ["name", "sku", "factory__name"]
    ordering = ["factory__name_key", "name"]
    actions = ["pause_products", "reactivate_products", "soft_delete_products", "restore_products"]
    fieldsets = [
        (None, {"fields": ["name", "factory", "base_price", "currency", "status"]}),
        (
            "Datos opcionales",
            {"fields": ["sku", "size_curve", "min_bundle_qty", "colors", "category", "description"]},
        ),
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("factory").prefetch_related("images")

    def get_search_results(self, request, queryset, search_term):
        """The link product picker offers only active and paused products (data-model.md § LinkItem)."""
        queryset, may_have_duplicates = super().get_search_results(request, queryset, search_term)
        if (
            request.path.endswith("/autocomplete/")
            and request.GET.get("app_label") == "links"
            and request.GET.get("model_name") == "linkitem"
            and request.GET.get("field_name") == "product"
        ):
            queryset = queryset.not_deleted()
        return queryset, may_have_duplicates

    # --- Columns --------------------------------------------------------------------------

    @admin.display(description="")
    def cover_thumbnail(self, obj: Product) -> str:
        return _thumbnail(obj.cover)

    @admin.display(description="precio base", ordering="base_price")
    def price(self, obj: Product) -> str:
        return ars(obj.base_price)

    # --- No physical deletion (FR-002) ----------------------------------------------------

    def has_delete_permission(self, request, obj=None) -> bool:
        return False

    def get_actions(self, request, action_location=ActionLocation.CHANGE_LIST):
        actions = super().get_actions(request, action_location=action_location)
        actions.pop("delete_selected", None)
        return actions

    # --- Status actions ---------------------------------------------------------------------

    def _transition(self, request, queryset, new_status: str, verb: str) -> None:
        changed = skipped = 0
        for product in queryset:
            if product.status != new_status and Product.can_transition(product.status, new_status):
                product.status = new_status
                product.save(update_fields=["status", "updated_at"])
                changed += 1
            else:
                skipped += 1
        if changed:
            self.message_user(request, f"{changed} producto(s) {verb}.", messages.SUCCESS)
        if skipped:
            self.message_user(
                request, f"{skipped} producto(s) no se modificaron (estado no compatible).", messages.WARNING
            )

    @admin.action(description="Pausar")
    def pause_products(self, request, queryset):
        self._transition(request, queryset, Product.Status.PAUSED, "pausados")

    @admin.action(description="Reactivar")
    def reactivate_products(self, request, queryset):
        self._transition(request, queryset, Product.Status.ACTIVE, "reactivados")

    @admin.action(description="Eliminar")
    def soft_delete_products(self, request, queryset):
        self._transition(request, queryset, Product.Status.DELETED, "eliminados")

    @admin.action(description="Restaurar (queda pausado)")
    def restore_products(self, request, queryset):
        restorable = queryset.filter(status=Product.Status.DELETED)
        self._transition(request, restorable, Product.Status.PAUSED, "restaurados")
        if skipped := queryset.count() - restorable.count():
            self.message_user(request, f"{skipped} producto(s) no estaban eliminados.", messages.WARNING)
