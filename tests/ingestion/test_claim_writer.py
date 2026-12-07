from unittest.mock import MagicMock

from ingestion.persistence.claim.claim_writer import save_claim_data


def test_save_claim_with_entity_endpoints():
    claim = {
        "subject": "NVIDIA",
        "predicate": "DEVELOPS",
        "object": "H100",
        "description": "NVIDIA develops H100",
        "evidence_text": "NVIDIA develops H100"
    }

    entities = [
        {
            "name": "NVIDIA",
            "type": "Company",
            "description": "AI company"
        },
        {
            "name": "H100",
            "type": "Product",
            "description": "GPU"
        }
    ]

    tx = MagicMock()
    tx.run.return_value.single.return_value.data.return_value = {
        "claim_id": "claim_test",
        "predicate": "DEVELOPS",
        "status": "pending_verification"
    }

    result = save_claim_data(tx, claim, entities)

    assert result["predicate"] == "DEVELOPS"
    query = tx.run.call_args[0][0]
    assert "SUBJECT_OF" in query
    assert "OBJECT_OF" in query


def test_save_claim_with_literal_endpoint():
    claim = {
        "subject": "NVIDIA",
        "predicate": "REPORTED_REVENUE",
        "object": "$30 billion",
        "description": "NVIDIA reported revenue of $30 billion",
        "evidence_text": "NVIDIA reported revenue of $30 billion"
    }

    entities = [
        {
            "name": "NVIDIA",
            "type": "Company",
            "description": "AI company"
        }
    ]

    tx = MagicMock()
    tx.run.return_value.single.return_value.data.return_value = {
        "claim_id": "claim_test",
        "predicate": "REPORTED_REVENUE",
        "status": "pending_verification"
    }

    result = save_claim_data(tx, claim, entities)

    assert result["predicate"] == "REPORTED_REVENUE"
    query = tx.run.call_args[0][0]
    assert "SUBJECT_OF" in query
    assert "OBJECT_OF" in query
    assert tx.run.call_args.kwargs["object_id"] is None
    assert tx.run.call_args.kwargs["object_text"] == "$30 billion"
