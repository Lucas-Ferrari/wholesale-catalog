from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("importer", "0002_importbatch_assignments"),
    ]

    operations = [
        migrations.RenameField(model_name="importbatch", old_name="brand", new_name="factory_name"),
        migrations.AlterField(
            model_name="importbatch",
            name="factory_name",
            field=models.CharField(max_length=120, verbose_name="fábrica"),
        ),
    ]
