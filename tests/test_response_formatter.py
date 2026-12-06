
from generation.response_formatter import format_response


def test_format_response():
    answer = "NVIDIA expanded its AI infrastructure [E1]."
    citations = [
        {
            "evidence_id": "E1",
            "source_title": "NVIDIA Annual Report",
            "source_url": "https://example.com/report"
        }
    ]

    result = format_response(answer, citations)

    assert result["answer"] == answer
    assert result["citations"] == citations


def test_format_response_with_no_citations():
    answer = "The available evidence is insufficient."
    citations = []

    result = format_response(answer, citations)

    assert result == {
        "answer": answer,
        "citations": []
    }
