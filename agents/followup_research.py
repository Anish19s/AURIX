from agents.web_search import search_web

def get_relevant_domains(question: str) -> list[str]:
    question = question.lower()

    if any(word in question for word in ["competition", "competitor", "rival", "market share"]):
        return [
            "nvidia.com",
            "amd.com",
            "intel.com",
            "cloud.google.com",
            "microsoft.com",
            "broadcom.com"
        ]

    if any(word in question for word in ["financial", "revenue", "earnings", "profit"]):
        return [
            "investor.nvidia.com",
            "ir.amd.com",
            "intc.com",
            "abc.xyz",
            "microsoft.com"
        ]

    if any(word in question for word in ["partnership", "collaboration", "alliance"]):
        return [
            "nvidia.com",
            "amd.com",
            "microsoft.com",
            "cloud.google.com"
        ]

    return [
        "nvidia.com",
        "amd.com",
        "intel.com",
        "cloud.google.com",
        "microsoft.com",
        "broadcom.com"
    ]
def conduct_followup_research(driver, client, gap_analysis: dict) -> dict:
    gaps=gap_analysis["gaps"]

    res=[]
    
    for g in gaps:
        try:
            domains = get_relevant_domains(g["research_question"])

            retrieve = search_web(
                g["research_question"],
                max_results=5,
                include_domains=domains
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