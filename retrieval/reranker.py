import json 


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
                -Return a score for every evidence_id provided.
                -Do not invent or modify evidence IDs.
                -Return valid JSON only, without Markdown code fences.
                Return JSON in this format:
                {{
                    "results": [
                        {{"evidence_id": "E1", "score": 9}},
                        {{"evidence_id": "E2", "score": 4}}
                    ]
                }}
                """
        response=client.models.generate_content(model="gemini-2.5-flash",contents=prompt)

        ranked_results = json.loads(response.text)

        fin={}
        for r in ranked_results["results"]:
            fin[r["evidence_id"]]=r["score"]
              
        for e in evidences:
            e["rerank_score"] = fin.get(e["evidence_id"], 0)

        evidences.sort(
            key=lambda x: x["rerank_score"],
            reverse=True
        )

        return evidences[:limit]