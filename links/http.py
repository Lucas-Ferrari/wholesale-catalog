"""
HTTP policy for everything an unauthenticated visitor can reach (constitution IV).

Every public view is decorated with `@public_response`; tests/architecture/test_public_routes.py
fails for any public URL that isn't.
"""

from collections.abc import Callable
from functools import wraps

from django.http import HttpRequest, HttpResponse
from django.views.decorators.http import require_safe

NO_STORE = "no-store"
ROBOTS = "noindex, nofollow"
REFERRER = "no-referrer"


def apply_public_headers(response: HttpResponse, cache_control: str = NO_STORE) -> HttpResponse:
    response["Cache-Control"] = cache_control
    response["X-Robots-Tag"] = ROBOTS
    response["Referrer-Policy"] = REFERRER
    return response


def public_response(view: Callable | None = None, *, cache_control: str = NO_STORE):
    """
    Make a view public: GET/HEAD only (else 405), never indexed, no referrer, not cached.

    `cache_control` applies to 200 responses only; every other status stays `no-store`. Passing it
    is an exception that test_public_routes.py must allowlist (only hashed image renditions).
    """

    def decorate(func: Callable) -> Callable:
        safe_view = require_safe(func)

        @wraps(func)
        def wrapper(request: HttpRequest, *args, **kwargs) -> HttpResponse:
            response = safe_view(request, *args, **kwargs)
            return apply_public_headers(response, cache_control if response.status_code == 200 else NO_STORE)

        wrapper.public_cache_control = cache_control  # marker read by the route test
        return wrapper

    return decorate if view is None else decorate(view)
