from agents.research_tools import search_company_knowledge

def conduct_followup_research(driver, client, gap_analysis: dict) -> dict:
    gaps=gap_analysis["gaps"]

    res=[]

    for g in gaps:
        retrieve=search_company_knowledge(driver,client,g["research_question"])
        fin={
            "gap_id":g["gap_id"],
            "research_question": g["research_question"],
            "result":retrieve
        }
        res.append(fin)


    return {
        "final_results":res
    }