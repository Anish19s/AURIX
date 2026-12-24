
from generation.citation_generator import generate_citations


def test_generate_citations():
    answer = "NVIDIA is expanding AI infrastructure [E1]."

    context = {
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
            }
        ]
    }

    result = generate_citations(answer, context)

    assert len(result) == 1
    assert result[0]["evidence_id"] == "E1"
    assert result[0]["source_title"] == "NVIDIA Report"
    assert result[0]["source_url"] == "https://nvidia.com/report"
    assert result[0]["citation_type"] == "evidence"
    assert result[0]["citation_id"] == "E1"


def test_generate_citations_multiple_evidence():
    answer = "NVIDIA is expanding infrastructure [E1]. It develops GPUs [E2]."

    context = {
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
                            "source_title": "GPU Report",
                            "source_url": "https://example.com/gpu"
                        }
                    ]
                }
            }
        ]
    }

    result = generate_citations(answer, context)

    assert len(result) == 2
    assert result[0]["evidence_id"] == "E1"
    assert result[1]["evidence_id"] == "E2"
    assert result[0]["citation_type"] == "evidence"
    assert result[1]["citation_type"] == "evidence"


def test_generate_citations_no_references():
    answer = "The available context does not provide enough information."

    context = {"evidences": []}

    result = generate_citations(answer, context)

    assert result == []

