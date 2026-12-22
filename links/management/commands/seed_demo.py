"""
Demo data: made-up shoes with drawn images and two client links.

"Cliente Demo" shows several brands (factories) and lines, so line cards come first. It includes one
unavailable product and one with a photo per color. "Cliente Demo Una Línea" shows a single group, so
its products appear directly.

    python manage.py seed_demo           # create (does nothing if demo data already exists)
    python manage.py seed_demo --reset   # soft-delete old demo products and links, then create

Demo products use SKUs starting with "DEMO-" and the links are labeled "Cliente Demo...", so they
are easy to find and remove from the admin.
"""

import io
from decimal import Decimal

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand
from django.db import transaction
from PIL import Image, ImageDraw

from catalog.models import Factory, Product, ProductImage, factory_key
from links.models import ClientLink, LinkItem

DEMO_SKU_PREFIX = "DEMO-"
DEMO_CLIENT = "Cliente Demo"
DEMO_SINGLE_CLIENT = "Cliente Demo Una Línea"
DEMO_SINGLE_GROUP = ("Andes Calzados", "Zapatillas")
DEMO_PAUSED = "Urban Slip-On"  # shows "No disponible" with no price
DEMO_COLOR_PHOTOS = "Runner Pro"  # one photo per color, chosen from the product detail
DEMO_COLORS = {"Negro": (32, 32, 36), "Blanco": (225, 225, 225)}
DEMO_FACTORY_CONTACT = "Demo · 11 5555-0000"
DEMO_FACTORY_NOTES = "Fábrica de demostración"

# name, factory, base price, discount %, category, colors, upper RGB, sole RGB
SHOES = [
    ("Runner Pro", "Andes Calzados", "48237.50", "15", "Zapatillas", "Negro, Blanco", (32, 32, 36), (240, 240, 240)),
    ("Urban Classic", "Andes Calzados", "39900.00", "10", "Urbanas", "Blanco", (235, 235, 230), (60, 60, 60)),
    ("Trail Explorer", "Patagonia Steps", "61500.00", "12.5", "Outdoor", "Verde, Marrón", (70, 96, 60), (90, 60, 40)),
    ("Mocasín Recoleta", "Cuero Fino", "55800.00", "0", "Vestir", "Marrón", (120, 72, 40), (50, 35, 25)),
    ("Bota Bariloche", "Patagonia Steps", "89990.00", "20", "Botas", "Marrón oscuro", (80, 50, 30), (30, 30, 30)),
    (
        "Sandalia Mar del Plata",
        "Costa Azul",
        "24500.00",
        "5",
        "Sandalias",
        "Azul, Arena",
        (40, 90, 160),
        (220, 200, 160),
    ),
    ("Oxford Palermo", "Cuero Fino", "72300.00", "8", "Vestir", "Negro", (25, 25, 28), (15, 15, 15)),
    ("Skate Street", "Ruta 40", "35750.00", "0", "Zapatillas", "Rojo, Negro", (190, 40, 45), (245, 245, 245)),
    ("Running Kids", "Ruta 40", "28990.00", "18", "Infantil", "Celeste, Rosa", (110, 180, 230), (250, 250, 250)),
    ("Alpargata Clásica", "Costa Azul", "15200.00", "25", "Alpargatas", "Beige", (215, 195, 160), (160, 120, 70)),
    ("Runner Light", "Andes Calzados", "42800.00", "12", "Zapatillas", "Azul", (50, 80, 150), (235, 235, 235)),
    ("Urban Slip-On", "Andes Calzados", "34500.00", "0", "Urbanas", "Gris", (130, 132, 136), (245, 245, 245)),
    ("Bota Andina", "Andes Calzados", "78400.00", "10", "Botas", "Negro", (40, 38, 36), (90, 70, 50)),
    # No line: the group is titled with the brand alone.
    ("Pantufla Abrigo", "Andes Calzados", "12900.00", "0", "", "Bordó", (120, 36, 52), (200, 180, 160)),
]

SIZE_CURVES = ["35-40", "38-44", "39-45", "36-41", "27-34"]


def shoe_image(upper: tuple, sole: tuple, size: int = 1200) -> SimpleUploadedFile:
    """A simple side-view shoe drawing on a light background, as a PNG upload."""
    img = Image.new("RGB", (size, size), (246, 245, 242))
    d = ImageDraw.Draw(img)
    s = size / 100  # draw on a 100x100 grid

    def p(*pts):
        return [(x * s, y * s) for x, y in pts]

    # shadow, sole, upper, collar, laces
    d.ellipse(p((10, 74), (92, 82)), fill=(225, 223, 218))
    d.rounded_rectangle(p((8, 64), (93, 74)), radius=4 * s, fill=sole)
    d.polygon(
        p((10, 66), (12, 44), (22, 34), (36, 34), (46, 46), (70, 50), (86, 54), (93, 60), (93, 66)),
        fill=upper,
    )
    d.line(p((22, 34), (36, 34)), fill=tuple(max(0, c - 40) for c in upper), width=int(3 * s))
    lace = tuple(255 - c for c in upper) if sum(upper) < 300 else (60, 60, 60)
    for i in range(4):
        x = 40 + i * 6
        d.line(p((x, 44 + i * 1.5), (x + 4, 49 + i * 1.5)), fill=lace, width=int(1.2 * s))

    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return SimpleUploadedFile("demo-shoe.png", buf.getvalue(), content_type="image/png")


def demo_factory(name: str) -> Factory:
    factory, _ = Factory.objects.get_or_create(
        name_key=factory_key(name),
        defaults={"name": name, "contact": DEMO_FACTORY_CONTACT, "notes": DEMO_FACTORY_NOTES},
    )
    return factory


class Command(BaseCommand):
    help = "Create demo shoes and the client links that show them."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Soft-delete existing demo data first.")

    @transaction.atomic
    def handle(self, *args, reset: bool, **options):
        demo_products = Product.objects.filter(sku__startswith=DEMO_SKU_PREFIX).not_deleted()
        demo_links = ClientLink.objects.filter(client_label__in=[DEMO_CLIENT, DEMO_SINGLE_CLIENT])
        if reset:
            demo_products.update(status=Product.Status.DELETED)
            demo_links.update(is_active=False)
        elif demo_products.exists():
            self.stdout.write("Demo data already exists.")
            for link in demo_links.filter(is_active=True).order_by("client_label"):
                self._write_link(link)
            return

        # Demo factories are kept on --reset (PROTECT) and reused on the next run.
        factories = {name: demo_factory(name) for name in dict.fromkeys(shoe[1] for shoe in SHOES)}

        link = ClientLink.objects.create(client_label=DEMO_CLIENT)
        single = ClientLink.objects.create(client_label=DEMO_SINGLE_CLIENT)
        for index, (name, brand, price, discount, category, colors, upper, sole) in enumerate(SHOES):
            product = Product.objects.create(
                name=name,
                factory=factories[brand],
                base_price=Decimal(price),
                sku=f"{DEMO_SKU_PREFIX}{index + 1:03d}",
                size_curve=SIZE_CURVES[index % len(SIZE_CURVES)],
                min_bundle_qty=6 if index % 3 else 12,
                colors=colors,
                category=category,
                description="Producto de demostración.",
                status=Product.Status.PAUSED if name == DEMO_PAUSED else Product.Status.ACTIVE,
            )
            if name == DEMO_COLOR_PHOTOS:
                for position, (color, rgb) in enumerate(DEMO_COLORS.items()):
                    image = shoe_image(rgb, sole)
                    ProductImage.objects.create(product=product, original=image, position=position, color=color)
            else:
                ProductImage.objects.create(product=product, original=shoe_image(upper, sole), position=0)
            LinkItem.objects.create(link=link, product=product, discount_pct=Decimal(discount), position=index)
            if (brand, category) == DEMO_SINGLE_GROUP:
                LinkItem.objects.create(link=single, product=product, discount_pct=Decimal(discount), position=index)

        self.stdout.write(self.style.SUCCESS(f"Created {len(SHOES)} demo products and 2 links."))
        self._write_link(link)
        self._write_link(single)

    def _write_link(self, link: ClientLink) -> None:
        self.stdout.write(f"{link.client_label}: {settings.SITE_URL}{link.public_path}")
