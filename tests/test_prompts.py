from ingestion.extractors.prompts import build_entity_prompt


sample_text="Nvidia builds gpus"

prompt=build_entity_prompt(sample_text)

assert sample_text in prompt

assert "{chunk_text}" not in prompt