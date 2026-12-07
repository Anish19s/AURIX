from ingestion.persistence.claim.claim_mapper import prepare_claim


def test_prepare_claim():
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

    claim = {
        "subject": "NVIDIA",
        "predicate": "DEVELOPS",
        "object": "H100",
        "description": "NVIDIA develops H100",
        "evidence_text": "NVIDIA develops H100"
    }

    result = prepare_claim(claim, entities)

    assert result["claim_id"].startswith("claim_")
    assert result["subject"]["name"] == "NVIDIA"
    assert result["object"]["name"] == "H100"
    assert result["predicate"] == "DEVELOPS"
    assert result["description"] == "NVIDIA develops H100"
    assert result["valid_from"] is None
    assert result["valid_to"] is None

    print("Valid claim test passed!")


def test_invalid_claim():
    claim = {
        "subject": "NVIDIA",
        "predicate": "DEVELOPS",
        "object": "",
        "description": "NVIDIA develops H100",
        "evidence_text": "NVIDIA develops H100"
    }

    try:
        prepare_claim(claim, [])
    except ValueError:
        print("Invalid claim test passed!")
    else:
        raise AssertionError("Expected ValueError")


def test_missing_entity():
    entities = [
        {
            "name": "NVIDIA",
            "type": "Company",
            "description": "AI company"
        }
    ]

    claim = {
        "subject": "NVIDIA",
        "predicate": "DEVELOPS",
        "object": "H100",
        "description": "NVIDIA develops H100",
        "evidence_text": "NVIDIA develops H100"
    }

    result = prepare_claim(claim, entities)

    assert result["subject"] is not None
    assert result["object"] is None
    assert result["subject_text"] == "NVIDIA"
    assert result["object_text"] == "H100"

if __name__ == "__main__":
    test_prepare_claim()
    test_invalid_claim()
    test_missing_entity()
