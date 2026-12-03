from ingestion.extraction.llm_client import create_gemini_client
from ingestion.extraction.llm_client import generate_text

client = create_gemini_client()

response = generate_text(client, "Reply with exactly: AURIX OK")

print("Gemini response:", response)
