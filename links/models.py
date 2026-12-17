"""
Client links: data-model.md § ClientLink and § LinkItem.
"""

from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from catalog.models import Product

from .codes import client_name_slug, generate_code

# Django %-formats validator and constraint messages with their params, so "%" is escaped.
DISCOUNT_RANGE_MESSAGE = "El descuento debe estar entre 0%% y 60%%."


class ClientLink(models.Model):
    class State(models.TextChoices):
        ACTIVE = "active", "Activo"
        EXPIRED = "expired", "Vencido"
        DEACTIVATED = "deactivated", "Desactivado"

    client_label = models.CharField("cliente", max_length=120)
    code = models.CharField("código", max_length=8, unique=True, default=generate_code, editable=False)
    is_active = models.BooleanField("activo", default=True)
    expires_on = models.DateField(
        "vence el",
        null=True,
        blank=True,
        help_text="El link funciona hasta las 23:59 de ese día (hora de Argentina). Vacío: no vence.",
    )
    created_at = models.DateTimeField("creado", auto_now_add=True)
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    class Meta:
        verbose_name = "link de cliente"
        verbose_name_plural = "links de clientes"
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return self.client_label

    def save(self, *args, **kwargs) -> None:
        # Codes are immutable; only regenerate on the (astronomically rare) collision at creation.
        if self._state.adding:
            while ClientLink.objects.filter(code=self.code).exists():
                self.code = generate_code()
        super().save(*args, **kwargs)

    @property
    def name_slug(self) -> str:
        return client_name_slug(self.client_label)

    @property
    def public_path(self) -> str:
        slug = self.name_slug
        return f"/c/{slug}-{self.code}/" if slug else f"/c/{self.code}/"

    @property
    def state(self) -> str:
        """Precedence: deactivated > expired > active (data-model.md § ClientLink state)."""
        if not self.is_active:
            return self.State.DEACTIVATED
        if self.expires_on is not None and timezone.localdate() > self.expires_on:
            return self.State.EXPIRED
        return self.State.ACTIVE


class LinkItem(models.Model):
    link = models.ForeignKey(ClientLink, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="link_items", verbose_name="producto"
    )
    discount_pct = models.DecimalField(
        "descuento %",
        max_digits=5,
        decimal_places=2,
        default=Decimal("0"),
        validators=[
            MinValueValidator(Decimal("0"), DISCOUNT_RANGE_MESSAGE),
            MaxValueValidator(Decimal("60"), DISCOUNT_RANGE_MESSAGE),
        ],
    )
    position = models.PositiveSmallIntegerField("orden", default=0)

    class Meta:
        verbose_name = "producto del link"
        verbose_name_plural = "productos del link"
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["link", "product"],
                name="linkitem_unique_product_per_link",
                violation_error_message="Este producto ya está en el link.",
            ),
            models.CheckConstraint(
                condition=Q(discount_pct__gte=0) & Q(discount_pct__lte=60),
                name="linkitem_discount_pct_0_60",
                violation_error_message=DISCOUNT_RANGE_MESSAGE,
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product} en {self.link}"
