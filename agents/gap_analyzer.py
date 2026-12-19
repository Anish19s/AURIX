import json
from ingestion.extraction.llm_client import generate_content_with_failover
def analyze_research_gaps(client, original_query: str, research_results: dict) -> dict:
    
    prompt = f'''
        You are a research gap analysis agent.

        Your task is to evaluate the completeness of the research conducted
        for the user's original query.

        The research has been divided into multiple independent tasks.
        Evaluate EACH completed research task independently against its
        corresponding retrieved evidence.

        For every task:
        - Check whether relevant evidence was retrieved.
        - Determine whether the evidence directly answers the task's question.
        - Identify aspects that remain unanswered or are only partially answered.
        - Consider evidence insufficient if it is irrelevant, lacks necessary
        detail, or does not adequately support an answer.
        - Do not identify gaps when the available evidence adequately answers
        the task.
        - Do not invent missing areas merely to produce output.

        If a task has unanswered aspects, create a separate gap for each
        genuinely missing research area.

        Each gap must:
        - Have a unique gap_id (G1, G2, G3, etc.).
        - Include the task_id of the original research task it belongs to.
        - Specify the missing_area.
        - Provide a focused, independently researchable research_question.
        - Have a priority from 1 (highest) to 5 (lowest).

        If all research tasks are adequately answered, return an empty gaps list.

        Return ONLY valid JSON without Markdown code fences, using exactly
        this structure:

        {{
            "gaps": [
                {{
                    "gap_id": "G1",
                    "task_id": "T2",
                    "missing_area": "Financial performance",
                    "research_question": "What is NVIDIA's recent AI-related revenue performance?",
                    "priority": 1
                }}
            ]
        }}

        Original User Query:
        {original_query}

        Completed Research Tasks and Retrieved Evidence:
        {research_results}
    '''


    response = generate_content_with_failover(
        client,
        prompt,
        config={"response_mime_type": "application/json"},
    )
    return json.loads(response.text)