from ingestion.pipelines.pdf_ingestion import ingest_pdf
from ingestion.extraction.llm_client import create_gemini_client
from ingestion.pipelines.chunk_extraction import extract_ingested_document
from ingestion.neo4j_client import create_neo4j_driver, verify_neo4j_connection
from ingestion.persistence.document_persistence import persist_document


PDF_PATH = "datasets/raw/NVDA-F3Q27-Quarterly-Presentation.pdf"

DOCUMENT_ID = (
    "7688f8881a6226dce3212253076e7feb8"
    "cd63ed952f9aeea8e9a77c6bc939261"
)

SOURCE_URL = (
    "https://investor.nvidia.com/files/doc_financials/"
    "2027/Q327/NVDA-F3Q27-Quarterly-Presentation.pdf"
)


def main():
    print("1. Ingesting PDF...")

    document = ingest_pdf(
        PDF_PATH,
        document_id=DOCUMENT_ID
    )

    document["document_id"] = DOCUMENT_ID
    document["source_url"] = SOURCE_URL

    document["chunks"] = [
        chunk for chunk in document["chunks"]
        if chunk["page_number"] in {3, 4, 9, 11}
    ]

    print(f"Chunks selected: {len(document['chunks'])}")

    print("\n2. Extracting document data...")

    client = create_gemini_client()

    extracted_document = extract_ingested_document(
        client,
        document
    )

    print("\n3. Connecting to Neo4j...")

    driver = create_neo4j_driver()

    try:
        verify_neo4j_connection(driver)

        print("\n4. Persisting document...")

        results = persist_document(
            driver,
            extracted_document
        )
        print("\nRunning persistence a second time with identical extracted data...")
        persist_document(driver, extracted_document)
        print("Second persistence completed.")

        print("\nPERSISTENCE RESULTS:")
        for key, value in results.items():
            print(f"{key}: {value}")

        print("\n5. Verifying graph counts...")

        with driver.session() as session:
            result = session.run("""
                MATCH (n)
                RETURN labels(n) AS labels, count(n) AS total
                ORDER BY labels
            """)

            for record in result:
                print(record.data())

        print("\nREAL DOCUMENT PERSISTENCE TEST COMPLETED")

    finally:
        driver.close()


if __name__ == "__main__":
    main()
