import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from agents.research_tools import search_company_knowledge, search_entity_knowledge

logger = logging.getLogger(__name__)

# Bounded concurrency for independent retrieval tasks.  Each task performs its
# own Neo4j queries and (optionally) an LLM rerank, so they are CPU/network
# bound and benefit from parallel execution without redesigning the pipeline.
MAX_RETRIEVAL_WORKERS = 4


def _retrieve_for_task(driver, client, task: dict) -> dict:
    """Retrieve evidence for a single research task.

    Uses entity-aware graph retrieval when the planner identified relevant
    entities for the task, falling back to standard hybrid retrieval
    otherwise.  Every call opens its own Neo4j session inside
    hybrid_retrieve, so parallel workers never share session state.

    Retrieval failures are isolated per task: a failing task is recorded with
    its ``error`` and an empty result so that other tasks' successful graph
    results are preserved instead of discarding the whole plan.
    """
    entities = task.get("entities") or []
    question = task["question"]

    try:
        if entities:
            # Retrieve evidence for every entity in the task. A single entity uses
            # the original single-entity path; multiple entities are passed together
            # so the retriever merges and deduplicates by evidence_id instead of
            # searching only entities[0].
            if len(entities) == 1:
                retrieval_res = search_entity_knowledge(
                    driver, client, question, entity_name=entities[0]
                )
            else:
                retrieval_res = search_entity_knowledge(
                    driver, client, question, entity_names=list(entities)
                )
        else:
            retrieval_res = search_company_knowledge(driver, client, question)

        return {
            "task_id": task["task_id"],
            "question": question,
            "result": retrieval_res,
            "error": None,
        }
    except Exception as exc:
        # Isolate the failure: keep the task in the plan with an empty result
        # and a recorded error, so successful tasks are not lost.
        logger.warning(
            "Retrieval failed for task %s: %s", task.get("task_id"), exc,
            exc_info=True,
        )
        return {
            "task_id": task["task_id"],
            "question": question,
            "result": {"evidences": [], "claims": {}, "error": str(exc)},
            "error": str(exc),
        }


def execute_research_plan(driver, client, research_plan: dict) -> dict:
    research_tasks = research_plan["research_tasks"]

    result = {
        "completed_tasks": []
    }

    if len(research_tasks) <= 1:
        for task in research_tasks:
            result["completed_tasks"].append(_retrieve_for_task(driver, client, task))
        return result

    # Independent tasks can be retrieved concurrently.  Neo4j driver sessions
    # are thread-safe for concurrent reads; each task opens its own session
    # inside hybrid_retrieve / search_entity_knowledge.
    max_workers = min(MAX_RETRIEVAL_WORKERS, len(research_tasks))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_task = {
            executor.submit(_retrieve_for_task, driver, client, task): task
            for task in research_tasks
        }
        for future in as_completed(future_to_task):
            task = future_to_task[future]
            result["completed_tasks"].append(future.result())

    # Keep tasks in planner order so downstream stages see deterministic input.
    result["completed_tasks"].sort(key=lambda t: t["task_id"])
    return result