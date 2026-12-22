from concurrent.futures import ThreadPoolExecutor, as_completed

from agents.web_search import search_web

# Tavily follow-up searches are independent I/O calls; parallelise them with
# bounded concurrency so multiple gap investigations don't add linearly.
MAX_FOLLOWUP_WORKERS = 4


def _search_one_gap(gap: dict) -> dict:
    try:
        retrieve = search_web(
            gap["research_question"],
            max_results=5
        )
        error = None
    except Exception as e:
        retrieve = {"results": []}
        error = str(e)

    return {
        "gap_id": gap["gap_id"],
        "task_id": gap["task_id"],
        "research_question": gap["research_question"],
        "result": retrieve,
        "error": error
    }


def conduct_followup_research(driver, client, gap_analysis: dict) -> dict:
    gaps = gap_analysis["gaps"]

    if len(gaps) <= 1:
        res = [_search_one_gap(g) for g in gaps]
        return {"final_results": res}

    max_workers = min(MAX_FOLLOWUP_WORKERS, len(gaps))
    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_gap = {
            executor.submit(_search_one_gap, gap): gap
            for gap in gaps
        }
        for future in as_completed(future_to_gap):
            results.append(future.result())

    # Keep gap order deterministic for downstream stages.
    results.sort(key=lambda r: r["gap_id"])
    return {
        "final_results": results
    }