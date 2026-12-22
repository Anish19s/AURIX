from concurrent.futures import ThreadPoolExecutor, as_completed

from agents.research_tools import search_company_knowledge

# Bounded concurrency for independent retrieval tasks.  Each task performs its
# own Neo4j queries and (optionally) an LLM rerank, so they are CPU/network
# bound and benefit from parallel execution without redesigning the pipeline.
MAX_RETRIEVAL_WORKERS = 4


def execute_research_plan(driver, client, research_plan: dict) -> dict:
    research_tasks = research_plan["research_tasks"]

    result = {
        "completed_tasks": []
    }

    if len(research_tasks) <= 1:
        for task in research_tasks:
            retrieval_res = search_company_knowledge(driver, client, task["question"])
            fin = {
                "task_id": task["task_id"],
                "question": task["question"],
                "result": retrieval_res
            }
            result["completed_tasks"].append(fin)
        return result

    # Independent tasks can be retrieved concurrently.  Neo4j driver sessions
    # are thread-safe for concurrent reads; each task opens its own session
    # inside hybrid_retrieve / search_company_knowledge.
    max_workers = min(MAX_RETRIEVAL_WORKERS, len(research_tasks))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_task = {
            executor.submit(
                search_company_knowledge, driver, client, task["question"]
            ): task
            for task in research_tasks
        }
        for future in as_completed(future_to_task):
            task = future_to_task[future]
            retrieval_res = future.result()
            fin = {
                "task_id": task["task_id"],
                "question": task["question"],
                "result": retrieval_res
            }
            result["completed_tasks"].append(fin)

    # Keep tasks in planner order so downstream stages see deterministic input.
    result["completed_tasks"].sort(key=lambda t: t["task_id"])
    return result