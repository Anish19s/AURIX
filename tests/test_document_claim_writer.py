from unittest.mock import MagicMock, patch
from ingestion.persistence.claim.document_claim import save_document_claims


def test_save_document_claims():

    extracted_document = {
        "file_name": "report.pdf",
        "number_of_pages": 2,
        "extraction": {
            "results": [
                {
                    "entities": [
                        {"name": "NVIDIA", "type": "Company"},
                        {"name": "H100", "type": "Product"}
                    ],
                    "claims": [
                        {
                            "subject": "NVIDIA",
                            "predicate": "DEVELOPS",
                            "object": "H100",
                            "description": "NVIDIA develops H100"
                        }
                    ]
                },
                {
                    "entities": [
                        {"name": "AMD", "type": "Company"},
                        {"name": "MI300", "type": "Product"}
                    ],
                    "claims": [
                        {
                            "subject": "AMD",
                            "predicate": "DEVELOPS",
                            "object": "MI300",
                            "description": "AMD develops MI300"
                        }
                    ]
                }
            ]
        }
    }

    driver = MagicMock()
    session = MagicMock()

    driver.session.return_value.__enter__.return_value = session

    session.execute_write.return_value = [
        {"claim_id": "claim_001"},
        {"claim_id": "claim_002"}
    ]

    result = save_document_claims(driver, extracted_document)

    assert len(result) == 2
    assert session.execute_write.call_count == 1

    args = session.execute_write.call_args.args

    assert len(args[1]) == 2  # Both claims collected
    assert len(args[2]) == 4  # All four entities collected

    print("Document claim writer test passed!")


def test_no_claims():

    extracted_document = {
        "extraction": {
            "results": [
                {
                    "entities": [
                        {"name": "NVIDIA", "type": "Company"}
                    ],
                    "claims": []
                }
            ]
        }
    }

    driver = MagicMock()

    result = save_document_claims(driver, extracted_document)

    assert result == []
    driver.session.assert_not_called()

    print("Empty claims test passed!")


if __name__ == "__main__":
    test_save_document_claims()
    test_no_claims()
