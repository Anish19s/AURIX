from agents.research_tools import search_company_knowledge

def execute_research_plan(driver, client, research_plan: dict) -> dict:
    research_tasks=research_plan["research_tasks"]

    result={
        "completed_tasks":[]
    }

    for task in research_tasks:
        retrieval_res=search_company_knowledge(driver,client,task["question"])
        fin={
            "task_id": task["task_id"],
            "question": task["question"],
            "result": retrieval_res
        }
        result["completed_tasks"].append(fin)

    return result