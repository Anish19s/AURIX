from unittest.mock import patch
from agents.research_tools import search_company_knowledge
from agents.research_tools import search_company_knowledge, search_entity_knowledge

@patch("agents.research_tools.hybrid_retrieve")
def test_search_company_knowledge(mock_retrieve):
    expected = {
        "query": "NVIDIA AI infrastructure",
        "evidences": [],
        "claims": {}
    }

    mock_retrieve.return_value = expected

    result = search_company_knowledge(
        "mock_driver",
        "mock_client",
        "NVIDIA AI infrastructure",
        limit=5
    )

    assert result == expected

    mock_retrieve.assert_called_once_with(
        "mock_driver",
        "mock_client",
        "NVIDIA AI infrastructure",
        limit=5
    )


@patch("agents.research_tools.hybrid_retrieve")
def test_search_entity_knowledge(mock_retrieve):
    expected = {"query": "NVIDIA AI", "evidences": [], "claims": {}}
    mock_retrieve.return_value = expected

    result = search_entity_knowledge(
        "mock_driver",
        "mock_client",
        "NVIDIA AI",
        entity_name="NVIDIA",
        limit=5
    )

    assert result == expected

    mock_retrieve.assert_called_once_with(
        "mock_driver",
        "mock_client",
        "NVIDIA AI",
        entity_name="NVIDIA",
        limit=5
    )