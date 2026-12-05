import re

def extract_keywords(query: str) -> list:
    stop_words = {"how", "is", "the", "and", "of", "its", "in", "a", "if","what", "are", "with", "relationship", "doing", "to"}

    words = re.findall(r"\b[a-z0-9]+\b", query.lower())

    return [word for word in words if word not in stop_words]