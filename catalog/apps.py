from django.apps import AppConfig


class CatalogConfig(AppConfig):
    name = "catalog"
    verbose_name = "Catálogo"

    def ready(self) -> None:
        # Let Pillow (and Django's ImageField validation) open HEIC photos from iPhones.
        from pillow_heif import register_heif_opener

        register_heif_opener()
