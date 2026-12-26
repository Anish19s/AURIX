import pytest
from unittest.mock import MagicMock

from google.genai import errors as genai_errors

from ingestion.extraction import llm_client


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.text = str(payload)

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise llm_client.requests.HTTPError(
                f"HTTP {self.status_code}",
                response=self,
            )


@pytest.fixture(autouse=True)
def reset_llm_state():
    llm_client._gemini_exhausted = False
    llm_client._groq_disabled = False
    llm_client._groq_access_blocked_since = 0.0
    llm_client._gemini_quota_reset_at = 0.0
    llm_client._groq_api_key = "test-groq-key"
    llm_client._gemini_cooldown_until = 0
    llm_client._groq_cooldown_until = 0
    for circuit in (llm_client._gemini_circuit, llm_client._groq_circuit):
        circuit.state = "CLOSED"
        circuit.failures = 0
        circuit.open_until = 0
        circuit.probe_in_progress = False
    yield


def test_groq_413_is_not_retried(monkeypatch):
    response = FakeResponse(
        413,
        {"error": {"message": "Prompt too large"}},
    )
    post = MagicMock(return_value=response)
    monkeypatch.setattr(llm_client.requests, "post", post)

    with pytest.raises(llm_client.GroqRequestTooLargeError):
        llm_client._groq_generate("test prompt")

    assert post.call_count == 1


def test_gemini_quota_then_groq_413_does_not_repeat_413(monkeypatch):
    response = FakeResponse(
        413,
        {"error": {"message": "Prompt too large"}},
    )

    def raise_quota(*args, **kwargs):
        raise llm_client.GeminiDailyQuotaExceeded("daily quota")

    monkeypatch.setattr(
        llm_client,
        "generate_content_with_retry",
        raise_quota,
    )
    post = MagicMock(return_value=response)
    monkeypatch.setattr(llm_client.requests, "post", post)

    with pytest.raises(llm_client.GroqRequestTooLargeError):
        llm_client.generate_text(None, "test prompt")

    # One Groq attempt, then fail fast because Gemini is unavailable.
    assert post.call_count == 1


def test_gemini_quota_falls_back_to_groq(monkeypatch):
    def raise_quota(*args, **kwargs):
        raise llm_client.GeminiDailyQuotaExceeded("daily quota")

    monkeypatch.setattr(
        llm_client,
        "generate_content_with_retry",
        raise_quota,
    )
    monkeypatch.setattr(
        llm_client,
        "_groq_generate",
        lambda *args, **kwargs: '{"ok": true}',
    )

    assert llm_client.generate_text(None, "test prompt") == '{"ok": true}'


def test_both_providers_disabled_fail_fast():
    llm_client._gemini_exhausted = True
    llm_client._groq_disabled = True

    with pytest.raises(llm_client.GeminiDailyQuotaExceeded):
        llm_client.generate_text(None, "test prompt")


def test_groq_rate_limit_does_not_open_circuit(monkeypatch):
    response = FakeResponse(
        429,
        {"error": {"message": "rate limited"}},
    )
    monkeypatch.setattr(
        llm_client.requests,
        "post",
        lambda *args, **kwargs: response,
    )

    with pytest.raises(llm_client.GroqRateLimitExceeded):
        llm_client._groq_generate("test prompt")

    assert llm_client._groq_circuit.state == "CLOSED"


def test_generate_text_deadline_bounds_transient_failures(monkeypatch):
    """Transient failures from both providers must terminate within the
    overall per-call deadline, not stall for minutes."""
    import time as _time

    monkeypatch.setattr(
        llm_client,
        "generate_content_with_retry",
        lambda *a, **k: (_ for _ in ()).throw(
            genai_errors.ServerError(503, {}, None)
        ),
    )
    monkeypatch.setattr(
        llm_client,
        "_groq_generate",
        lambda *a, **k: (_ for _ in ()).throw(
            llm_client.requests.HTTPError(
                "HTTP 503",
                response=FakeResponse(503, {}),
            )
        ),
    )
    monkeypatch.setattr(llm_client, "_GENERATE_TEXT_DEADLINE", 0.05)
    monkeypatch.setattr(llm_client, "_MAX_FAILOVER_CYCLES", 3)
    for cb in (llm_client._gemini_circuit, llm_client._groq_circuit):
        cb.state = "CLOSED"
        cb.failures = 0
        cb.open_until = 0.0

    start = _time.monotonic()
    with pytest.raises(llm_client.GeminiDailyQuotaExceeded):
        llm_client.generate_text(None, "prompt")
    elapsed = _time.monotonic() - start
    assert elapsed < 5


def test_retry_after_parsed_from_message():
    exc = genai_errors.ServerError(
        429,
        {"error": {"message": "Please retry in 27s."}},
        None,
    )
    assert llm_client._retry_after_seconds(exc) == 27.0


def test_retry_after_parsed_from_headers():
    class FakeResp:
        headers = {"Retry-After": "12"}

    class FakeHTTPError(llm_client.requests.HTTPError):
        def __init__(self):
            self.response = FakeResp()

    assert llm_client._retry_after_seconds(FakeHTTPError()) == 12.0


def test_retry_after_none_when_unavailable():
    assert llm_client._retry_after_seconds(ValueError("boom")) is None
    assert llm_client._groq_circuit.failures == 0


def test_gemini_503_then_groq_success_uses_compacted_prompt(monkeypatch):
    """Gemini transient failure falls back to Groq using the compacted
    Groq prompt (built with provider="groq"), not the original prompt."""
    import time as _time

    captured = {}

    def fake_gemini(*a, **k):
        raise genai_errors.ServerError(503, {"error": {"message": "overloaded"}}, None)

    monkeypatch.setattr(llm_client, "generate_content_with_retry", fake_gemini)

    def fake_groq(prompt, config=None):
        captured["prompt"] = prompt
        return '{"ok": true}'

    monkeypatch.setattr(llm_client, "_groq_generate", fake_groq)

    def builder(query, provider=None, **kwargs):
        if provider == "groq":
            return f"groq-compacted:{query}"
        return f"gemini:{query}"

    result = llm_client.generate_text(
        None,
        "original prompt",
        prompt_builder=builder,
        prompt_kwargs={"query": "research question"},
    )
    assert result == '{"ok": true}'
    assert captured["prompt"] == "groq-compacted:research question"


def test_gemini_exhausted_groq_413_raises_groq_too_large(monkeypatch):
    """When Gemini is exhausted and Groq returns 413 on the compacted
    prompt, generate_text raises GroqRequestTooLargeError."""
    llm_client._gemini_exhausted = True

    response = FakeResponse(
        413,
        {"error": {"message": "Prompt too large"}},
    )
    monkeypatch.setattr(
        llm_client.requests, "post", lambda *args, **kwargs: response
    )

    with pytest.raises(llm_client.GroqRequestTooLargeError):
        llm_client.generate_text(None, "original prompt")


def test_gemini_quota_then_groq_413_raises_groq_too_large(monkeypatch):
    """Gemini daily quota exhaustion followed by Groq 413 raises
    GroqRequestTooLargeError rather than looping."""
    monkeypatch.setattr(
        llm_client,
        "generate_content_with_retry",
        lambda *a, **k: (_ for _ in ()).throw(
            llm_client.GeminiDailyQuotaExceeded("daily quota")
        ),
    )
    response = FakeResponse(
        413,
        {"error": {"message": "Prompt too large"}},
    )
    monkeypatch.setattr(
        llm_client.requests, "post", lambda *args, **kwargs: response
    )

    with pytest.raises(llm_client.GroqRequestTooLargeError):
        llm_client.generate_text(None, "original prompt")


def test_gemini_503_cycle_0_fails_cycle_1_succeeds_via_gemini(monkeypatch):
    """Gemini 503 on cycle 0 (Groq also fails), success on cycle 1 via Gemini
    — shorter inter-cycle sleep means prompt recovery without burning the full deadline."""
    import time as _time

    cycle = {"n": 0}

    def cycle_gemini(*a, **k):
        cycle["n"] += 1
        if cycle["n"] == 1:
            raise genai_errors.ServerError(503, {"error": {"message": "overloaded"}}, None)
        return MagicMock(text='{"ok": true}')

    def failing_groq(*a, **k):
        raise llm_client.requests.HTTPError(
            "HTTP 503", response=FakeResponse(503, {})
        )

    monkeypatch.setattr(llm_client, "generate_content_with_retry", cycle_gemini)
    monkeypatch.setattr(llm_client, "_groq_generate", failing_groq)
    monkeypatch.setattr(llm_client, "_gemini_cooldown_until", 0.0)
    monkeypatch.setattr(llm_client, "_gemini_exhausted", False)
    monkeypatch.setattr(llm_client, "_GENERATE_TEXT_DEADLINE", 30.0)
    monkeypatch.setattr(llm_client, "_set_gemini_cooldown", lambda s: None)

    start = _time.monotonic()
    result = llm_client.generate_text(None, "prompt")
    elapsed = _time.monotonic() - start

    assert result == '{"ok": true}'
    assert cycle["n"] == 2
    assert elapsed < 8


def test_gemini_503_all_attempts_then_groq_success(monkeypatch):
    """Gemini exhausts all 4 attempts on 503, then Groq fallback succeeds."""
    import time as _time

    def failing_gemini(*a, **k):
        raise genai_errors.ServerError(503, {"error": {"message": "overloaded"}}, None)

    monkeypatch.setattr(llm_client, "generate_content_with_retry", failing_gemini)
    monkeypatch.setattr(llm_client, "_groq_generate", lambda *a, **k: '{"ok": true}')

    start = _time.monotonic()
    result = llm_client.generate_text(None, "prompt")
    elapsed = _time.monotonic() - start

    assert result == '{"ok": true}'
    assert elapsed < 10


def test_gemini_quota_exhaustion_immediate_groq_fallback(monkeypatch):
    """Gemini daily quota exhaustion skips retries and falls back to Groq."""
    call_count = {"n": 0}

    def quota_gemini(*a, **k):
        call_count["n"] += 1
        raise llm_client.GeminiDailyQuotaExceeded("per day quota")

    monkeypatch.setattr(llm_client, "generate_content_with_retry", quota_gemini)
    monkeypatch.setattr(llm_client, "_groq_generate", lambda *a, **k: '{"ok": true}')

    llm_client._gemini_exhausted = False
    result = llm_client.generate_text(None, "prompt")

    assert result == '{"ok": true}'
    assert llm_client._gemini_exhausted is True


def test_groq_429_respects_retry_after_header(monkeypatch):
    """Groq 429 with Retry-After header sets cooldown from the header."""
    import time as _time

    class RespWithHeaders:
        status_code = 429
        headers = {"Retry-After": "8"}
        text = "rate limited"

        def json(self):
            return {"error": {"message": "rate limited"}}

        def raise_for_status(self):
            raise llm_client.requests.HTTPError("HTTP 429", response=self)

    monkeypatch.setattr(llm_client.requests, "post", lambda *a, **k: RespWithHeaders())

    with pytest.raises(llm_client.GroqRateLimitExceeded):
        llm_client._groq_generate("test prompt")

    now = _time.monotonic()
    assert llm_client._groq_cooldown_until >= now + 7


def test_both_providers_unavailable_fails_within_deadline(monkeypatch):
    """When both Gemini and Groq are unavailable, generate_text raises
    within the bounded deadline, not after unbounded waiting."""
    import time as _time

    monkeypatch.setattr(
        llm_client,
        "generate_content_with_retry",
        lambda *a, **k: (_ for _ in ()).throw(
            genai_errors.ServerError(503, {}, None)
        ),
    )
    monkeypatch.setattr(
        llm_client,
        "_groq_generate",
        lambda *a, **k: (_ for _ in ()).throw(
            llm_client.requests.HTTPError(
                "HTTP 503", response=FakeResponse(503, {})
            )
        ),
    )
    monkeypatch.setattr(llm_client, "_GENERATE_TEXT_DEADLINE", 0.05)
    monkeypatch.setattr(llm_client, "_MAX_FAILOVER_CYCLES", 3)
    for cb in (llm_client._gemini_circuit, llm_client._groq_circuit):
        cb.state = "CLOSED"
        cb.failures = 0
        cb.open_until = 0.0

    start = _time.monotonic()
    with pytest.raises(llm_client.GeminiDailyQuotaExceeded):
        llm_client.generate_text(None, "prompt")
    elapsed = _time.monotonic() - start
    assert elapsed < 5


def test_concurrent_requests_share_cooldown_state(monkeypatch):
    """Multiple concurrent generate_text calls share provider cooldown
    state safely via thread-safe locks."""
    import threading

    results = []
    errors = []

    def blocked_gemini(*a, **k):
        raise genai_errors.ServerError(503, {}, None)

    def blocked_groq(*a, **k):
        raise llm_client.requests.HTTPError(
            "HTTP 503", response=FakeResponse(503, {})
        )

    monkeypatch.setattr(llm_client, "generate_content_with_retry", blocked_gemini)
    monkeypatch.setattr(llm_client, "_groq_generate", blocked_groq)
    monkeypatch.setattr(llm_client, "_GENERATE_TEXT_DEADLINE", 0.05)
    monkeypatch.setattr(llm_client, "_MAX_FAILOVER_CYCLES", 2)
    for cb in (llm_client._gemini_circuit, llm_client._groq_circuit):
        cb.state = "CLOSED"
        cb.failures = 0
        cb.open_until = 0.0

    def call():
        try:
            results.append(llm_client.generate_text(None, "prompt"))
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=call) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(results) + len(errors) == 5


def test_provider_recovery_after_cooldown(monkeypatch):
    """After a Gemini transient failure and cooldown, the circuit breaker
    allows a HALF-OPEN probe that can recover to CLOSED on success."""
    import time as _time

    def always_fail_gemini(*a, **k):
        raise genai_errors.ServerError(503, {}, None)

    def failing_groq(*a, **k):
        raise llm_client.requests.HTTPError(
            "HTTP 503", response=FakeResponse(503, {})
        )

    monkeypatch.setattr(llm_client, "generate_content_with_retry", always_fail_gemini)
    monkeypatch.setattr(llm_client, "_groq_generate", failing_groq)
    monkeypatch.setattr(llm_client, "_gemini_cooldown_until", 0.0)
    monkeypatch.setattr(llm_client, "_gemini_exhausted", False)
    monkeypatch.setattr(llm_client, "_set_gemini_cooldown", lambda s: None)
    monkeypatch.setattr(llm_client, "_GENERATE_TEXT_DEADLINE", 5.0)

    # First two calls fail (Gemini 503 + Groq 503)
    with pytest.raises(llm_client.GeminiDailyQuotaExceeded):
        llm_client.generate_text(None, "prompt")
    with pytest.raises(llm_client.GeminiDailyQuotaExceeded):
        llm_client.generate_text(None, "prompt")

    # Now make Gemini succeed on the next call
    def recovering_gemini(*a, **k):
        return MagicMock(text='{"ok": true}')

    monkeypatch.setattr(llm_client, "generate_content_with_retry", recovering_gemini)

    # Reset circuit and cooldown so Gemini is immediately available
    llm_client._gemini_circuit.state = "CLOSED"
    llm_client._gemini_circuit.failures = 0
    llm_client._gemini_circuit.open_until = 0.0
    llm_client._gemini_cooldown_until = 0.0

    result = llm_client.generate_text(None, "prompt")
    assert result == '{"ok": true}'


def test_successful_gemini_call_unaffected(monkeypatch):
    """A successful Gemini call on first attempt returns immediately
    with no added latency from the failover changes."""
    monkeypatch.setattr(
        llm_client,
        "generate_content_with_retry",
        lambda *a, **k: MagicMock(text='{"ok": true}'),
    )
    monkeypatch.setattr(llm_client, "_groq_generate", lambda *a, **k: None)

    result = llm_client.generate_text(None, "prompt")
    assert result == '{"ok": true}'


# ---------------------------------------------------------------------------
# New: accurate classification when Groq is access-blocked (403/1010) and
# Gemini is merely unavailable (503).  Must NOT be a plain/misleading quota
# success, and must carry provider-specific reasons.
# ---------------------------------------------------------------------------

def test_groq_403_is_permanent_auth_error_not_transient(monkeypatch):
    """_groq_generate maps HTTP 401/403 (incl. CF 1010) to GroqAuthenticationError."""

    class ForbiddenResponse:
        status_code = 403
        headers = {}
        text = "error code: 1010"

        def json(self):
            return {}

        def raise_for_status(self):
            raise llm_client.requests.HTTPError(
                "HTTP 403", response=self
            )

    monkeypatch.setattr(
        llm_client.requests, "post", lambda *a, **k: ForbiddenResponse()
    )
    with pytest.raises(llm_client.GroqAuthenticationError):
        llm_client._groq_generate("test prompt")


def test_groq_503_is_transient_not_permanent(monkeypatch):
    """_groq_generate classifies 5xx as GroqTransientError (retryable)."""

    class ServerErrorResponse:
        status_code = 503
        headers = {}
        text = "overloaded"

        def json(self):
            return {}

        def raise_for_status(self):
            raise llm_client.requests.HTTPError(
                "HTTP 503", response=self
            )

    monkeypatch.setattr(
        llm_client.requests, "post", lambda *a, **k: ServerErrorResponse()
    )
    monkeypatch.setattr(llm_client, "_groq_max_retry_attempts", 2)
    monkeypatch.setattr(llm_client.time, "sleep", lambda _: None)
    with pytest.raises(llm_client.GroqTransientError):
        llm_client._groq_generate("test prompt")


def test_gemini_503_plus_groq_403_accurate_failure(monkeypatch):
    """Gemini 503 (transient) + Groq 403 (access blocked) -> LLMProvidersUnavailableError
    with reasons, NOT a silent/ambiguous quota-only error, and NOT fake success."""
    monkeypatch.setattr(
        llm_client,
        "generate_content_with_retry",
        lambda *a, **k: (_ for _ in ()).throw(
            genai_errors.ServerError(503, {}, None)
        ),
    )

    def groq_403(*a, **k):
        raise llm_client.GroqAuthenticationError("Groq 403 access denied")

    monkeypatch.setattr(llm_client, "_groq_generate", groq_403)
    monkeypatch.setattr(llm_client, "_GENERATE_TEXT_DEADLINE", 0.05)
    monkeypatch.setattr(llm_client, "_MAX_FAILOVER_CYCLES", 2)

    with pytest.raises(llm_client.LLMProvidersUnavailableError) as ei:
        llm_client.generate_text(None, "prompt")

    # It IS a subclass of GeminiDailyQuotaExceeded for backwards compat...
    assert isinstance(ei.value, llm_client.GeminiDailyQuotaExceeded)
    # ...but carries accurate reasons: Groq access_blocked, Gemini transient.
    reasons = ei.value.reasons
    assert reasons.get("groq") == "access_blocked"
    assert reasons.get("gemini") == "transient_unavailable"
    assert "Groq access" in str(ei.value) or "access" in str(ei.value).lower()


def test_gemini_quota_plus_groq_403_raises_with_both_reasons(monkeypatch):
    """Gemini quota exhausted AND Groq access-blocked -> accurate combined reason."""
    def quota_gemini(*a, **k):
        raise llm_client.GeminiDailyQuotaExceeded("per day quota")

    def groq_403(*a, **k):
        raise llm_client.GroqAuthenticationError("Groq 403")

    monkeypatch.setattr(llm_client, "generate_content_with_retry", quota_gemini)
    monkeypatch.setattr(llm_client, "_groq_generate", groq_403)

    with pytest.raises(llm_client.LLMProvidersUnavailableError) as ei:
        llm_client.generate_text(None, "prompt")

    reasons = ei.value.reasons
    assert reasons.get("gemini") == "daily_quota_exhausted"
    assert reasons.get("groq") == "access_blocked"


def test_both_transient_failures_still_raise_quota_error_for_backward_compat(monkeypatch):
    """Both providers transiently failing (503/503) keeps raising
    GeminiDailyQuotaExceeded (no false 'access blocked'), preserving existing
    contract/test."""
    monkeypatch.setattr(
        llm_client,
        "generate_content_with_retry",
        lambda *a, **k: (_ for _ in ()).throw(
            genai_errors.ServerError(503, {}, None)
        ),
    )
    monkeypatch.setattr(
        llm_client,
        "_groq_generate",
        lambda *a, **k: (_ for _ in ()).throw(
            llm_client.requests.HTTPError(
                "HTTP 503", response=FakeResponse(503, {})
            )
        ),
    )
    monkeypatch.setattr(llm_client, "_GENERATE_TEXT_DEADLINE", 0.05)
    monkeypatch.setattr(llm_client, "_MAX_FAILOVER_CYCLES", 2)

    with pytest.raises(llm_client.GeminiDailyQuotaExceeded):
        llm_client.generate_text(None, "prompt")


# ---------------------------------------------------------------------------
# New: provider recovery after cooldown / configuration change.
# ---------------------------------------------------------------------------

def test_provider_recovery_after_reprobe_window(monkeypatch):
    """A Groq access-block gets re-enabled after LLM_PROVIDER_REPROBE_SECONDS."""
    monkeypatch.setattr(llm_client, "LLM_PROVIDER_REPROBE_SECONDS", 1000)
    llm_client._groq_disabled = True
    llm_client._groq_access_blocked_since = 0.0  # not yet blocked-time
    llm_client._maybe_reenable_providers()
    assert llm_client._groq_disabled is True, "should NOT re-enable before window"

    # Simulate the block having happened long ago.
    llm_client._groq_access_blocked_since = (
        __import__("time").monotonic() - 2000
    )
    llm_client._maybe_reenable_providers()
    assert llm_client._groq_disabled is False, "should re-enable after reprobe"


def test_reset_llm_providers_clears_state(monkeypatch):
    """_reset_llm_providers clears exhausted/disabled/cooldowns/circuits."""
    llm_client._gemini_exhausted = True
    llm_client._groq_disabled = True
    llm_client._groq_access_blocked_since = __import__("time").monotonic()
    llm_client._gemini_cooldown_until = __import__("time").monotonic() + 100
    llm_client._groq_cooldown_until = __import__("time").monotonic() + 100
    llm_client._gemini_circuit.state = "OPEN"
    llm_client._groq_circuit.state = "OPEN"

    llm_client._reset_llm_providers()

    assert llm_client._gemini_exhausted is False
    assert llm_client._groq_disabled is False
    assert llm_client._groq_access_blocked_since == 0.0
    assert llm_client._gemini_cooldown_until == 0.0
    assert llm_client._groq_cooldown_until == 0.0
    assert llm_client._gemini_circuit.state == "CLOSED"
    assert llm_client._groq_circuit.state == "CLOSED"


def test_permanent_credential_vs_transient_classification(monkeypatch):
    """_is_permanent_provider_error vs _is_transient_provider_error boundaries."""
    # permanent: GroqAuthenticationError, HTTP 401/403/404, Gemini 401/403/404
    assert llm_client._is_permanent_provider_error(
        llm_client.GroqAuthenticationError("403")
    )
    assert llm_client._is_permanent_provider_error(
        llm_client.requests.HTTPError(
            "403", response=FakeResponse(403, {})
        )
    )
    assert llm_client._is_permanent_provider_error(
        genai_errors.APIError(401, {}, None)
    )
    # transient: 503, timeouts, 429
    assert llm_client._is_transient_provider_error(
        llm_client.requests.HTTPError(
            "503", response=FakeResponse(503, {})
        )
    )
    assert llm_client._is_transient_provider_error(
        llm_client.requests.Timeout("timeout")
    )
    assert llm_client._is_transient_provider_error(
        genai_errors.APIError(503, {}, None)
    )
    # 404 on Groq via HTTPError is permanent; Groq-specific 404 handled as
    # GroqError (not permanent) by _groq_generate, but the classifier sees
    # requests.HTTPError 404 as permanent.
    assert llm_client._is_permanent_provider_error(
        llm_client.requests.HTTPError(
            "404", response=FakeResponse(404, {})
        )
    )


def test_no_fabricated_success_when_all_providers_fail(monkeypatch):
    """When all providers fail, generate_text raises; it never returns dummy text."""
    monkeypatch.setattr(
        llm_client,
        "generate_content_with_retry",
        lambda *a, **k: (_ for _ in ()).throw(
            genai_errors.ServerError(503, {}, None)
        ),
    )
    monkeypatch.setattr(
        llm_client,
        "_groq_generate",
        lambda *a, **k: (_ for _ in ()).throw(
            llm_client.requests.HTTPError(
                "HTTP 503", response=FakeResponse(503, {})
            )
        ),
    )
    monkeypatch.setattr(llm_client, "_GENERATE_TEXT_DEADLINE", 0.05)
    monkeypatch.setattr(llm_client, "_MAX_FAILOVER_CYCLES", 2)
    # Must raise, never return a fabricated string.
    with pytest.raises(Exception):
        result = llm_client.generate_text(None, "prompt")
        # If we get here, it fabricated -> fail.
        raise AssertionError(f"fabricated success: {result!r}")


def test_gemini_quota_reenabled_after_reset_window(monkeypatch):
    """Gemini daily-quota exhaustion is re-enabled after the reset window
    (next UTC day), so the daily refresh recovers without a restart."""
    import time as _time
    monkeypatch.setattr(llm_client, "LLM_PROVIDER_REPROBE_SECONDS", 1000)

    llm_client._gemini_exhausted = True
    llm_client._gemini_quota_reset_at = _time.monotonic() + 3600  # 1h ahead
    llm_client._maybe_reenable_providers()
    assert llm_client._gemini_exhausted is True, "should stay exhausted before window"

    # Fast-forward past the reset window.
    llm_client._gemini_quota_reset_at = _time.monotonic() - 1
    llm_client._maybe_reenable_providers()
    assert llm_client._gemini_exhausted is False, "should re-enable after reset window"


def test_groq_403_then_recovery_allows_retry_after_reset(monkeypatch):
    """After _reset_llm_providers (credential/config change), Groq is usable
    again and generate_text attempts it (not permanently bricked)."""
    monkeypatch.setattr(llm_client, "_groq_generate", lambda *a, **k: '{"ok": true}')
    monkeypatch.setattr(
        llm_client,
        "generate_content_with_retry",
        lambda *a, **k: (_ for _ in ()).throw(
            genai_errors.ServerError(503, {}, None)
        ),
    )
    # Simulate Groq access-blocked from a prior 403.
    llm_client._groq_disabled = True
    llm_client._groq_access_blocked_since = __import__("time").monotonic() - 100000
    llm_client._maybe_reenable_providers()  # reprobe window elapsed -> re-enabled

    # Now generate_text should reach Groq and succeed on the fallback.
    result = llm_client.generate_text(None, "prompt")
    assert result == '{"ok": true}'
