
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
        assert set(item.keys()) == {"title", "url", "content", "score"}


def test_search_web_uses_basic_search_and_limit(monkeypatch):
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
        search_depth="basic",
        max_results=3,
        timeout=20
    )
