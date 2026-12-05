def rerank_evidence(client, query: str, evidences: list, limit: int = 5) -> list:
        prompt = f"""
                You are a relevance ranking system.

                User query:
                {query}

                Evidence passages:
                {evidences}

                For each evidence passage:
                - Evaluate its relevance to the query.
                - Assign an integer score from 0 to 10.
                - 0 means completely irrelevant.
                - 10 means directly and strongly relevant.

                Return JSON in this format:
                {{
                    "results": [
                        {{"evidence_id": "E1", "score": 9}},
                        {{"evidence_id": "E2", "score": 4}}
                    ]
                }}
                """
        response=client.models.generate_content(models="gemini-2.5-flash",contents=prompt)

        return response.text