
from unittest.mock import MagicMock

from ingestion.persistence.source.source_writer import save_source


def test_save_source():
    tx = MagicMock()

    record = MagicMock()
    record.data.return_value = {
        "source_id": "doc123",
        "url": "https://example.com/report.pdf",
        "title": "Annual Report",
        "source_type": "pdf",
        "publisher": "NVIDIA",
        "accessed_at": "2026-12-03T00:00:00+00:00"
    }

    tx.run.return_value.single.return_value = record

    prepared_source = {
        "source_id": "doc123",
        "url": "https://example.com/report.pdf",
        "title": "Annual Report",
        "source_type": "pdf",
        "publisher": "NVIDIA",
        "accessed_at": "2026-12-03T00:00:00+00:00"
    }

    result = save_source(tx, prepared_source)

    assert result["source_id"] == "doc123"
    assert result["url"] == "https://example.com/report.pdf"
    assert result["title"] == "Annual Report"
    assert result["source_type"] == "pdf"
    assert result["publisher"] == "NVIDIA"

    tx.run.assert_called_once()

    print("Source writer test passed!")


def test_save_source_missing_record():
    tx = MagicMock()
    tx.run.return_value.single.return_value = None

    prepared_source = {
        "source_id": "doc123",
        "url": "https://example.com/report.pdf",
        "title": "Annual Report",
        "source_type": "pdf",
        "publisher": "NVIDIA",
        "accessed_at": "2026-12-03T00:00:00+00:00"
    }

    try:
        save_source(tx, prepared_source)
        assert False, "Expected ValueError"
    except ValueError:
        pass

    print("Missing source record test passed!")


if __name__ == "__main__":
    test_save_source()
    test_save_source_missing_record()
