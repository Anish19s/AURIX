from retrieval.embedding_pipeline import embed_all_evidence
from google import genai
from dotenv import load_dotenv
from ingestion.neo4j_client import create_neo4j_driver
import os

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

driver=create_neo4j_driver()
fin=embed_all_evidence(driver,client)

print(fin)
driver.close()