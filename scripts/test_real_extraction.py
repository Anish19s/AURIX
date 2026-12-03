
from ingestion.pipelines.pdf_ingestion import ingest_pdf
from ingestion.extraction.llm_client import create_gemini_client
from ingestion.pipelines.chunk_extraction import extract_ingested_document

doc_id = "7688f8881a6226dce3212253076e7feb8cd63ed952f9aeea8e9a77c6bc939261"

doc = ingest_pdf(
    "datasets/raw/NVDA-F3Q27-Quarterly-Presentation.pdf",
    document_id=doc_id
)

doc["document_id"] = doc_id
doc["source_url"] = (
    "https://investor.nvidia.com/files/doc_financials/"
    "2027/Q327/NVDA-F3Q27-Quarterly-Presentation.pdf"
)

doc["chunks"] = [
    chunk for chunk in doc["chunks"]
    if chunk["page_number"] in {3, 4, 9, 11}
]
client = create_gemini_client()
result = extract_ingested_document(client, doc)

extraction = result["extraction"]

print("Chunks processed:", len(extraction["results"]))
print("Errors:", len(extraction["errors"]))
# print("\nERROR DETAILS:")
# for error in extraction["errors"]:
#     print(error)
for i, chunk in enumerate(extraction["results"], 1):
    print(f"\nCHUNK {i}")
    print("Entities:", len(chunk["entities"]))
    print("Relationships:", len(chunk["relationships"]))
    print("Claims:", len(chunk["claims"]))
import json

print("\nFULL EXTRACTION:")
print(json.dumps(extraction["results"], indent=2))