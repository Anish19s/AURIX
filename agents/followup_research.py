from agents.web_search import search_web

def conduct_followup_research(driver, client, gap_analysis: dict) -> dict:
    gaps=gap_analysis["gaps"]

    res=[]
    
    for g in gaps:
        try:
            retrieve = search_web(
                g["research_question"],
                max_results=5
            )         
            error = None
        except Exception as e:
            retrieve = {"results": []}
            error = str(e)

        fin = {
            "gap_id": g["gap_id"],
            "task_id": g["task_id"],
            "research_question": g["research_question"],
            "result": retrieve,
            "error": error
        }
        res.append(fin)

    return {
        "final_results":res
    }