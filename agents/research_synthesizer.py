from ingestion.extraction.llm_client import generate_content_with_retry


def synthesize_research(client, original_query: str, initial_results: dict, followup_results: dict) -> str:

    prompt=f''' 
    
        You are a research synthesizer.

        Given the orignal query,initial retrievd results and followup results after gap analysis,you need
        to combine the information and generate a comprehensive report answering the orignal query.


        - Ensure every factual claim is supported by the supplied evidence. 
        - No outside knowledge or invented facts
        - Preserve the original evidence IDs in square brackets, exactly as provided.
        - Attach evidence citations to the factual claims they support.
        - If the available evidence is insufficient to answer part of the query, explicitly state that.
        - Organise the report using meaningful headings.
        - Do not repeat the same information unnecessarily.

        orignal query:
        {original_query}

        initial retrieved results:
        {initial_results}

        follow up results:
        {followup_results}
    
    
    '''

    response=generate_content_with_retry(
        client,
        prompt,
    )

    return response.text