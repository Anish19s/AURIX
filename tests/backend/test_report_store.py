"""Tests for Stage 4A bounded report storage and read-only retrieval."""

import json
import os

import pytest
from fastapi.testclient import TestClient

from backend.core import report_store
from backend.main import app


class MockDriver:
    def verify_connectivity(self):
        pass

    def close(self):
        pass


@pytest.fixture
def reports_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(report_store, "_REPORTS_DIR", str(tmp_path))
    # Also reset any cached module-level dir reference used by helpers.
    monkeypatch.setattr(report_store, "MAX_REPORTS", 50)
    yield tmp_path
    report_store.clear_reports()


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr("backend.main.create_neo4j_driver", lambda: MockDriver())
    monkeypatch.setattr("backend.main.create_gemini_client", lambda: object())
    with TestClient(app) as test_client:
        from backend.api import research as research_module
        research_module._rate_limit_data = {}
        yield test_client


def _bundle(report_id="r1", final_report="A report", **overrides):
    bundle = {
        "report_id": report_id,
        "query": "Compare A and B",
        "final_report": final_report,
        "evidences": [
            {
                "evidence_id": "ev1",
                "text": "Some evidence text",
                "source_title": "Src",
                "source_url": "https://example.com",
            }
        ],
        "citation_validation": {"valid": True, "uncited_sentences": []},
        "semantic_validation": {"status": "passed"},
        "deterministic_findings": [
            {"citation_id": "ev1", "mismatches": [], "status": "clean"}
        ],
    }
    bundle.update(overrides)
    return bundle


# ---------------------------------------------------------------------------
# Storage unit tests
# ---------------------------------------------------------------------------

def test_save_and_load_roundtrip(reports_dir):
    bundle = _bundle()
    assert report_store.save_report(bundle) is True
    loaded = report_store.load_report("r1")
    assert loaded is not None
    assert loaded["report_id"] == "r1"
    assert loaded["final_report"] == "A report"
    assert loaded["citation_validation"] == bundle["citation_validation"]
    assert loaded["semantic_validation"] == bundle["semantic_validation"]
    assert loaded["deterministic_findings"] == bundle["deterministic_findings"]
    assert loaded["evidences"] == bundle["evidences"]


def test_save_excludes_knowledge_graph(reports_dir):
    bundle = _bundle(knowledge_graph={"report_id": "r1", "nodes": [], "edges": []})
    assert report_store.save_report(bundle) is True
    loaded = report_store.load_report("r1")
    assert "knowledge_graph" not in loaded


def test_load_missing_returns_none(reports_dir):
    assert report_store.load_report("does-not-exist") is None


def test_load_invalid_id_returns_none(reports_dir):
    assert report_store.load_report("../etc/passwd") is None
    assert report_store.load_report("a/b") is None
    assert report_store.load_report("") is None


def test_load_malformed_json_returns_none(reports_dir):
    path = report_store._report_path("badid")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("{ not valid json ")
    assert report_store.load_report("badid") is None


def test_load_non_object_json_returns_none(reports_dir):
    path = report_store._report_path("listid")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump([1, 2, 3], handle)
    assert report_store.load_report("listid") is None


def test_save_invalid_id_rejected(reports_dir):
    assert report_store.save_report(_bundle(report_id="../evil")) is False
    assert report_store.save_report(_bundle(report_id="a/b")) is False


def test_save_non_dict_rejected(reports_dir):
    assert report_store.save_report(["not", "a", "dict"]) is False


def test_atomic_write_leaves_no_temp_files(reports_dir):
    report_store.save_report(_bundle())
    leftovers = [n for n in os.listdir(reports_dir) if n.startswith(".tmp_report_")]
    assert leftovers == []
    # Exactly one .json for the report.
    assert [n for n in os.listdir(reports_dir) if n.endswith(".json")] == ["r1.json"]


def test_retention_evicts_oldest(reports_dir, monkeypatch):
    monkeypatch.setattr(report_store, "MAX_REPORTS", 3)
    for i in range(5):
        assert report_store.save_report(_bundle(report_id=f"r{i}")) is True
    # Oldest (r0, r1) evicted; newest three remain.
    assert report_store.load_report("r0") is None
    assert report_store.load_report("r1") is None
    assert report_store.load_report("r2") is not None
    assert report_store.load_report("r3") is not None
    assert report_store.load_report("r4") is not None


def test_retention_cap_default_is_50(reports_dir):
    assert report_store.MAX_REPORTS == 50


# ---------------------------------------------------------------------------
# Endpoint tests
# ---------------------------------------------------------------------------

def test_get_report_success(client, reports_dir, monkeypatch):
    # Persist a bundle via the storage layer directly.
    monkeypatch.setattr(report_store, "_REPORTS_DIR", str(reports_dir))
    if report_store.save_report(_bundle(report_id="abc123")) is not True:
        pytest.fail("setup save failed")

    response = client.get("/api/report/abc123")
    assert response.status_code == 200
    body = response.json()
    assert body["report_id"] == "abc123"
    assert body["final_report"] == "A report"
    assert body["semantic_validation"] == {"status": "passed"}


def test_get_report_missing_returns_404(client, reports_dir, monkeypatch):
    monkeypatch.setattr(report_store, "_REPORTS_DIR", str(reports_dir))
    response = client.get("/api/report/nope-does-not-exist")
    assert response.status_code == 404


def test_get_report_invalid_id_returns_404(client, reports_dir, monkeypatch):
    monkeypatch.setattr(report_store, "_REPORTS_DIR", str(reports_dir))
    response = client.get("/api/report/..%2F..%2Fetc%2Fpasswd")
    assert response.status_code == 404


def test_get_report_does_not_trigger_research(client, reports_dir, monkeypatch):
    monkeypatch.setattr(report_store, "_REPORTS_DIR", str(reports_dir))

    def boom(*args, **kwargs):
        raise AssertionError("research must not be invoked by GET /api/report/{id}")

    monkeypatch.setattr("backend.api.research.run_research_workflow", boom)

    # First create a stored report without calling /api/research.
    assert report_store.save_report(_bundle(report_id="nopipeline")) is True

    response = client.get("/api/report/nopipeline")
    assert response.status_code == 200
    assert response.json()["report_id"] == "nopipeline"


def test_research_response_still_backward_compatible(client, reports_dir, monkeypatch):
    """The POST /api/research response shape is unchanged and still works."""

    def mock_workflow(driver, client, query, research_mode="hybrid"):
        return {
            "final_report": "NVIDIA has a strong position in AI chips.",
        }

    monkeypatch.setattr("backend.api.research.run_research_workflow", mock_workflow)
    # Also stub artifact extraction dependencies that the real pipeline needs.
    monkeypatch.setattr(
        "backend.api.research.extract_workflow_artifacts",
        lambda driver, query, final: {
            "report_id": "resp-backcompat",
            "query": query,
            "status": "completed",
            "generated_at": "2026-01-01T00:00:00Z",
            "final_report": final["final_report"],
            "key_findings": [],
            "evidences": [],
            "references": [],
            "displayed_references": [],
            "research_gaps": [],
            "research_process": {"stages": [], "tasks": [], "followup_results": []},
            "knowledge_graph": {"report_id": "resp-backcompat", "query_focus": "", "nodes": [], "edges": []},
            "citation_validation": {"valid": True},
            "semantic_validation": {"status": "passed"},
            "deterministic_findings": [],
        },
    )

    response = client.post(
        "/api/research",
        json={"query": "Analyze NVIDIA AI chips"},
    )
    assert response.status_code == 200
    body = response.json()
    # Original fields still present.
    assert body["status"] == "completed"
    assert body["final_report"] == "NVIDIA has a strong position in AI chips."
    assert body["report_id"] == "resp-backcompat"
    # Validation fields present in the response (backward compatible).
    assert body["semantic_validation"] == {"status": "passed"}
    # And the bundle was persisted for retrieval.
    stored = client.get("/api/report/resp-backcompat")
    assert stored.status_code == 200
    assert stored.json()["final_report"] == "NVIDIA has a strong position in AI chips."


def test_research_persistence_failure_does_not_fail_response(
    client, reports_dir, monkeypatch
):
    """If persistence fails, the research response still succeeds."""

    def mock_workflow(driver, client, query, research_mode="hybrid"):
        return {"final_report": "Still works."}

    monkeypatch.setattr("backend.api.research.run_research_workflow", mock_workflow)
    monkeypatch.setattr(
        "backend.api.research.extract_workflow_artifacts",
        lambda driver, query, final: {
            "report_id": "nopersist",
            "query": query,
            "status": "completed",
            "generated_at": "2026-01-01T00:00:00Z",
            "final_report": final["final_report"],
            "key_findings": [],
            "evidences": [],
            "references": [],
            "displayed_references": [],
            "research_gaps": [],
            "research_process": {"stages": [], "tasks": [], "followup_results": []},
            "knowledge_graph": {"report_id": "nopersist", "query_focus": "", "nodes": [], "edges": []},
            "citation_validation": {},
            "semantic_validation": {"status": "passed"},
            "deterministic_findings": [],
        },
    )

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr("backend.api.research.save_report", boom)

    response = client.post("/api/research", json={"query": "Test query"})
    assert response.status_code == 200
    assert response.json()["final_report"] == "Still works."


# ---------------------------------------------------------------------------
# Expanded bundle persistence tests (Stage 1 implementation)
# ---------------------------------------------------------------------------

_FULL_BUNDLE_FIELDS = {
    "report_id": "r-full",
    "query": "Compare NVIDIA and AMD",
    "final_report": "# Report\n\nNVIDIA leads in data center GPUs.",
    "evidences": [
        {
            "evidence_id": "EVD001",
            "text": "NVIDIA data center revenue grew 162%.",
            "source_title": "NVIDIA 10-K",
            "source_url": "https://investor.nvidia.com/",
            "score": 0.95,
            "rerank_score": 5.0,
            "retrieval_methods": ["vector"],
            "task_ids": ["T1"],
            "gap_ids": ["G1"],
        }
    ],
    "citation_validation": {"valid": True, "uncited_sentences": []},
    "semantic_validation": {"status": "passed"},
    "deterministic_findings": [{"citation_id": "EVD001", "status": "clean"}],
    "requirements": [
        {"req_id": "R1", "description": "NVIDIA market share", "evidence_ids": ["EVD001"]},
        {"req_id": "R2", "description": "AMD market share"},
    ],
    "research_gaps": [
        {"gap_id": "G1", "missing_area": "AMD details", "research_question": "What is AMD's share?", "priority": 1, "status": "investigated", "followup_evidence_count": 0}
    ],
    "research_process": {
        "stages": [{"id": "planning", "label": "Planning", "status": "completed", "detail": "1 task"}],
        "tasks": [{"task_id": "T1", "question": "NVIDIA share?", "priority": 1, "status": "completed", "evidence_count": 1, "claim_count": 0}],
        "followup_results": [{"gap_id": "G1", "research_question": "AMD share?", "evidence_count": 0, "claim_count": 0, "evidence_ids": [], "status": "completed"}],
    },
    "key_findings": [
        {"id": "F1", "title": "NVIDIA leads", "detail": "NVIDIA leads in data center GPUs.", "evidence_ids": ["EVD001"], "citation_indices": [1]}
    ],
    "references": [
        {"index": 1, "id": "src-01", "title": "NVIDIA 10-K", "publisher": "NVIDIA", "author": "NVIDIA", "source_type": "Corpus Document", "published_at": "Undated", "url": "https://investor.nvidia.com/", "excerpt": "NVIDIA data center revenue grew 162%.", "domain": "investor.nvidia.com", "evidence_ids": ["EVD001"]}
    ],
    "displayed_references": [
        {"index": 1, "id": "src-01", "title": "NVIDIA 10-K", "publisher": "NVIDIA", "author": "NVIDIA", "source_type": "Corpus Document", "published_at": "Undated", "url": "https://investor.nvidia.com/", "excerpt": "NVIDIA data center revenue grew 162%.", "domain": "investor.nvidia.com", "evidence_ids": ["EVD001"]}
    ],
    "generated_at": "2026-01-01T00:00:00Z",
    "status": "completed",
}


def test_full_bundle_save_load_roundtrip(reports_dir):
    """All 14 bundle fields survive save and load."""
    assert report_store.save_report(_FULL_BUNDLE_FIELDS) is True
    loaded = report_store.load_report("r-full")
    assert loaded is not None
    assert loaded["report_id"] == "r-full"
    assert loaded["query"] == "Compare NVIDIA and AMD"
    assert loaded["final_report"] == "# Report\n\nNVIDIA leads in data center GPUs."
    assert loaded["evidences"] == _FULL_BUNDLE_FIELDS["evidences"]
    assert loaded["citation_validation"] == _FULL_BUNDLE_FIELDS["citation_validation"]
    assert loaded["semantic_validation"] == _FULL_BUNDLE_FIELDS["semantic_validation"]
    assert loaded["deterministic_findings"] == _FULL_BUNDLE_FIELDS["deterministic_findings"]
    # Newly persisted fields.
    assert loaded["requirements"] == _FULL_BUNDLE_FIELDS["requirements"]
    assert loaded["research_gaps"] == _FULL_BUNDLE_FIELDS["research_gaps"]
    assert loaded["research_process"] == _FULL_BUNDLE_FIELDS["research_process"]
    assert loaded["key_findings"] == _FULL_BUNDLE_FIELDS["key_findings"]
    assert loaded["references"] == _FULL_BUNDLE_FIELDS["references"]
    assert loaded["displayed_references"] == _FULL_BUNDLE_FIELDS["displayed_references"]
    assert loaded["generated_at"] == _FULL_BUNDLE_FIELDS["generated_at"]
    assert loaded["status"] == _FULL_BUNDLE_FIELDS["status"]


def test_full_bundle_get_endpoint(client, reports_dir, monkeypatch):
    """GET /api/report/{id} returns all expanded artifacts."""
    monkeypatch.setattr(report_store, "_REPORTS_DIR", str(reports_dir))
    assert report_store.save_report(_FULL_BUNDLE_FIELDS) is True

    response = client.get("/api/report/r-full")
    assert response.status_code == 200
    body = response.json()
    assert body["report_id"] == "r-full"
    assert body["query"] == "Compare NVIDIA and AMD"
    assert body["status"] == "completed"
    assert body["generated_at"] == "2026-01-01T00:00:00Z"
    assert len(body["requirements"]) == 2
    assert body["requirements"][0]["req_id"] == "R1"
    assert body["requirements"][0]["evidence_ids"] == ["EVD001"]
    assert len(body["research_gaps"]) == 1
    assert body["research_gaps"][0]["gap_id"] == "G1"
    assert len(body["research_process"]["tasks"]) == 1
    assert len(body["key_findings"]) == 1
    assert len(body["references"]) == 1
    assert len(body["displayed_references"]) == 1


def test_seven_field_report_still_readable(reports_dir):
    """Existing seven-field stored reports remain readable (backward compat)."""
    legacy = {
        "report_id": "r-legacy",
        "query": "legacy query",
        "final_report": "legacy report",
        "evidences": [],
        "citation_validation": {},
        "semantic_validation": {},
        "deterministic_findings": [],
    }
    assert report_store.save_report(legacy) is True
    loaded = report_store.load_report("r-legacy")
    assert loaded is not None
    assert loaded["report_id"] == "r-legacy"
    assert loaded["final_report"] == "legacy report"
    # New fields are simply absent (not present in the legacy file).
    assert "requirements" not in loaded
    assert "research_gaps" not in loaded
    assert "research_process" not in loaded


def test_missing_optional_fields_handled_safely(reports_dir):
    """Bundle with only required fields persists without error."""
    minimal = {"report_id": "r-minimal", "query": "q"}
    assert report_store.save_report(minimal) is True
    loaded = report_store.load_report("r-minimal")
    assert loaded is not None
    assert loaded["report_id"] == "r-minimal"
    assert loaded["query"] == "q"
    # Missing fields are absent (not filled with defaults by the store).
    assert "final_report" not in loaded
    assert "evidences" not in loaded


def test_serialization_failure_does_not_corrupt_existing(reports_dir):
    """A bundle with a non-serializable value fails safely and leaves existing reports intact."""
    # First save a valid report.
    assert report_store.save_report(_FULL_BUNDLE_FIELDS) is True
    assert report_store.load_report("r-full") is not None

    # Now attempt to save a bundle containing a non-serializable object
    # that _json_default cannot handle (e.g. a complex number).
    bad_bundle = dict(_FULL_BUNDLE_FIELDS)
    bad_bundle["report_id"] = "r-bad"
    bad_bundle["query"] = complex(1, 2)

    assert report_store.save_report(bad_bundle) is False

    # Existing report must still be intact.
    loaded = report_store.load_report("r-full")
    assert loaded is not None
    assert loaded["final_report"] == _FULL_BUNDLE_FIELDS["final_report"]

    # The bad report must not have been written.
    assert report_store.load_report("r-bad") is None


def test_concurrent_saves_do_not_corrupt(reports_dir):
    """Concurrent saves under the write lock do not corrupt reports."""
    import threading

    errors = []

    def save_one(i):
        try:
            bundle = dict(_FULL_BUNDLE_FIELDS)
            bundle["report_id"] = f"r-concurrent-{i}"
            bundle["query"] = f"Query {i}"
            assert report_store.save_report(bundle) is True
        except Exception as exc:  # pragma: no cover - defensive
            errors.append(exc)

    threads = [threading.Thread(target=save_one, args=(i,)) for i in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == [], f"Concurrent save errors: {errors}"
    # All 10 reports plus the pre-existing r-full must be readable.
    for i in range(10):
        loaded = report_store.load_report(f"r-concurrent-{i}")
        assert loaded is not None, f"r-concurrent-{i} not readable"
        assert loaded["query"] == f"Query {i}"


def test_json_default_handles_known_types(reports_dir):
    """_json_default serializes datetime, UUID, set, and bytes explicitly."""
    import uuid
    from datetime import datetime

    # Values must be in persisted keys (_BUNDLE_KEYS) to reach serialization.
    bundle = {
        "report_id": "r-types",
        "query": datetime(2026, 1, 1, 0, 0, 0),
        "final_report": str(uuid.uuid4()),
        "evidences": [
            {
                "evidence_id": "EVD001",
                "text": "text",
                "_tags": {3, 1, 2},
                "_raw": b"hello",
            }
        ],
        "citation_validation": {},
        "semantic_validation": {},
        "deterministic_findings": [],
    }
    assert report_store.save_report(bundle) is True
    loaded = report_store.load_report("r-types")
    assert loaded is not None
    # datetime in query key is ISO-formatted by _json_default
    assert loaded["query"] == "2026-01-01T00:00:00"
    # set inside evidence record is sorted list
    assert loaded["evidences"][0]["_tags"] == [1, 2, 3]
    # bytes inside evidence record is decoded string
    assert loaded["evidences"][0]["_raw"] == "hello"


# ---------------------------------------------------------------------------
# Requirement-to-evidence linkage tests
# ---------------------------------------------------------------------------

def test_requirement_evidence_linkage_deterministic():
    """Requirement -> evidence mapping is deterministic from raw workflow data."""
    from backend.core.research_adapter import _build_requirement_evidence_map

    initial_results = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "result": {
                    "evidences": [
                        {"evidence_id": "EVD001", "text": "NVIDIA revenue"},
                        {"evidence_id": "EVD002", "text": "NVIDIA chips"},
                    ]
                },
            }
        ]
    }
    gap_analysis = {
        "gaps": [
            {"gap_id": "G1", "req_id": "R1", "task_id": "T1"},
        ]
    }
    followup_results = {
        "final_results": [
            {
                "gap_id": "G1",
                "task_id": "T1",
                "result": {
                    "evidences": [
                        {"evidence_id": "EVD003", "text": "followup evidence"}
                    ]
                },
            }
        ]
    }

    mapping = _build_requirement_evidence_map(initial_results, gap_analysis, followup_results)

    assert mapping == {"R1": {"EVD001", "EVD002", "EVD003"}}


def test_requirement_evidence_linkage_no_gap_req_id():
    """Without gap.req_id, no linkage is established (never invent associations)."""
    from backend.core.research_adapter import _build_requirement_evidence_map

    initial_results = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "result": {"evidences": [{"evidence_id": "EVD001", "text": "x"}]},
            }
        ]
    }
    gap_analysis = {"gaps": [{"gap_id": "G1"}]}  # No req_id
    followup_results = {"final_results": [
        {"gap_id": "G1", "result": {"evidences": [{"evidence_id": "EVD002", "text": "y"}]}}
    ]}

    mapping = _build_requirement_evidence_map(initial_results, gap_analysis, followup_results)

    assert mapping == {}


def test_requirement_evidence_linkage_empty_inputs():
    """Empty workflow data yields empty mapping."""
    from backend.core.research_adapter import _build_requirement_evidence_map

    mapping = _build_requirement_evidence_map({}, {}, {})
    assert mapping == {}

    mapping = _build_requirement_evidence_map(
        {"completed_tasks": []},
        {"gaps": []},
        {"final_results": []},
    )
    assert mapping == {}