from agents.followup_research import conduct_followup_research
from agents.gap_analyzer import analyze_research_gaps
from agents.research_executor import execute_research_plan
from agents.research_planner import research_planner
from agents.research_synthesizer import synthesize_research

def run_research_workflow(driver, client, query: str) -> dict:
    research_plan=research_planner(client,query)

    retrieval_res=execute_research_plan(driver,client,research_plan)

    analyse_gaps=analyze_research_gaps(client,query,retrieval_res)

    if analyse_gaps["gaps"]:
        research_again = conduct_followup_research(driver, client, analyse_gaps)
    else:
        research_again = {"final_results": []}

    final_report=synthesize_research(client,query,retrieval_res,research_again)


    return {
        "query": query,
        "research_plan": research_plan,
        "initial_results": retrieval_res,
        "gap_analysis": analyse_gaps,
        "followup_results": research_again,
        "final_report": final_report
    }