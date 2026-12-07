
from retrieval.graph_expander import expand_evidence_context


class MockResult:
    def __init__(self, records):
        self.records = records

    def data(self):
        return self.records


class MockTransaction:
    def __init__(self, records):
        self.records = records
        self.query = None
        self.parameters = None

    def run(self, query, **parameters):
        self.query = query
        self.parameters = parameters
        return MockResult(self.records)


def test_expand_evidence_with_claims_and_sources():
    expected = {
        "evidence_id": "EVD001",
        "evidence_text": "NVIDIA expanded its AI infrastructure.",
        "claims": [
            {
                "claim_id": "CLM001",
                "claim_description": "NVIDIA expanded AI infrastructure.",
                "predicate": "EXPANDED",
                "subject": "NVIDIA",
                "object": "AI Infrastructure"
            }
        ],
        "sources": [
            {
                "source_title": "NVIDIA Annual Report",
                "source_url": "https://example.com/report"
            }
        ]
    }

    tx = MockTransaction([expected])

    result = expand_evidence_context(tx, "EVD001")

    assert result == expected
    assert tx.parameters == {"evidence_id": "EVD001"}


def test_expand_evidence_not_found():
    tx = MockTransaction([])

    result = expand_evidence_context(tx, "UNKNOWN")

    assert result == {}


def test_expand_evidence_without_claims_or_sources():
    expected = {
        "evidence_id": "EVD002",
        "evidence_text": "Some evidence text.",
        "claims": [],
        "sources": []
    }

    tx = MockTransaction([expected])

    result = expand_evidence_context(tx, "EVD002")

    assert result == expected
    assert result["claims"] == []
    assert result["sources"] == []
