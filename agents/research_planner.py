import json
from ingestion.extraction.llm_client import generate_content_with_failover
def research_planner(client,query:str)->dict:
    prompt=f''' 
        You are a research planning agent.

        -Break the user's broad query into focused,independently researchable tasks.
        -Ensure important dimensions of query are not overlooked.
        -Assign each task a unique ID and priority.
        -Return only valid JSON.

        Each research task must contain:
        -task_id: Unique identifier (T1, T2, etc.)
        -question: A focused research question
        -priority: Integer from 1 to 5

        Return JSON in this exact structure:
        {{
            "research_tasks": [
                {{
                    "task_id": "T1",
                    "question": "Research question here",
                    "priority": 1
                }}
            ]
        }}
        User's query:
        {query}
    
    '''

    response=generate_content_with_failover(
        client,
        prompt,
        config={"response_mime_type": "application/json"}

    )
    if not response.text:
        raise ValueError("Gemini returned an empty research plan.")

    return json.loads(response.text)