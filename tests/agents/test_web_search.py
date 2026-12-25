
import pytest
from unittest.mock import MagicMock

from agents.web_search import search_web


def test_search_web_missing_api_key(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)

    with pytest.raises(ValueError):
        search_web("NVIDIA AI developments")


def test_search_web_returns_results(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "fake-test-key")

    mock_client = MagicMock()
    mock_client.search.return_value = {
        "results": [
            {
                "title": "NVIDIA AI News",
                "url": "https://example.com/nvidia",
                "content": "NVIDIA announced new AI developments.",
                "score": 0.95
            },
            {
                "title": "AI Research",
                "url": "https://example.com/research",
                "content": "New research in artificial intelligence.",
                "score": 0.88
            }
        ]
    }

    monkeypatch.setattr(
        "agents.web_search.TavilyClient",
        lambda api_key: mock_client
    )

    result = search_web("NVIDIA AI developments", max_results=2)

    assert len(result["results"]) == 2
    assert result["results"][0]["title"] == "NVIDIA AI News"
    assert result["results"][0]["url"] == "https://example.com/nvidia"
    assert result["results"][0]["score"] == 0.95

    for item in result["results"]:
        assert set(item.keys()) == {"title", "url", "content", "raw_content", "score"}


def test_search_web_uses_advanced_search_and_raw_content(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "fake-test-key")

    mock_client = MagicMock()
    mock_client.search.return_value = {"results": []}

    monkeypatch.setattr(
        "agents.web_search.TavilyClient",
        lambda api_key: mock_client
    )

    search_web("NVIDIA AI developments", max_results=3)

    mock_client.search.assert_called_once_with(
        query="NVIDIA AI developments",
        search_depth="advanced",
        max_results=3,
        timeout=20,
        include_raw_content=True
    )


def test_search_web_retries_then_succeeds(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "fake-test-key")
    monkeypatch.setattr("agents.web_search.time.sleep", lambda _: None)

    mock_client = MagicMock()
    mock_client.search.side_effect = [
        TimeoutError("request timed out"),
        {"results": [{"title": "OK", "url": "https://example.com/ok", "content": "ok", "score": 0.9}]},
    ]
    monkeypatch.setattr(
        "agents.web_search.TavilyClient", lambda api_key: mock_client
    )

    result = search_web("NVIDIA AI developments")

    assert result["error"] is None
    assert len(result["results"]) == 1
    assert mock_client.search.call_count == 2


def test_search_web_reports_error_after_exhausting_retries(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "fake-test-key")
    monkeypatch.setattr("agents.web_search.time.sleep", lambda _: None)

    mock_client = MagicMock()
    mock_client.search.side_effect = TimeoutError("request timed out")
    monkeypatch.setattr(
        "agents.web_search.TavilyClient", lambda api_key: mock_client
    )

    result = search_web("NVIDIA AI developments")

    assert result["results"] == []
    assert result["error"] is not None
    assert "timed out" in result["error"]
    assert mock_client.search.call_count == 3  # MAX_RETRIES


def test_search_web_handles_malformed_response(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "fake-test-key")

    mock_client = MagicMock()
    mock_client.search.return_value = "not a dict"
    monkeypatch.setattr(
        "agents.web_search.TavilyClient", lambda api_key: mock_client
    )

    result = search_web("NVIDIA AI developments")

    assert result["results"] == []
    assert result["error"] is None


def test_search_web_drops_items_without_usable_content(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "fake-test-key")

    mock_client = MagicMock()
    mock_client.search.return_value = {
        "results": [
            {"title": "Empty", "url": "https://example.com/empty"},
            {"title": "Good", "url": "https://example.com/good", "content": "useful info", "score": 0.9},
        ]
    }
    monkeypatch.setattr(
        "agents.web_search.TavilyClient", lambda api_key: mock_client
    )

    result = search_web("NVIDIA AI developments")

    assert len(result["results"]) == 1
    assert result["results"][0]["title"] == "Good"
