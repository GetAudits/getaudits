"""Signed report links (006 T20; plan A17): HMAC over tenant, audit, version and expiry."""

from datetime import UTC, datetime, timedelta

import pytest
from getaudits_reports.links import LINK_DAYS, LinkError, sign, verify

KEY = b"link-test-key"
NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
TENANT, AUDIT = "a" * 32, "b" * 32


def test_a_link_round_trips_until_it_expires():
    token, expires = sign(KEY, TENANT, AUDIT, 2, NOW)
    assert expires == NOW + timedelta(days=LINK_DAYS)
    assert verify(KEY, token, NOW + timedelta(days=6)) == (TENANT, AUDIT, 2)
    with pytest.raises(LinkError) as err:
        verify(KEY, token, NOW + timedelta(days=7, seconds=1))
    assert err.value.code == "link_expired"


@pytest.mark.parametrize(
    "bad",
    ["", "x", "abc.def", "a.b.c"],
)
def test_malformed_tokens_are_refused(bad):
    with pytest.raises(LinkError) as err:
        verify(KEY, bad, NOW)
    assert err.value.code == "link_invalid"


def test_another_key_or_a_changed_token_is_refused():
    token, _ = sign(KEY, TENANT, AUDIT, 1, NOW)
    with pytest.raises(LinkError):
        verify(b"other-key", token, NOW)
    body, mac = token.split(".")
    other, _ = sign(KEY, TENANT, "c" * 32, 1, NOW)
    with pytest.raises(LinkError):
        verify(KEY, f"{other.split('.')[0]}.{mac}", NOW)
    assert body != other.split(".")[0]


def test_tokens_are_url_safe():
    token, _ = sign(KEY, TENANT, AUDIT, 12, NOW)
    assert all(c.isalnum() or c in "-_." for c in token)
