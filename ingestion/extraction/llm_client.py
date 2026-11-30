import os
from google import genai

def create_gemini_client():
    api_key=os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError("API_KEY is not set")

    client=genai.Client(api_key=api_key)

    return client

def generate_text(client, prompt: str) -> str:
    response = client.models.generate_content(
        model="gemini-3.5-flash",
        contents=prompt
    )

    return response.text