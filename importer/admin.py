"""
Upload -> preview -> confirm. A custom view because the admin's forms cannot express "review a computed
diff and confirm it" (specs/006-pdf-import/plan.md).
"""

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.core.files.storage import default_storage
from django.http import FileResponse, Http404, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import format_html
from unfold.admin import ModelAdmin

from .models import ImportBatch
from .parsers import ImportFileError
from .service import StalePreview, apply_batch, assign_codes, discard, plan_for, stage, staged_photos

MAX_PDF_BYTES = 30 * 1024 * 1024
MAX_TOTAL_BYTES = 60 * 1024 * 1024  # all files are read into memory (512 MB instance)
MAX_FILES = 8


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    widget = MultipleFileInput

    def clean(self, data, initial=None):
        files = data if isinstance(data, list | tuple) else [data]
        if len(files) > MAX_FILES:
            raise forms.ValidationError(f"Subí como máximo {MAX_FILES} archivos por vez.")
        cleaned = [super(MultipleFileField, self).clean(f, initial) for f in files]
        for f in cleaned:
            if f.size > MAX_PDF_BYTES:
                raise forms.ValidationError(f"«{f.name}» supera los {MAX_PDF_BYTES // 1024 // 1024} MB.")
        if sum(f.size for f in cleaned) > MAX_TOTAL_BYTES:
            raise forms.ValidationError(f"Entre todos superan los {MAX_TOTAL_BYTES // 1024 // 1024} MB.")
        return cleaned


class UploadForm(forms.Form):
    factory = forms.CharField(
        label="Fábrica",
        max_length=120,
        initial="Gummi",
        help_text="Si ya existe (no importan las mayúsculas) se usa esa; si no, se crea al confirmar.",
    )
    pdfs = MultipleFileField(
        label="PDFs del proveedor",
        help_text="Listas de precios y fotocatálogos; podés elegir varios a la vez.",
        widget=MultipleFileInput(attrs={"accept": "application/pdf"}),
    )


@admin.register(ImportBatch)
class ImportBatchAdmin(ModelAdmin):
    list_display = ["__str__", "created_at", "status", "open_link"]
    list_filter = ["status"]

    @admin.display(description="")
    def open_link(self, obj: ImportBatch) -> str:
        label = "Revisar y confirmar" if obj.status == ImportBatch.Status.STAGED else "Ver"
        return format_html('<a href="{}">{}</a>', reverse("admin:importer_preview", args=[obj.pk]), label)

    def has_delete_permission(self, request, obj=None) -> bool:
        return False

    def get_urls(self):
        view = self.admin_site.admin_view
        return [
            path("<int:pk>/preview/", view(self.preview_view), name="importer_preview"),
            path("<int:pk>/photo/<str:filename>", view(self.photo_view), name="importer_photo"),
            *super().get_urls(),
        ]

    def change_view(self, request, object_id, form_url="", extra_context=None):
        return HttpResponseRedirect(reverse("admin:importer_preview", args=[object_id]))

    def _require(self, request) -> None:
        # Importing writes products, so it needs the same permissions as editing them by hand.
        if not request.user.has_perms(["catalog.add_product", "catalog.change_product"]):
            raise PermissionDenied

    def add_view(self, request, form_url="", extra_context=None):
        self._require(request)
        form = UploadForm(request.POST or None, request.FILES or None)
        if request.method == "POST" and form.is_valid():
            uploads = [(f.name, f.read()) for f in form.cleaned_data["pdfs"]]
            try:
                batch = stage(uploads, form.cleaned_data["factory"].strip())
            except ImportFileError as error:
                form.add_error("pdfs", str(error))
            else:
                return HttpResponseRedirect(reverse("admin:importer_preview", args=[batch.pk]))
        context = {**self.admin_site.each_context(request), "title": "Importar PDFs del proveedor", "form": form}
        context["opts"] = self.model._meta
        return TemplateResponse(request, "admin/importer/upload.html", context)

    def preview_view(self, request, pk: int):
        self._require(request)
        batch = get_object_or_404(ImportBatch, pk=pk)
        if request.method == "POST":
            response = self._confirm(request, batch)
            if response:
                return response
            batch.refresh_from_db()

        staged = batch.status == ImportBatch.Status.STAGED
        context = {
            **self.admin_site.each_context(request),
            "title": str(batch),
            "opts": self.model._meta,
            "batch": batch,
            "plan": plan_for(batch) if staged else None,
        }
        return TemplateResponse(request, "admin/importer/preview.html", context)

    def _confirm(self, request, batch: ImportBatch):
        try:
            if "discard" in request.POST:
                discard(batch)
                self.message_user(request, "Importación descartada; el catálogo no cambió.", messages.INFO)
                return HttpResponseRedirect(reverse("admin:importer_importbatch_changelist"))
            chosen = {k.removeprefix("assign-"): v for k, v in request.POST.items() if k.startswith("assign-")}
            changed = assign_codes(batch, chosen)
            if changed or "save_codes" in request.POST:
                # Never apply choices the administrator has not seen in the preview.
                message = "Asignaciones guardadas. Revisá la vista previa y confirmá."
                self.message_user(request, message, messages.INFO)
                return HttpResponseRedirect(reverse("admin:importer_preview", args=[batch.pk]))
            if plan_for(batch).factory is None and not request.user.has_perm("catalog.add_factory"):
                raise PermissionDenied
            summary = apply_batch(batch, "pause" in request.POST, request.POST.get("fingerprint", ""))
        except StalePreview as error:
            self.message_user(request, str(error), messages.WARNING)
            return None
        self.message_user(
            request,
            f"Importación aplicada: {summary['new']} productos nuevos, {summary['updated']} actualizados "
            f"({summary['price_changes']} cambios de precio), {summary['paused']} pausados, "
            f"{summary['photos']} fotos.",
            messages.SUCCESS,
        )
        return HttpResponseRedirect(reverse("admin:catalog_product_changelist"))

    def photo_view(self, request, pk: int, filename: str):
        self._require(request)
        batch = get_object_or_404(ImportBatch, pk=pk)
        name = f"imports/{batch.pk}/{filename}"
        if name not in staged_photos(batch) or not default_storage.exists(name):
            raise Http404
        return FileResponse(default_storage.open(name), content_type="image/jpeg")
