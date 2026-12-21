from django.conf import settings
from django.core.management import call_command


def test_settings_load():
    assert settings.TIME_ZONE == "America/Argentina/Buenos_Aires"
    assert settings.LANGUAGE_CODE == "es-ar"
    assert settings.DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3"


def test_system_check_passes():
    # Raises SystemCheckError on any error-level issue.
    call_command("check")
