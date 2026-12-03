from ingestion.extraction.llm_client import create_gemini_client

client = create_gemini_client()

for model in client.models.list():
    print(model.name)
