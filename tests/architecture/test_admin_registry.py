"""
Accounts exist only via management commands (constitution IV): no User/Group admin screens.
"""

import pytest
from django.contrib import admin
from django.contrib.auth.models import Group, User


@pytest.mark.parametrize("model", [User, Group])
def test_account_models_are_not_registered_in_admin(model):
    assert model not in admin.site._registry, (
        f"{model.__name__} is registered in the admin. Remove the registration (keep "
        "admin.site.unregister in catalog/admin.py) and manage accounts with "
        "`manage.py createsuperuser` / `changepassword`."
    )
