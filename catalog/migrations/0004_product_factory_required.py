# Hand-written (tasks.md T007): schema step 3 of 3 for brand text → factories (research.md §5).
#
# `brand` first gets default="" so that reversing the RemoveField can re-add it to a non-empty
# table; 0003's reverse then fills it from the factory names.

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0003_backfill_factories"),
    ]

    operations = [
        migrations.RemoveIndex(
            model_name="product",
            name="product_brand_name_idx",
        ),
        migrations.AlterModelOptions(
            name="product",
            options={
                "ordering": ["name"],
                "verbose_name": "producto",
                "verbose_name_plural": "productos",
            },
        ),
        migrations.AlterField(
            model_name="product",
            name="brand",
            field=models.CharField(default="", max_length=120, verbose_name="marca / fábrica"),
        ),
        migrations.RemoveField(
            model_name="product",
            name="brand",
        ),
        migrations.AlterField(
            model_name="product",
            name="factory",
            field=models.ForeignKey(
                db_index=False,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="products",
                to="catalog.factory",
                verbose_name="fábrica",
            ),
        ),
        migrations.AddIndex(
            model_name="product",
            index=models.Index(fields=["factory", "name"], name="product_factory_name_idx"),
        ),
    ]
