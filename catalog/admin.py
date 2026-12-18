"""
Products and factories admin (contracts/admin.md § Products, § Factories).
"""

from django import forms
from django.contrib import admin, messages
from django.contrib.admin import helpers
from django.contrib.admin.options import ActionLocation
from django.contrib.auth.models import Group, User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from unfold.admin import ModelAdmin, TabularInline
from unfold.contrib.filters.admin import RelatedDropdownFilter
from unfold.widgets import (
    UnfoldAdminDecimalFieldWidget,
    UnfoldAdminSelectWidget,
    UnfoldAdminSingleDateWidget,
    UnfoldAdminTextInputWidget,
)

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


def _products_label(count: int) -> str:
    return f"{count} producto{'' if count == 1 else 's'}"


class FactoryProductInline(TabularInline):
    """Bulk product entry on the factory page (FR-209, FR-210; research.md §8).

    The fields reuse the model's validators, so rows follow the product form's rules. Django
    validates the factory form and every row before saving anything (`all_valid` inside one
    transaction), so one invalid row saves nothing. New rows get the model defaults: active, ARS.
    """

    model = Product
    fk_name = "factory"
    fields = ["name", "base_price", "sku", "size_curve", "colors", "status_label"]
    readonly_fields = ["status_label"]
    extra = 3
    # Keeps a save under DATA_UPLOAD_MAX_NUMBER_FIELDS (~53 rows × ~8 fields per POST).
    per_page = 50
    can_delete = False  # products are never physically deleted (FR-002)
    show_change_link = True  # photos, description, category… on the full product form
    verbose_name = "producto"
    verbose_name_plural = "Productos de esta fábrica"

    def get_queryset(self, request):
        # `pk` breaks name ties so inline pages are stable. Each row shows str(product), which
        # reads product.factory: the formset only sets factory_id, so load it with the rows.
        return super().get_queryset(request).not_deleted().select_related("factory").order_by("name", "pk")

    @admin.display(description="estado")
    def status_label(self, obj: Product) -> str:
        return obj.get_status_display() if obj and obj.pk else "—"


@admin.register(Factory)
class FactoryAdmin(ModelAdmin):
    """Factories are admin-only: never shown to clients (FR-208)."""

    list_display = ["name", "contact", "product_count"]
    # Also powers the product form's factory autocomplete (admin check E040).
    search_fields = ["name"]
    ordering = ["name_key"]
    fields = ["name", "contact", "notes"]
    inlines = [FactoryProductInline]

    def get_queryset(self, request):
        live = Q(products__status__in=[Product.Status.ACTIVE, Product.Status.PAUSED])
        return super().get_queryset(request).annotate(_product_count=Count("products", filter=live))

    @admin.display(description="productos", ordering="_product_count")
    def product_count(self, obj: Factory) -> int:
        return obj._product_count

    def get_deleted_objects(self, objs, request):
        """Factories with products (any status) can't be deleted: say why, in words (FR-206).

        Django still renders its protected-objects page listing the products; this adds a
        message naming each blocked factory and its product count. Used by the single delete
        view and the bulk "delete selected" action.
        """
        deleted, model_count, perms_needed, protected = super().get_deleted_objects(objs, request)
        if protected:
            # Products can never be deleted (ProductAdmin.has_delete_permission), so Django would
            # show "your account lacks permission to delete: producto" instead of the protected
            # list. Nothing is deleted while anything is protected, so that note only misleads.
            # Any other missing permission (e.g. on the factory itself) is still reported.
            perms_needed = perms_needed - {Product._meta.verbose_name}
            blocked = (
                Factory.objects.filter(pk__in=[factory.pk for factory in objs])
                .annotate(total=Count("products"))
                .filter(total__gt=0)
                .order_by("name_key")
            )
            for factory in blocked:
                self.message_user(
                    request,
                    f"No se puede eliminar la fábrica «{factory.name}» porque todavía tiene "
                    f"{_products_label(factory.total)} (se cuentan también los pausados y eliminados). "
                    "Primero pasá esos productos a otra fábrica.",
                    messages.ERROR,
                )
        return deleted, model_count, perms_needed, protected


class StatusFilter(admin.SimpleListFilter):
    """Default view hides deleted products; "Eliminados" shows only them (FR-002)."""

    title = "estado"
    parameter_name = "estado"

    def __init__(self, request, params, model, model_admin):
        super().__init__(request, params, model, model_admin)
        # With `list_filter_submit`, Unfold's link-filter template (admin/filter.html) re-emits
        # the active choice as a hidden input of the filter form, but only for filters exposing
        # `lookup_kwarg` / `lookup_val` (Django's field filters). Without these, applying the
        # factory dropdown on "Eliminados" or "Pausados" silently dropped `estado`.
        self.lookup_kwarg = self.parameter_name
        self.lookup_val = [self.value()] if self.value() else []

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
        if not value:  # absent or an empty `estado=` both mean "Todos (sin eliminados)"
            return queryset.not_deleted()
        return queryset.filter(status=value)


class ProductImageInline(TabularInline):
    model = ProductImage
    fields = ["preview", "original", "color", "position"]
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


class AssignFactoryForm(forms.Form):
    factory = forms.ModelChoiceField(
        label="Fábrica",
        queryset=Factory.objects.order_by("name_key"),
        widget=UnfoldAdminSelectWidget,
    )


class CreateLinkForm(forms.Form):
    client_label = forms.CharField(label="Cliente", max_length=120, widget=UnfoldAdminTextInputWidget)
    discount_pct = forms.DecimalField(
        label="Descuento % para todos",
        initial=0,
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(60)],
        widget=UnfoldAdminDecimalFieldWidget,
        help_text="Entre 0 y 60. Después podés cambiarlo producto por producto.",
    )
    expires_on = forms.DateField(label="Vence el", required=False, widget=UnfoldAdminSingleDateWidget)


ASSIGN_PREVIEW_LIMIT = 50


@admin.register(Product)
class ProductAdmin(ModelAdmin):
    form = ProductAdminForm
    inlines = [ProductImageInline]
    list_display = ["cover_thumbnail", "name", "factory_column", "price", "status", "updated_at"]
    list_display_links = ["name"]
    list_select_related = ["factory"]
    list_filter = [StatusFilter, ("factory", RelatedDropdownFilter), "category"]
    # Unfold applies dropdown filters only through its filter form ("Aplicar filtros" button;
    # Unfold ships no es-AR catalog, the string comes from locale/es_AR).
    list_filter_submit = True
    autocomplete_fields = ["factory"]
    search_fields = ["name", "sku", "factory__name"]
    ordering = ["factory__name_key", "name"]
    actions = [
        "pause_products",
        "reactivate_products",
        "soft_delete_products",
        "restore_products",
        "assign_factory",
        "create_link",
    ]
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

    @admin.display(description="fábrica", ordering="factory__name_key")
    def factory_column(self, obj: Product) -> str:
        return obj.factory.name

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

    @admin.action(description="Pausar", permissions=["change"])
    def pause_products(self, request, queryset):
        self._transition(request, queryset, Product.Status.PAUSED, "pausados")

    @admin.action(description="Reactivar", permissions=["change"])
    def reactivate_products(self, request, queryset):
        self._transition(request, queryset, Product.Status.ACTIVE, "reactivados")

    @admin.action(description="Eliminar", permissions=["change"])
    def soft_delete_products(self, request, queryset):
        self._transition(request, queryset, Product.Status.DELETED, "eliminados")

    @admin.action(description="Restaurar (queda pausado)", permissions=["change"])
    def restore_products(self, request, queryset):
        restorable = queryset.filter(status=Product.Status.DELETED)
        self._transition(request, restorable, Product.Status.PAUSED, "restaurados")
        if skipped := queryset.count() - restorable.count():
            self.message_user(request, f"{skipped} producto(s) no estaban eliminados.", messages.WARNING)

    # --- Factory action (FR-211; research.md §9) -------------------------------------------

    @admin.action(description="Asignar fábrica", permissions=["change"])
    def assign_factory(self, request, queryset):
        """Move the selection to one factory after a confirmation page.

        The page's form posts back to the changelist (same querystring) with `action`,
        `post=yes`, the selected ids and `select_across`, and never `index`: that is what makes
        Django route it to this action again (see the template).
        """
        form = AssignFactoryForm(request.POST if "post" in request.POST else None)
        if form.is_bound and form.is_valid():
            target = form.cleaned_data["factory"]
            total = queryset.count()
            if not total:
                # e.g. "select all" over a filter that no longer matches anything.
                self.message_user(request, "No había productos seleccionados.", messages.WARNING)
                return None
            changed = (
                Product.objects.filter(pk__in=queryset.values("pk"))
                .exclude(factory=target)
                .update(factory=target, updated_at=timezone.now())
            )
            if changed:
                self.message_user(
                    request, f"{changed} producto(s) asignado(s) a «{target.name}».", messages.SUCCESS
                )
            if unchanged := total - changed:
                self.message_user(request, f"{unchanged} producto(s) ya estaban en esa fábrica.", messages.INFO)
            return None

        total = queryset.count()
        preview = list(queryset.select_related("factory")[:ASSIGN_PREVIEW_LIMIT])
        context = {
            **self.admin_site.each_context(request),
            "title": "Asignar fábrica",
            "opts": self.opts,
            "form": form,
            "total": total,
            "preview": preview,
            "rest": total - len(preview),
            "selected_ids": request.POST.getlist(helpers.ACTION_CHECKBOX_NAME),
            "select_across": request.POST.get("select_across") == "1",
            "action_checkbox_name": helpers.ACTION_CHECKBOX_NAME,
            "form_url": request.get_full_path(),
            "media": self.media + form.media,
        }
        return TemplateResponse(request, "admin/catalog/product/assign_factory.html", context)

    # --- Client link from a selection -----------------------------------------------------------

    def has_create_link_permission(self, request) -> bool:
        return request.user.has_perm("links.add_clientlink")

    @admin.action(description="Crear link para cliente", permissions=["create_link"])
    def create_link(self, request, queryset):
        """Create a client link with the selected products (deleted ones are left out)."""
        from links.models import ClientLink, LinkItem

        products = list(queryset.not_deleted())
        form = CreateLinkForm(request.POST if "post" in request.POST else None)
        if form.is_bound and form.is_valid():
            if not products:
                self.message_user(request, "No había productos disponibles para el link.", messages.WARNING)
                return None
            with transaction.atomic():
                link = ClientLink.objects.create(
                    client_label=form.cleaned_data["client_label"],
                    expires_on=form.cleaned_data["expires_on"],
                )
                LinkItem.objects.bulk_create(
                    LinkItem(link=link, product=product, discount_pct=form.cleaned_data["discount_pct"], position=n)
                    for n, product in enumerate(products)
                )
            self.message_user(
                request, f"Link para «{link.client_label}» creado con {len(products)} producto(s).", messages.SUCCESS
            )
            return HttpResponseRedirect(reverse("admin:links_clientlink_change", args=[link.pk]))

        skipped = queryset.count() - len(products)
        context = {
            **self.admin_site.each_context(request),
            "title": "Crear link para cliente",
            "opts": self.opts,
            "form": form,
            "total": len(products),
            "skipped": skipped,
            "preview": products[:ASSIGN_PREVIEW_LIMIT],
            "rest": max(len(products) - ASSIGN_PREVIEW_LIMIT, 0),
            "selected_ids": request.POST.getlist(helpers.ACTION_CHECKBOX_NAME),
            "select_across": request.POST.get("select_across") == "1",
            "action_checkbox_name": helpers.ACTION_CHECKBOX_NAME,
            "form_url": request.get_full_path(),
            "media": self.media + form.media,
        }
        return TemplateResponse(request, "admin/catalog/product/create_link.html", context)
