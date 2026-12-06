
from generation.context_builder import build_context


def test_build_context():
    retrieval_result = {
        "query": "How is NVIDIA expanding AI infrastructure?",
        "evidences": [
            {
                "evidence_id": "E1",
                "text": "NVIDIA is expanding its AI infrastructure.",
                "expanded_context": {
                    "sources": [
                        {
                            "source_title": "NVIDIA Report",
                            "source_url": "https://nvidia.com/report"
                        }
                    ]
                }
            }
        ],
        "claims": {
            "C1": {
                "description": "NVIDIA is expanding AI infrastructure."
            }
        }
    }

    result = build_context(retrieval_result)

    assert result["query"] == retrieval_result["query"]
    assert result["evidences"] == retrieval_result["evidences"]
    assert result["claims"] == retrieval_result["claims"]
    assert result["sources"] == [
        {
            "source_title": "NVIDIA Report",
            "source_url": "https://nvidia.com/report"
        }
    ]


def test_build_context_deduplicates_sources():
    retrieval_result = {
        "query": "NVIDIA infrastructure",
        "evidences": [
            {
                "evidence_id": "E1",
                "expanded_context": {
                    "sources": [
                        {
                            "source_title": "NVIDIA Report",
                            "source_url": "https://nvidia.com/report"
                        }
                    ]
                }
            },
            {
                "evidence_id": "E2",
                "expanded_context": {
                    "sources": [
                        {
                            "source_title": "NVIDIA Report",
                            "source_url": "https://nvidia.com/report"
                        }
                    ]
                }
            }
        ],
        "claims": {}
    }

    result = build_context(retrieval_result)

    assert len(result["sources"]) == 1


def test_build_context_skips_sources_without_url():
    retrieval_result = {
        "query": "NVIDIA infrastructure",
        "evidences": [
            {
                "evidence_id": "E1",
                "expanded_context": {
                    "sources": [
                        {
                            "source_title": "Unknown source",
                            "source_url": None
                        }
                    ]
                }
            }
        ],
        "claims": {}
    }

    result = build_context(retrieval_result)

    assert result["sources"] == []
