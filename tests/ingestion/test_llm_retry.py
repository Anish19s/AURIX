from google.genai import errors

from ingestion.extraction import llm_client


class FakeModels:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)

    def generate_content(self, **kwargs):
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeClient:
    def __init__(self, outcomes):
        self.models = FakeModels(outcomes)


class FakeResponse:
    text = '{"entities": [], "relationships": [], "claims": []}'


def test_generate_text_retries_503_then_succeeds(monkeypatch):
    monkeypatch.setattr(llm_client, "MAX_RETRY_ATTEMPTS", 4)
    monkeypatch.setattr(llm_client, "CIRCUIT_PAUSE_SECONDS", 30)
    monkeypatch.setattr(llm_client.time, "sleep", lambda _: None)

    class FakeLimiter:
        def wait(self):
            return None

    monkeypatch.setattr(llm_client, "get_limiter", lambda model: FakeLimiter())

    llm_client._circuit_open_until = 0.0
    llm_client._circuit_failures = 0

    client = FakeClient([
        errors.ServerError(503, {"error": {"message": "overloaded"}}, None),
        FakeResponse(),
    ])

    response = llm_client.generate_content_with_retry(client, "test")

    assert response.text


def test_generate_text_handles_daily_quota(monkeypatch):
    monkeypatch.setattr(llm_client, "MAX_RETRY_ATTEMPTS", 4)

    client = FakeClient([
        errors.APIError(429, {"error": {"message": "Quota exceeded: PerDay"}}, None),
    ])

    try:
        llm_client.generate_content_with_retry(client, "test")
    except llm_client.GeminiDailyQuotaExceeded:
        return

    raise AssertionError("Expected GeminiDailyQuotaExceeded")
