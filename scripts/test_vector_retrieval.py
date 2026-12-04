
import os

from dotenv import load_dotenv
from google import genai

from ingestion.neo4j_client import create_neo4j_driver
from retrieval.embedding_client import generate_embedding
from retrieval.vector_retriever import retrieve_similar_evidence


load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
driver = create_neo4j_driver()

query = "How is NVIDIA expanding its AI infrastructure and computing capacity?"

try:
    query_embedding = generate_embedding(
        client,
        query,
        task_type="RETRIEVAL_QUERY"
    )

    with driver.session() as session:
        results = session.execute_read(
            retrieve_similar_evidence,
            query_embedding,
            5
        )

    print(f"\nQuery: {query}")
    print(f"Results found: {len(results)}")

    for i, result in enumerate(results, start=1):
        print(f"\n--- Result {i} ---")
        print(f"Evidence ID: {result['evidence_id']}")
        print(f"Similarity: {result['score']:.4f}")
        print(f"Evidence: {result['text']}")

finally:
    driver.close()
