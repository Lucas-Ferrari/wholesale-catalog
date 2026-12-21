"""
Catalog entities: data-model.md § Product and § ProductImage.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.signals import post_delete, pre_delete
from django.dispatch import receiver

from .images import delete_files, generate_renditions, rendition_filename, validate_image

MAX_IMAGES_PER_PRODUCT = 5

PRODUCT_DELETION_MESSAGE = (
    'Products are never physically deleted. Set status="deleted" instead '
    "(product.status = Product.Status.DELETED; product.save()), "
    'or queryset.update(status="deleted") for many.'
)


class ProductDeletionError(RuntimeError):
    """Raised on any attempt to physically delete a Product."""


class ProductQuerySet(models.QuerySet):
    def delete(self):
        raise ProductDeletionError(PRODUCT_DELETION_MESSAGE)

    def not_deleted(self):
        return self.exclude(status=Product.Status.DELETED)

    def deleted(self):
        return self.filter(status=Product.Status.DELETED)


class Product(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Activo"
        PAUSED = "paused", "Pausado"
        DELETED = "deleted", "Eliminado"

    class Currency(models.TextChoices):
        ARS = "ARS", "Peso argentino (ARS)"

    # Allowed status transitions (data-model.md § Product status lifecycle).
    TRANSITIONS: dict[str, set[str]] = {
        Status.ACTIVE: {Status.PAUSED, Status.DELETED},
        Status.PAUSED: {Status.ACTIVE, Status.DELETED},
        Status.DELETED: {Status.PAUSED},
    }

    name = models.CharField("nombre / modelo", max_length=200)
    brand = models.CharField("marca / fábrica", max_length=120)
    base_price = models.DecimalField(
        "precio base",
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"), "El precio debe ser mayor a 0.")],
    )
    currency = models.CharField("moneda", max_length=3, choices=Currency.choices, default=Currency.ARS)
    status = models.CharField("estado", max_length=10, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    sku = models.CharField("SKU / código", max_length=60, blank=True)
    size_curve = models.CharField("curva de talles", max_length=120, blank=True)
    min_bundle_qty = models.PositiveIntegerField("cantidad mínima", null=True, blank=True)
    colors = models.CharField("colores", max_length=200, blank=True, help_text="Separados por coma.")
    category = models.CharField("categoría", max_length=80, blank=True)
    description = models.TextField("descripción", blank=True)
    created_at = models.DateTimeField("creado", auto_now_add=True)
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    objects = ProductQuerySet.as_manager()

    class Meta:
        verbose_name = "producto"
        verbose_name_plural = "productos"
        ordering = ["brand", "name"]
        indexes = [models.Index(fields=["brand", "name"], name="product_brand_name_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(base_price__gt=0), name="product_base_price_positive"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.brand})"

    def delete(self, *args, **kwargs):
        raise ProductDeletionError(PRODUCT_DELETION_MESSAGE)

    @property
    def is_available(self) -> bool:
        return self.status == self.Status.ACTIVE

    @classmethod
    def can_transition(cls, current: str, new: str) -> bool:
        return current == new or new in cls.TRANSITIONS.get(current, set())

    @property
    def cover(self) -> ProductImage | None:
        """First image by position (uses prefetched images when available)."""
        images = list(self.images.all())
        return images[0] if images else None


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    original = models.ImageField(
        "imagen",
        upload_to="originals/",
        validators=[validate_image],
        help_text="JPEG, PNG, WebP o HEIC, hasta 5 MB.",
    )
    rendition_480 = models.CharField(max_length=255, blank=True, editable=False)
    rendition_1200 = models.CharField(max_length=255, blank=True, editable=False)
    position = models.PositiveSmallIntegerField("orden", default=0)
    created_at = models.DateTimeField("subida", auto_now_add=True)

    class Meta:
        verbose_name = "imagen"
        verbose_name_plural = "imágenes"
        ordering = ["position", "id"]

    def __str__(self) -> str:
        return f"Imagen {self.position} de {self.product_id}"

    @property
    def rendition_480_filename(self) -> str:
        return rendition_filename(self.rendition_480)

    @property
    def rendition_1200_filename(self) -> str:
        return rendition_filename(self.rendition_1200)

    def save(self, *args, **kwargs) -> None:  # noqa: DJ012 - kept by the filename properties; order is style only
        # A new upload is an uncommitted file: generate renditions for it after it's stored.
        new_upload = bool(self.original) and not getattr(self.original, "_committed", True)
        previous = None
        if new_upload and self.pk:
            previous = (
                ProductImage.objects.filter(pk=self.pk)
                .values_list("original", "rendition_480", "rendition_1200")
                .first()
            )
        super().save(*args, **kwargs)
        if new_upload or (self.original and not self.rendition_480):
            paths = generate_renditions(self.original)
            self.rendition_480, self.rendition_1200 = paths[480], paths[1200]
            super().save(update_fields=["rendition_480", "rendition_1200"])
        if previous:
            old_original, *old_renditions = previous
            delete_files(old_original, old_renditions, still_used=_renditions_in_use())

    def clean(self) -> None:
        super().clean()
        if self.product_id is None:
            return
        others = ProductImage.objects.filter(product_id=self.product_id).exclude(pk=self.pk)
        if others.count() >= MAX_IMAGES_PER_PRODUCT:
            raise ValidationError(f"Un producto puede tener como máximo {MAX_IMAGES_PER_PRODUCT} imágenes.")


def _renditions_in_use() -> set[str]:
    used = set()
    for small, large in ProductImage.objects.values_list("rendition_480", "rendition_1200"):
        used.update({small, large})
    return used


@receiver(pre_delete, sender=Product)
def _forbid_product_deletion(sender, **kwargs) -> None:
    """Backstop for paths that skip the overrides above (e.g. `Product._base_manager`)."""
    raise ProductDeletionError(PRODUCT_DELETION_MESSAGE)


@receiver(post_delete, sender=ProductImage)
def _delete_image_files(sender, instance: ProductImage, **kwargs) -> None:
    delete_files(
        instance.original.name if instance.original else "",
        [instance.rendition_480, instance.rendition_1200],
        still_used=_renditions_in_use(),
    )
