
from retrieval.hybrid_retriever import hybrid_retrieve
from ingestion.neo4j_client import create_neo4j_driver
from ingestion.extraction.llm_client import create_gemini_client


def main():
    driver = create_neo4j_driver()
    client = create_gemini_client()

    try:
        result = hybrid_retrieve(
            driver,
            client,
            query="How is NVIDIA expanding its AI infrastructure and computing capacity?",
            entity_name="NVIDIA",
            limit=5
        )

        print("\nQUERY:")
        print(result["query"])

        print("\nRERANKED EVIDENCE:")
        for evidence in result["evidences"]:
            print({
                "evidence_id": evidence["evidence_id"],
                "rerank_score": evidence.get("rerank_score"),
                "vector_score": evidence.get("score"),
                "text": evidence.get("text"),
                "claims": evidence.get("expanded_context", {}).get("claims", []),
                "sources": evidence.get("expanded_context", {}).get("sources", [])
            })

        print("\nRETRIEVED CLAIMS:")
        for claim in result["claims"].values():
            print(claim)

    finally:
        driver.close()


if __name__ == "__main__":
    main()
