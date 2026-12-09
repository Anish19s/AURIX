import json
from ingestion.extraction.llm_client import generate_content_with_retry

def analyze_research_gaps(client, original_query: str, research_results: dict) -> dict:
    prompt=f''' 
        You are a research gap agent.
    
        Analyse the orignal_query and research_results,and check if any aspects of the the query is not answered
        in research_results.

        - Only identify genuinely unanswered or inadequately researched aspects.
        - Do not invent gaps simply to produce output.
        - Assign priority from 1 (highest) to 5 (lowest).
        - If the research is sufficient, return an empty gaps list.
        - Return only valid JSON without Markdown code fences.
        
        Fetch the unanswered aspects and return a dictionary in this format:
            {{
                "gaps": [
                    {{
                        "gap_id": "G1",
                        "missing_area": "Financial performance",
                        "research_question": "What is NVIDIA's recent AI-related revenue performance?",
                        "priority": 1
                    }}
                ]
            }}
    
        Query:
        {original_query}

        Research Results:
        {research_results}
    '''

    response=generate_content_with_retry(
        client,
        prompt,
    )
    return json.loads(response.text)