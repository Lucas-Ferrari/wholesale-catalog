"""
Staging for supplier imports (constitution VI). Nothing here is catalog data: a batch is a snapshot
of the uploaded files, kept until the administrator confirms or discards it.
"""

from django.db import models

from catalog.models import Product


class ImportBatch(models.Model):
    class Status(models.TextChoices):
        STAGED = "staged", "Pendiente de confirmar"
        APPLIED = "applied", "Aplicada"
        DISCARDED = "discarded", "Descartada"

    created_at = models.DateTimeField("subida", auto_now_add=True)
    applied_at = models.DateTimeField("aplicada", null=True, blank=True)
    status = models.CharField("estado", max_length=10, choices=Status.choices, default=Status.STAGED)
    # The factory's name as typed. Matched case-insensitively; a new factory is created only on confirm.
    factory_name = models.CharField("fábrica", max_length=120)
    currency = models.CharField("moneda", max_length=3, choices=Product.Currency.choices, default=Product.Currency.ARS)
    files = models.JSONField("archivos", default=list)
    rows = models.JSONField("filas", default=list)  # StagedRow.to_json()
    warnings = models.JSONField("avisos", default=list)
    summary = models.JSONField("resultado", default=dict)
    # Photo code -> list code (both as match keys, "" for none) chosen by the administrator.
    assignments = models.JSONField("códigos de fotos asignados", default=dict, blank=True)

    class Meta:
        verbose_name = "importación"
        verbose_name_plural = "importaciones"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Importación {self.pk} ({self.factory_name})"
