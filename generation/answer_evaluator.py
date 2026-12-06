import json

def evaluate_answer(client, query: str, context: dict, answer: str) -> dict:
        prompt = f"""
            You are an independent evaluator for AURIX, an evidence-grounded company intelligence system.

            Evaluate the generated answer using ONLY the supplied query and evidence.

            USER QUERY:
            {query}

            AVAILABLE EVIDENCE:
            {context["evidences"]}

            GENERATED ANSWER:
            {answer}

            Evaluate the answer on these three dimensions:

            1. RELEVANCE (1-5):
            Does the answer directly address the user's query?

            2. GROUNDEDNESS (1-5):
            Are all factual claims in the answer supported by the available evidence?
            Penalize invented facts, unsupported figures, dates, and relationships.

            3. COMPLETENESS (1-5):
            Does the answer cover the important information available in the evidence
            that is relevant to the query?

            SCORING:
            1 = Very poor
            2 = Poor
            3 = Adequate
            4 = Good
            5 = Excellent

            Return ONLY valid JSON in this exact structure:
            {{
                "relevance": 1,
                "groundedness": 1,
                "completeness": 1,
                "explanation": "Brief explanation of the scores."
            }}

            All three scores must be integers between 1 and 5.
            Do not use external knowledge.
        """

        response=client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt
        )        
                
        return json.loads(response.text)