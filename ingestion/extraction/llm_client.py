import re
import os
import time
import logging
import threading
from google import genai
from google.genai import errors

logger = logging.getLogger(__name__)
class GeminiDailyQuotaExceeded(Exception):
    pass
# Free-tier Gemini rate limit: 12 requests per minute
REQUESTS_PER_MINUTE = int(os.getenv("GEMINI_RPM_LIMIT", "12"))
REQUEST_INTERVAL = 60 / REQUESTS_PER_MINUTE

_last_request_time = 0.0
_request_lock = threading.Lock()


def wait_for_rate_limit():
    global _last_request_time

    with _request_lock:
        now = time.monotonic()
        elapsed = now - _last_request_time

        if elapsed < REQUEST_INTERVAL:
            time.sleep(REQUEST_INTERVAL - elapsed)

        _last_request_time = time.monotonic()
def create_gemini_client():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError("GEMINI_API_KEY is not set")

    return genai.Client(api_key=api_key)


def generate_content_with_retry(client, prompt: str, config=None):
    max_attempts = 3

    for attempt in range(max_attempts):
        try:
            wait_for_rate_limit()

            return client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config=config
            )

        except (errors.ServerError, errors.APIError) as exc:
            status_code = getattr(exc, "code", None)

            if status_code not in (429, 500, 502, 503, 504):
                raise

            if attempt == max_attempts - 1:
                logger.exception("Gemini generation failed after retries")
                raise

            delay = 2 ** (attempt + 1)
            if status_code == 429:
                error_message = str(exc)

            # Daily quota exhaustion cannot be fixed by short retries.
                if "PerDay" in error_message or "per day" in error_message.lower():
                    logger.error("Gemini daily quota exhausted.")
                    raise GeminiDailyQuotaExceeded(error_message) from exc

                retry_match = re.search(
                    r"Please retry in ([\d.]+)s",
                    error_message
                )

                if retry_match:
                    delay = float(retry_match.group(1))
                else:
                    delay = 60
            logger.warning(
                "Gemini returned HTTP %s. Retrying in %s seconds (attempt %s/%s).",
                status_code, delay, attempt + 1, max_attempts
            )
            time.sleep(delay)


def generate_text(client, prompt: str) -> str:
    response = generate_content_with_retry(client, prompt)

    if not response.text:
        raise ValueError("Gemini returned an empty response.")

    return response.text
