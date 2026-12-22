from django.contrib import admin


def test_axes_models_are_not_registered_in_admin():
    labels = {model._meta.app_label for model in admin.site._registry}
    assert "axes" not in labels
