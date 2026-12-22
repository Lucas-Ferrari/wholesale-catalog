"""
HTTP policy for everything an unauthenticated visitor can reach (constitution IV).

Every public view is decorated with `@public_response`; tests/architecture/test_public_routes.py
fails for any public URL that isn't.
"""

from collections.abc import Callable
from functools import wraps

from django.http import HttpRequest
from django.http.response import HttpResponseBase
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_safe

NO_STORE = "no-store"
ROBOTS = "noindex, nofollow"
REFERRER = "no-referrer"


def apply_public_headers[R: HttpResponseBase](response: R, cache_control: str = NO_STORE) -> R:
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

    # csrf_exempt: public views never change state, and without it CsrfViewMiddleware answers a real
    # browser's POST with 403 before require_safe can give the contract's 405. The admin keeps CSRF.
    def decorate(func: Callable) -> Callable:
        safe_view = require_safe(func)

        @wraps(func)
        def wrapper(request: HttpRequest, *args, **kwargs) -> HttpResponseBase:
            response = safe_view(request, *args, **kwargs)
            return apply_public_headers(response, cache_control if response.status_code == 200 else NO_STORE)

        wrapper.public_cache_control = cache_control  # type: ignore[attr-defined]  # marker read by the route test
        return csrf_exempt(wrapper)

    return decorate if view is None else decorate(view)
