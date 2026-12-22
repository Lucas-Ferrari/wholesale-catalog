# Hand-written (tasks.md T005): schema step 1 of 3 for brand text → factories (research.md §5).

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Factory",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("name", models.CharField(max_length=120, verbose_name="nombre")),
                ("name_key", models.TextField(editable=False, unique=True)),
                (
                    "contact",
                    models.CharField(blank=True, max_length=200, verbose_name="contacto / teléfono"),
                ),
                ("notes", models.TextField(blank=True, verbose_name="notas")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="creada")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="actualizada")),
            ],
            options={
                "verbose_name": "fábrica",
                "verbose_name_plural": "fábricas",
                "ordering": ["name_key"],
            },
        ),
        migrations.AddField(
            model_name="product",
            name="factory",
            field=models.ForeignKey(
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="products",
                to="catalog.factory",
                verbose_name="fábrica",
            ),
        ),
    ]
