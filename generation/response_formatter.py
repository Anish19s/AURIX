def format_response(answer: str, citations: list) -> dict:
        return {
            "answer":answer,
            "citations":citations
        }