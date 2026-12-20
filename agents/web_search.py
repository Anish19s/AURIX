import os
from tavily import TavilyClient
def search_web(query: str, max_results: int = 5,include_domains: list[str] | None = None) -> dict:
    api_key=os.getenv("TAVILY_API_KEY")

    if not api_key:
        raise ValueError("api key missing")

    client=TavilyClient(api_key=api_key)
    search_args = {
        "query": query,
        "search_depth": "basic",
        "max_results": max_results,
        "timeout": 20
    }

    if include_domains:
        search_args["include_domains"] = include_domains

    response = client.search(**search_args)
    results=[]

    for item in response.get("results",[]):
        title=item.get("title")
        url=item.get("url")
        content=item.get("content")
        score=item.get("score")

        fin={
            "title":title,
            "url":url,
            "content":content,
            "score":score
        }
        results.append(fin)

    return {
        "results":results
    }