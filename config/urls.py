from django.contrib import admin
from django.urls import path, re_path

from links import views
from links.codes import CODE_REGEX

urlpatterns = [
    path("admin/", admin.site.urls),
    # /c/<client-name>-<code>/ or /c/<code>/ (FR-005, research.md §8). Lookup is by code only.
    re_path(
        rf"^c/(?:(?P<name>[a-z0-9-]+)-)?(?P<code>{CODE_REGEX})/$",
        views.link_detail,
        name="link_detail",
    ),
    path("media/r/<str:filename>", views.rendition, name="rendition"),
    path("healthz", views.healthz, name="healthz"),
]

handler404 = "links.views.not_found"
