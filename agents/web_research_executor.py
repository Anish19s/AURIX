from agents.web_search import search_web


def execute_web_research_plan(research_plan: dict) -> dict:
    completed_tasks = []

    for task in research_plan.get("research_tasks", []):
        try:
            result = search_web(
                task["question"],
                max_results=5,
            )
            error = None
        except Exception as exc:
            result = {"results": []}
            error = str(exc)

        completed_tasks.append({
            "task_id": task["task_id"],
            "question": task["question"],
            "result": result,
            "error": error,
        })

    return {"completed_tasks": completed_tasks}
