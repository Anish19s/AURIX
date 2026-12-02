
from unittest.mock import patch

from ingestion.extraction.claim_extractor import extract_claims


def test_valid_exact_evidence():
    chunk_text = "NVIDIA reported revenue of $30 billion in Q2 2024."

    gemini_response = {
        "claims": [
            {
                "subject": "NVIDIA",
                "predicate": "REPORTED_REVENUE",
                "object": "$30 billion",
                "description": "NVIDIA reported revenue of $30 billion in Q2 2024.",
                "evidence_text": "NVIDIA reported revenue of $30 billion in Q2 2024."
            }
        ]
    }

    with patch(
        "ingestion.extraction.claim_extractor.generate_text",
        return_value=__import__("json").dumps(gemini_response)
    ):
        result = extract_claims(None, chunk_text)

    assert len(result) == 1
    assert result[0]["evidence_text"] in chunk_text


def test_paraphrased_evidence_rejected():
    chunk_text = "NVIDIA reported revenue of $30 billion in Q2 2024."

    gemini_response = {
        "claims": [
            {
                "subject": "NVIDIA",
                "predicate": "REPORTED_REVENUE",
                "object": "$30 billion",
                "description": "NVIDIA generated $30 billion in revenue during Q2 2024.",
                "evidence_text": "NVIDIA generated $30 billion in revenue during Q2 2024."
            }
        ]
    }

    with patch(
        "ingestion.extraction.claim_extractor.generate_text",
        return_value=__import__("json").dumps(gemini_response)
    ):
        result = extract_claims(None, chunk_text)

    assert result == []


def test_invalid_claim_rejected():
    chunk_text = "NVIDIA reported revenue of $30 billion."

    gemini_response = {
        "claims": [
            {
                "subject": "NVIDIA",
                "predicate": "REPORTED_REVENUE",
                "object": "$30 billion",
                "description": "NVIDIA reported revenue of $30 billion.",
                "evidence_text": ""
            }
        ]
    }

    with patch(
        "ingestion.extraction.claim_extractor.generate_text",
        return_value=__import__("json").dumps(gemini_response)
    ):
        result = extract_claims(None, chunk_text)

    assert result == []


if __name__ == "__main__":
    test_valid_exact_evidence()
    test_paraphrased_evidence_rejected()
    test_invalid_claim_rejected()
    print("Claim extractor tests passed!")
