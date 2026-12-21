import pytest
from unittest.mock import MagicMock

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
    assert llm_client._groq_circuit.failures == 0
