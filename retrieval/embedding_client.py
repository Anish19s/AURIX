from google.genai import types

def generate_embedding(client, text: str,task_type:str="RETRIEVAL_DOCUMENT") -> list:
     
    config=types.EmbedContentConfig(
        output_dimensionality=768,
        task_type=task_type
    )
    fin=client.models.embed_content(
        model="gemini-embedding-001",
        contents=text,
        config=config
    )
    return fin.embeddings[0].values