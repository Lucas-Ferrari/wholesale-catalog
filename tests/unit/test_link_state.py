"""FR-004 / FR-013: link state and the Argentina-time expiry boundary."""

from datetime import date, datetime

import pytest

from links.models import ClientLink

pytestmark = pytest.mark.django_db


def _link(**fields) -> ClientLink:
    return ClientLink.objects.create(client_label="Cliente", **fields)


def test_expiring_today_is_active_until_the_last_second(frozen_localdate):
    frozen_localdate(datetime(2026, 12, 20, 23, 59, 59))
    assert _link(expires_on=date(2026, 12, 20)).state == ClientLink.State.ACTIVE


def test_expired_from_midnight_of_the_next_day(frozen_localdate):
    frozen_localdate(datetime(2026, 12, 21, 0, 0, 0))
    assert _link(expires_on=date(2026, 12, 20)).state == ClientLink.State.EXPIRED


def test_expiry_yesterday_is_expired(frozen_localdate):
    frozen_localdate(datetime(2026, 12, 21, 12, 0, 0))
    assert _link(expires_on=date(2026, 12, 20)).state == ClientLink.State.EXPIRED


def test_no_expiry_is_active(frozen_localdate):
    frozen_localdate(datetime(2030, 1, 1, 12, 0, 0))
    assert _link(expires_on=None).state == ClientLink.State.ACTIVE


def test_deactivated_takes_precedence_over_expired(frozen_localdate):
    frozen_localdate(datetime(2026, 12, 21, 12, 0, 0))
    link = _link(expires_on=date(2026, 12, 20), is_active=False)
    assert link.state == ClientLink.State.DEACTIVATED


def test_utc_late_evening_still_counts_as_the_argentine_day(monkeypatch):
    # 2026-12-21 02:30 UTC is still 2026-12-20 23:30 in Buenos Aires (UTC−3).
    from datetime import UTC

    from django.utils import timezone

    monkeypatch.setattr(timezone, "now", lambda: datetime(2026, 12, 21, 2, 30, tzinfo=UTC))
    assert _link(expires_on=date(2026, 12, 20)).state == ClientLink.State.ACTIVE
