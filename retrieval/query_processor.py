def extract_keywords(query: str) -> list:
    stop_words = {"how", "is", "the", "and", "of", "its", "in", "a", "if"}

    query=query.lower().split()
    fin=[]

    for q in query: 
        if q not in stop_words:
            fin.append(q)

    return fin