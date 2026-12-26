import logging
import os
import time

from tavily import TavilyClient

logger = logging.getLogger(__name__)

# Bounded retry policy for transient Tavily failures (timeouts, rate limits,
# 5xx API errors).  Permanent failures (missing API key, malformed request)
# are not retried.
MAX_RETRIES = 3
BACKOFF_BASE_SECONDS = 0.75

# Default search depth: "advanced" returns higher-quality, more relevant
# results than "basic" at the cost of a slightly larger credit spend.
DEFAULT_SEARCH_DEPTH = "advanced"

# Request the full page content (raw_content) alongside the snippet so that
# evidence completeness is not limited to a search snippet when the full
# available content can be retrieved.
DEFAULT_INCLUDE_RAW_CONTENT = True



def _is_transient_error(exc: Exception) -> bool:
    text = str(exc).lower()
    permanent_markers = (
        "api key", "unauthorized", "forbidden", "invalid", "quota",
        "payment", "bad request", "not found", "401", "403", "429",
    )
    # Rate limits are transient, but quota exhaustion is permanent; distinguish
    # by common wording.
    if "quota" in text:
        return False
    if any(m in text for m in ("timeout", "timed out", "connection", "500", "502", "503", "504", "rate limit", "too many requests", "429")):
        return True
    if any(m in text for m in permanent_markers):
        return False
    return True


def search_web(
    query: str,
    max_results: int = 5,
    include_domains: list[str] | None = None,
    search_depth: str = DEFAULT_SEARCH_DEPTH,
    include_raw_content: bool = DEFAULT_INCLUDE_RAW_CONTENT,
    timeout: int = 20,
) -> dict:
    """Search the web via Tavily with bounded retries and robust error handling.

    Returns a dict with:
      - ``results``: list of normalized result dicts (title, url, content,
        score, raw_content when available).
      - ``error``: None on success, otherwise a short description of the
        failure (transient errors are retried up to ``MAX_RETRIES`` before
        being reported here rather than raised).

    Raises ``ValueError`` only when the Tavily API key is missing, since that
    is a configuration problem no amount of retrying can fix.
    """
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        raise ValueError("api key missing")

    client = TavilyClient(api_key=api_key)

    search_args = {
        "query": query,
        "search_depth": search_depth,
        "max_results": max_results,
        "timeout": timeout,
        "include_raw_content": include_raw_content,
    }
    if include_domains:
        search_args["include_domains"] = include_domains

    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.search(**search_args)
        except Exception as exc:  # noqa: BLE001 - Tavily surfaces many error types
            last_error = exc
            # Retry only transient failures; permanent client/auth/quota errors
            # are not retried.
            if not _is_transient_error(exc):
                logger.error(
                    "web_search permanent failure for query %r: %s", query, exc
                )
                return {"results": [], "error": f"search provider error: {exc}"}
            if attempt < MAX_RETRIES:
                sleep_for = BACKOFF_BASE_SECONDS * (2 ** (attempt - 1))
                logger.warning(
                    "web_search attempt %d/%d failed for query %r: %s; retrying in %.2fs",
                    attempt,
                    MAX_RETRIES,
                    query,
                    exc,
                    sleep_for,
                )
                time.sleep(sleep_for)
            continue

        # Successful HTTP response: normalize the payload.  Defend against
        # malformed responses (missing "results", non-list results, non-dict
        # items) so a single bad payload never crashes the pipeline.
        results = _normalize_results(response)
        return {"results": results, "error": None}

    # Exhausted retries: report the failure rather than raising, so the
    # caller can record a partial failure and continue with whatever graph
    # evidence was already retrieved.
    logger.error(
        "web_search failed after %d attempts for query %r: %s",
        MAX_RETRIES,
        query,
        last_error,
    )
    return {"results": [], "error": f"search provider unavailable after {MAX_RETRIES} attempts: {last_error}"}


def _normalize_results(response: dict) -> list[dict]:
    """Normalize a Tavily response into a list of result dicts.

    Malformed or missing payloads yield an empty list rather than an
    exception.
    """
    if not isinstance(response, dict):
        logger.warning("web_search received a non-dict response; treating as empty")
        return []

    raw_results = response.get("results")
    if not isinstance(raw_results, list):
        return []

    results = []
    for item in raw_results:
        if not isinstance(item, dict):
            continue
        title = item.get("title")
        url = item.get("url")
        content = item.get("content")
        score = item.get("score")
        raw_content = item.get("raw_content")

        # A result without any usable content cannot support evidence.
        if not content and not raw_content:
            continue

        results.append(
            {
                "title": title,
                "url": url,
                "content": content or "",
                "raw_content": raw_content or "",
                "score": score,
            }
        )
    return results
