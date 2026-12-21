"""
Client IP resolution (shared by django-axes and the public link view) and the failed-lookup
limiter (research.md §7, contracts/public-routes.md).

The limiter is only consulted for *unknown* codes: existing links are never blocked, so clients
behind a shared IP (mobile carrier NAT, office Wi-Fi) can't be locked out by someone else.
"""

import time

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest

FAILURE_LIMIT = 20
WINDOW_SECONDS = 10 * 60


def client_ip(request: HttpRequest) -> str:
    """
    With N trusted proxies, each one appends the address it received the request from to
    X-Forwarded-For, so the real client is the N-th entry from the end. With 0 trusted
    proxies (local development) the header is ignored: anyone can forge it.
    """
    remote_addr = request.META.get("REMOTE_ADDR", "")
    hops = settings.TRUSTED_PROXY_HOPS
    if hops <= 0:
        return remote_addr
    forwarded = [part.strip() for part in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")]
    forwarded = [part for part in forwarded if part]
    if len(forwarded) >= hops:
        return forwarded[-hops]
    return remote_addr


def _key(ip: str) -> str:
    return f"link-lookup-failures:{ip}"


def _window(ip: str, now: float) -> dict | None:
    data = cache.get(_key(ip))
    if data and data["reset_at"] > now:
        return data
    return None


def is_blocked(ip: str) -> bool:
    data = _window(ip, time.time())
    return data is not None and data["count"] >= FAILURE_LIMIT


def retry_after(ip: str) -> int:
    now = time.time()
    data = _window(ip, now)
    return max(1, int(data["reset_at"] - now)) if data else 1


def record_failure(ip: str) -> None:
    """Fixed window: the first failure starts a 10-minute window; later ones add to it."""
    now = time.time()
    data = _window(ip, now) or {"count": 0, "reset_at": now + WINDOW_SECONDS}
    data["count"] += 1
    cache.set(_key(ip), data, timeout=max(1, int(data["reset_at"] - now)))
