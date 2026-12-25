"""Regression tests for latency optimisations: batch expansion, embedding
cache, concurrent retrieval, and concurrent follow-up search."""

from retrieval.graph_expander import expand_evidence_contexts_batch
from retrieval.embedding_client import (
    generate_embedding,
    clear_embedding_cache,
)
from agents.research_executor import execute_research_plan
from agents.followup_research import conduct_followup_research


class MockResult:
    def __init__(self, records):
        self.records = records

    def data(self):
        return self.records


class MockTx:
    def __init__(self, records_by_id):
        self.records_by_id = records_by_id
        self.calls = []

    def run(self, query, **parameters):
        self.calls.append((query, parameters))
        ids = parameters.get("evidence_ids", [])
        records = [self.records_by_id[i] for i in ids if i in self.records_by_id]
        return MockResult(records)


def test_batch_expansion_single_query():
    """Batch expansion should issue exactly one UNWIND query for all IDs."""
    records_by_id = {
        "EVD001": {"evidence_id": "EVD001", "text": "T1"},
        "EVD002": {"evidence_id": "EVD002", "text": "T2"},
    }
    tx = MockTx(records_by_id)
    result = expand_evidence_contexts_batch(tx, ["EVD001", "EVD002"])

    assert len(tx.calls) == 1
    assert "UNWIND" in tx.calls[0][0]
    assert set(tx.calls[0][1]["evidence_ids"]) == {"EVD001", "EVD002"}
    assert set(result.keys()) == {"EVD001", "EVD002"}
    assert result["EVD001"]["evidence_id"] == "EVD001"
    assert result["EVD002"]["evidence_id"] == "EVD002"


def test_batch_expansion_empty():
    tx = MockTx({})
    result = expand_evidence_contexts_batch(tx, [])
    assert result == {}
    assert len(tx.calls) == 0


def test_batch_expansion_missing_ids():
    records_by_id = {"EVD001": {"evidence_id": "EVD001", "text": "T1"}}
    tx = MockTx(records_by_id)
    result = expand_evidence_contexts_batch(tx, ["EVD001", "EVD002"])

    assert set(result.keys()) == {"EVD001"}
    assert "EVD002" not in result


def test_embedding_cache_avoids_redundant_calls(monkeypatch):
    """Same text should hit the cache and not re-call the embedding API."""
    clear_embedding_cache()

    calls = []

    class FakeEmbedResult:
        class Embedding:
            values = [0.1, 0.2, 0.3]

        def __init__(self):
            self.embeddings = [self.Embedding()]

    class FakeModels:
        def embed_content(self, model, contents, config=None):
            calls.append(contents)
            return FakeEmbedResult()

    class FakeClient:
        models = FakeModels()

    client = FakeClient()

    # First call hits the API.
    v1 = generate_embedding(client, "NVIDIA Blackwell architecture", "RETRIEVAL_QUERY")
    # Second call with same text hits cache.
    v2 = generate_embedding(client, "NVIDIA Blackwell architecture", "RETRIEVAL_QUERY")
    # Different text hits the API again.
    v3 = generate_embedding(client, "AMD Instinct architecture", "RETRIEVAL_QUERY")

    assert v1 == v2 == [0.1, 0.2, 0.3]
    assert v3 == [0.1, 0.2, 0.3]
    assert len(calls) == 2  # only two distinct texts were embedded


def test_embedding_cache_is_keyed_by_task_type(monkeypatch):
    """Same text with different task types should cache separately."""
    clear_embedding_cache()

    calls = []

    class FakeEmbedResult:
        class Embedding:
            values = [0.9, 0.9, 0.9]

        def __init__(self):
            self.embeddings = [self.Embedding()]

    class FakeModels:
        def embed_content(self, model, contents, config=None):
            calls.append((contents, config.task_type if config else None))
            return FakeEmbedResult()

    class FakeClient:
        models = FakeModels()

    client = FakeClient()

    generate_embedding(client, "hello", "RETRIEVAL_QUERY")
    generate_embedding(client, "hello", "RETRIEVAL_DOCUMENT")

    assert len(calls) == 2
    assert calls[0][1] == "RETRIEVAL_QUERY"
    assert calls[1][1] == "RETRIEVAL_DOCUMENT"


def test_execute_research_plan_preserves_order(monkeypatch):
    """Parallel execution must return tasks in planner order."""
    call_order = []

    def fake_search(driver, client, question):
        call_order.append(question)
        return {
            "query": question,
            "evidences": [],
            "claims": {},
        }

    monkeypatch.setattr(
        "agents.research_executor.search_company_knowledge", fake_search
    )

    driver = object()
    client = object()

    plan = {
        "research_tasks": [
            {"task_id": "T3", "question": "query C"},
            {"task_id": "T1", "question": "query A"},
            {"task_id": "T2", "question": "query B"},
        ]
    }

    result = execute_research_plan(driver, client, plan)

    task_ids = [t["task_id"] for t in result["completed_tasks"]]
    assert task_ids == ["T1", "T2", "T3"]
    assert len(result["completed_tasks"]) == 3


def test_execute_research_plan_single_task_no_pool(monkeypatch):
    """Single task should not use the thread pool."""
    calls = []

    def fake_search(driver, client, question):
        calls.append(question)
        return {"query": question, "evidences": [], "claims": {}}

    monkeypatch.setattr(
        "agents.research_executor.search_company_knowledge", fake_search
    )

    driver = object()
    client = object()

    plan = {
        "research_tasks": [
            {"task_id": "T1", "question": "query A"},
        ]
    }

    result = execute_research_plan(driver, client, plan)

    assert len(result["completed_tasks"]) == 1
    assert result["completed_tasks"][0]["task_id"] == "T1"
    assert calls == ["query A"]


def test_conduct_followup_research_preserves_order(monkeypatch):
    """Parallel follow-up search must return gaps in gap_id order."""
    call_order = []

    def fake_search(query, max_results=5):
        call_order.append(query)
        return {"results": [{"title": query, "url": "https://example.com", "content": "x", "score": 0.9}]}

    monkeypatch.setattr("agents.followup_research.search_web", fake_search)

    driver = object()
    client = object()

    gap_analysis = {
        "gaps": [
            {"gap_id": "G3", "task_id": "T3", "research_question": "query C"},
            {"gap_id": "G1", "task_id": "T1", "research_question": "query A"},
            {"gap_id": "G2", "task_id": "T2", "research_question": "query B"},
        ]
    }

    result = conduct_followup_research(driver, client, gap_analysis)

    gap_ids = [r["gap_id"] for r in result["final_results"]]
    assert gap_ids == ["G1", "G2", "G3"]
    assert len(result["final_results"]) == 3


def test_conduct_followup_research_single_gap_no_pool(monkeypatch):
    """Single gap should not use the thread pool."""
    calls = []

    def fake_search(query, max_results=5):
        calls.append(query)
        return {"results": []}

    monkeypatch.setattr("agents.followup_research.search_web", fake_search)

    driver = object()
    client = object()

    gap_analysis = {
        "gaps": [
            {"gap_id": "G1", "task_id": "T1", "research_question": "query A"},
        ]
    }

    result = conduct_followup_research(driver, client, gap_analysis)

    assert len(result["final_results"]) == 1
    assert calls == ["query A"]


def test_execute_research_plan_uses_entity_retrieval_when_entities_present(monkeypatch):
    """Tasks with entities should use search_entity_knowledge."""
    calls = []

    def fake_entity_search(driver, client, question, entity_name=None, limit=None):
        calls.append((question, entity_name, limit))
        return {"query": question, "entity": entity_name, "evidences": [], "claims": {}}

    monkeypatch.setattr(
        "agents.research_executor.search_entity_knowledge", fake_entity_search
    )
    monkeypatch.setattr(
        "agents.research_executor.search_company_knowledge",
        lambda d, c, q, limit=None: {"query": q, "entity": None},
    )

    driver = object()
    client = object()

    plan = {
        "research_tasks": [
            {
                "task_id": "T1",
                "question": "NVIDIA partnerships",
                "entities": ["NVIDIA"],
                "dimensions": ["partnerships"],
            }
        ]
    }

    result = execute_research_plan(driver, client, plan)

    assert len(result["completed_tasks"]) == 1
    assert calls == [("NVIDIA partnerships", "NVIDIA", None)]
    assert result["completed_tasks"][0]["result"]["entity"] == "NVIDIA"


def test_execute_research_plan_uses_standard_retrieval_when_no_entities(monkeypatch):
    """Tasks without entities should use search_company_knowledge."""
    calls = []

    def fake_company_search(driver, client, question, limit=None):
        calls.append(question)
        return {"query": question, "evidences": [], "claims": {}}

    monkeypatch.setattr(
        "agents.research_executor.search_company_knowledge", fake_company_search
    )
    monkeypatch.setattr(
        "agents.research_executor.search_entity_knowledge",
        lambda d, c, q, entity_name=None, limit=None: {"query": q, "entity": entity_name},
    )

    driver = object()
    client = object()

    plan = {
        "research_tasks": [
            {"task_id": "T1", "question": "What is AI?"}
        ]
    }

    result = execute_research_plan(driver, client, plan)

    assert len(result["completed_tasks"]) == 1
    assert calls == ["What is AI?"]
    assert result["completed_tasks"][0]["result"]["query"] == "What is AI?"


def test_execute_research_plan_multiple_entities_parallel(monkeypatch):
    """Multiple entity-aware tasks should run concurrently with separate calls."""
    call_order = []

    def fake_entity_search(driver, client, question, entity_name=None, limit=None):
        call_order.append(entity_name)
        return {
            "query": question,
            "entity": entity_name,
            "evidences": [],
            "claims": {},
        }

    monkeypatch.setattr(
        "agents.research_executor.search_entity_knowledge", fake_entity_search
    )
    monkeypatch.setattr(
        "agents.research_executor.search_company_knowledge",
        lambda d, c, q, limit=None: {"query": q},
    )

    driver = object()
    client = object()

    plan = {
        "research_tasks": [
            {
                "task_id": "T1",
                "question": "NVIDIA partnerships",
                "entities": ["NVIDIA"],
            },
            {
                "task_id": "T2",
                "question": "AMD partnerships",
                "entities": ["AMD"],
            },
            {
                "task_id": "T3",
                "question": "Google Cloud infrastructure",
                "entities": ["Google Cloud"],
            },
        ]
    }

    result = execute_research_plan(driver, client, plan)

    assert len(result["completed_tasks"]) == 3
    task_ids = [t["task_id"] for t in result["completed_tasks"]]
    assert task_ids == ["T1", "T2", "T3"]
    assert set(call_order) == {"NVIDIA", "AMD", "Google Cloud"}


def test_execute_research_plan_entity_task_falls_back_on_error(monkeypatch):
    """If entity retrieval fails, the task should not crash the whole pipeline."""
    call_count = [0]

    def fake_entity_search(driver, client, question, entity_name=None, limit=None):
        call_count[0] += 1
        if call_count[0] == 1:
            raise RuntimeError("Neo4j error")
        return {"query": question, "entity": entity_name, "evidences": [], "claims": {}}

    monkeypatch.setattr(
        "agents.research_executor.search_entity_knowledge", fake_entity_search
    )
    monkeypatch.setattr(
        "agents.research_executor.search_company_knowledge",
        lambda d, c, q, limit=None: {"query": q, "fallback": True},
    )

    driver = object()
    client = object()

    plan = {
        "research_tasks": [
            {
                "task_id": "T1",
                "question": "NVIDIA partnerships",
                "entities": ["NVIDIA"],
            }
        ]
    }

    # Retrieval failures are isolated per task: the failing task is recorded
    # with its error and an empty result, while the rest of the plan still
    # completes (successful results are preserved rather than discarding the
    # whole plan).  The error is never silently dropped -- it is surfaced on
    # the task record.
    result = execute_research_plan(driver, client, plan)

    assert len(result["completed_tasks"]) == 1
    task = result["completed_tasks"][0]
    assert task["task_id"] == "T1"
    assert task["error"] == "Neo4j error"
    assert task["result"]["evidences"] == []
    assert "Neo4j error" in task["result"]["error"]
