import pytest
import requests

from backend.core.url_validation import (
    _validate_url_cached,
    validate_url,
    validate_urls,
)


class FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code


class FakeSession:
    def __init__(self, status_code=200, head_blocked=False):
        self.status_code = status_code
        self.head_blocked = head_blocked
        self.calls = []

    def request(self, method, url, timeout=None, allow_redirects=True):
        self.calls.append((method, url))
        if method == "HEAD" and self.head_blocked:
            return FakeResponse(405)
        return FakeResponse(self.status_code)

    def close(self):
        pass


def test_validate_url_success(monkeypatch):
    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session",
        lambda: FakeSession(status_code=200),
    )
    result = validate_url("https://example.com/page")
    assert result["valid"] is True
    assert result["dead"] is False
    assert result["status_code"] == 200


def test_validate_url_dead_404(monkeypatch):
    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session",
        lambda: FakeSession(status_code=404),
    )
    result = validate_url("https://example.com/missing")
    assert result["valid"] is False
    assert result["dead"] is True
    assert result["status_code"] == 404


def test_validate_url_head_blocked_falls_back_to_get(monkeypatch):
    _validate_url_cached.cache_clear()
    session = FakeSession(status_code=200, head_blocked=True)
    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session", lambda: session
    )
    result = validate_url("https://example.com/page")
    assert result["valid"] is True
    # HEAD attempted first, then GET fallback.
    methods = [c[0] for c in session.calls]
    assert "HEAD" in methods and "GET" in methods


def test_validate_url_malformed(monkeypatch):
    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session",
        lambda: FakeSession(status_code=200),
    )
    assert validate_url("not-a-url")["dead"] is True
    assert validate_url("ftp://example.com/x")["dead"] is True


def test_validate_url_network_error_indeterminate(monkeypatch):
    _validate_url_cached.cache_clear()
    class BoomSession:
        def request(self, *args, **kwargs):
            raise requests.exceptions.ConnectionError("connection refused")

        def close(self):
            pass

    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session", lambda: BoomSession()
    )
    result = validate_url("https://example.com/page")
    assert result["valid"] is None
    assert result["dead"] is False


def test_validate_urls_deduplicates_and_returns_map(monkeypatch):
    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session",
        lambda: FakeSession(status_code=200),
    )
    results = validate_urls(
        ["https://example.com/a", "https://example.com/a", "https://example.com/b"]
    )
    assert set(results) == {"https://example.com/a", "https://example.com/b"}
    assert results["https://example.com/a"]["valid"] is True


def test_validate_url_blocks_loopback_and_private_hosts(monkeypatch):
    # No network call should be made for loopback/private hosts.
    calls = []

    class NoSession:
        def request(self, *args, **kwargs):
            calls.append(("request", args, kwargs))
            raise AssertionError("network request attempted for unsafe host")

        def close(self):
            pass

    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session", lambda: NoSession()
    )

    for unsafe in [
        "http://localhost/x",
        "http://127.0.0.1/x",
        "http://0.0.0.0/x",
        "http://10.0.0.5/x",
        "http://192.168.1.1/x",
        "http://169.254.169.254/x",
        "http://[::1]/x",
        "http://[fc00::1]/x",
    ]:
        result = validate_url(unsafe)
        assert result["dead"] is True, f"{unsafe} should be dead"
        assert result["reason"] == "malformed_url", f"{unsafe}: {result}"

    assert calls == []


def test_validate_url_blocks_non_http_schemes():
    assert validate_url("ftp://example.com/x")["dead"] is True
    assert validate_url("file:///etc/passwd")["dead"] is True


def test_validate_urls_concurrent_all_succeed(monkeypatch):
    call_order = []

    class TrackingSession:
        def request(self, method, url, timeout=None, allow_redirects=True):
            call_order.append(url)
            return FakeResponse(200)

        def close(self):
            pass

    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session", lambda: TrackingSession()
    )
    # Clear the per-process cache so each URL is probed fresh.
    _validate_url_cached.cache_clear()
    urls = [f"https://example.com/page{i}" for i in range(10)]
    results = validate_urls(urls)

    assert len(results) == 10
    assert all(r["valid"] is True for r in results.values())
    # All distinct URLs were probed.
    assert set(call_order) == set(urls)


def test_validate_urls_returns_unknown_for_network_errors(monkeypatch):
    class BoomSession:
        def request(self, *args, **kwargs):
            raise requests.exceptions.ConnectionError("refused")

        def close(self):
            pass

    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session", lambda: BoomSession()
    )
    _validate_url_cached.cache_clear()
    result = validate_url("https://example.com/page")
    assert result["valid"] is None
    assert result["dead"] is False


def test_validate_url_403_is_not_dead(monkeypatch):
    """HTTP 403 (forbidden) must be treated as inaccessible, not dead."""
    _validate_url_cached.cache_clear()
    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session",
        lambda: FakeSession(status_code=403),
    )
    result = validate_url("https://sec.gov/filing")
    assert result["valid"] is None
    assert result["dead"] is False
    assert result["status_code"] == 403
    assert result["reason"] == "http_403"


def test_validate_url_401_is_not_dead(monkeypatch):
    """HTTP 401 (unauthorized) must be treated as inaccessible, not dead."""
    _validate_url_cached.cache_clear()
    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session",
        lambda: FakeSession(status_code=401),
    )
    result = validate_url("https://example.com/private")
    assert result["valid"] is None
    assert result["dead"] is False
    assert result["status_code"] == 401


def test_validate_url_405_is_not_dead(monkeypatch):
    """HTTP 405 (method not allowed) must be treated as inaccessible, not dead."""
    _validate_url_cached.cache_clear()
    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session",
        lambda: FakeSession(status_code=405),
    )
    result = validate_url("https://example.com/page")
    assert result["valid"] is None
    assert result["dead"] is False
    assert result["status_code"] == 405


def test_validate_url_406_is_not_dead(monkeypatch):
    """HTTP 406 (not acceptable) must be treated as inaccessible, not dead."""
    _validate_url_cached.cache_clear()
    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session",
        lambda: FakeSession(status_code=406),
    )
    result = validate_url("https://example.com/page")
    assert result["valid"] is None
    assert result["dead"] is False
    assert result["status_code"] == 406


def test_validate_url_429_is_not_dead(monkeypatch):
    """HTTP 429 (rate limited) must be treated as inaccessible, not dead."""
    _validate_url_cached.cache_clear()
    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session",
        lambda: FakeSession(status_code=429),
    )
    result = validate_url("https://example.com/page")
    assert result["valid"] is None
    assert result["dead"] is False
    assert result["status_code"] == 429


def test_validate_url_410_is_dead(monkeypatch):
    """HTTP 410 (gone) must be classified as dead."""
    _validate_url_cached.cache_clear()
    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session",
        lambda: FakeSession(status_code=410),
    )
    result = validate_url("https://example.com/removed")
    assert result["valid"] is False
    assert result["dead"] is True
    assert result["status_code"] == 410


def test_validate_url_500_is_not_dead(monkeypatch):
    """HTTP 5xx (server error) must be treated as unknown, not dead."""
    _validate_url_cached.cache_clear()
    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session",
        lambda: FakeSession(status_code=500),
    )
    result = validate_url("https://example.com/page")
    assert result["valid"] is None
    assert result["dead"] is False
    assert result["status_code"] == 500


def test_validate_url_503_is_not_dead(monkeypatch):
    """HTTP 503 (service unavailable) must be treated as unknown, not dead."""
    _validate_url_cached.cache_clear()
    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session",
        lambda: FakeSession(status_code=503),
    )
    result = validate_url("https://example.com/page")
    assert result["valid"] is None
    assert result["dead"] is False
    assert result["status_code"] == 503


def test_validate_url_timeout_is_not_dead(monkeypatch):
    """Timeout must be treated as unknown, not dead."""
    _validate_url_cached.cache_clear()

    class TimeoutSession:
        def request(self, *args, **kwargs):
            raise requests.exceptions.Timeout("read timed out")

        def close(self):
            pass

    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session", lambda: TimeoutSession()
    )
    result = validate_url("https://example.com/page")
    assert result["valid"] is None
    assert result["dead"] is False


def test_validate_url_403_get_fallback_is_not_dead(monkeypatch):
    """HEAD 403 followed by GET 403 must be inaccessible, not dead."""
    _validate_url_cached.cache_clear()
    session = FakeSession(status_code=403, head_blocked=False)
    monkeypatch.setattr(
        "backend.core.url_validation.requests.Session", lambda: session
    )
    result = validate_url("https://example.com/page")
    assert result["valid"] is None
    assert result["dead"] is False
    assert result["status_code"] == 403
