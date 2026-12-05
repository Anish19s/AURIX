
from retrieval.hybrid_retriever import hybrid_retrieve
from ingestion.neo4j_client import create_neo4j_driver
from ingestion.extraction.llm_client import create_gemini_client
from tests.evaluation_queries import EVALUATION_QUERIES


def main():
    driver = create_neo4j_driver()
    client = create_gemini_client()

    try:
        for item in EVALUATION_QUERIES:
            query = item["query"]
            entity_name = item["entity_name"]

            print("\n" + "=" * 80)
            print(f"QUERY: {query}")
            print("=" * 80)

            result = hybrid_retrieve(
                driver,
                client,
                query=query,
                entity_name=entity_name,
                limit=5
            )

            print("\nRERANKED EVIDENCE:")

            for evidence in result["evidences"]:
                context = evidence.get("expanded_context", {})
                sources = context.get("sources", [])

                print({
                    "evidence_id": evidence.get("evidence_id"),
                    "rerank_score": evidence.get("rerank_score"),
                    "vector_score": evidence.get("score"),
                    "text": evidence.get("text"),
                    "sources": sources
                })

            print("\nCLAIM COUNT:", len(result["claims"]))

    finally:
        driver.close()


if __name__ == "__main__":
    main()
