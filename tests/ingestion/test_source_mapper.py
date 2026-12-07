
from ingestion.persistence.source.source_mapper import prepare_source


def test_prepare_source():
    document = {
        "document_id": "doc123",
        "source_url": "https://example.com/report.pdf",
        "file_name": "report.pdf",
        "metadata": {
            "title": "Annual Report",
            "author": "NVIDIA",
            "creationDate": "D:20260101000000"
        }
    }

    result = prepare_source(document)

    assert result["source_id"] == "doc123"
    assert result["url"] == "https://example.com/report.pdf"
    assert result["title"] == "Annual Report"
    assert result["publisher"] == "NVIDIA"
    assert result["source_type"] == "pdf"
    assert "accessed_at" in result

    print("Source mapper test passed!")


def test_source_title_fallback():
    document = {
        "document_id": "doc123",
        "source_url": "https://example.com/report.pdf",
        "file_name": "report.pdf",
        "metadata": {
            "author": "NVIDIA"
        }
    }

    result = prepare_source(document)

    assert result["title"] == "report.pdf"

    print("Source title fallback test passed!")


def test_missing_document_id():
    document = {
        "source_url": "https://example.com/report.pdf",
        "file_name": "report.pdf",
        "metadata": {}
    }

    try:
        prepare_source(document)
        assert False, "Expected ValueError"
    except ValueError:
        pass

    print("Missing document ID test passed!")


if __name__ == "__main__":
    test_prepare_source()
    test_source_title_fallback()
    test_missing_document_id()
