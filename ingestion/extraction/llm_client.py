import re
import os
import time
import logging
import threading
from google import genai
from google.genai import errors, types
import random
logger = logging.getLogger(__name__)


class GeminiDailyQuotaExceeded(Exception):
    pass


# Model and rate limit are configurable via env vars.
# Set GEMINI_RPM_LIMIT to the RPM shown in AI Studio for your chosen model.
DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash-lite")
REQUESTS_PER_MINUTE = int(os.getenv("GEMINI_RPM_LIMIT", "12"))

# JSON output, deterministic, no "thinking" (faster, fewer tokens)
JSON_CONFIG = types.GenerateContentConfig(
    response_mime_type="application/json",
    temperature=0,
)

class RateLimiter:
    """Thread-safe limiter: at most `rpm` requests per minute."""

    def __init__(self, rpm: int):
        self.interval = 60 / rpm
        self.lock = threading.Lock()
        self.last = 0.0

    def wait(self):
        with self.lock:
            delay = self.last + self.interval - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self.last = time.monotonic()


# One limiter per model, since free-tier quotas are tracked per model
_limiters = {}
_limiters_lock = threading.Lock()


def get_limiter(model: str) -> RateLimiter:
    with _limiters_lock:
        if model not in _limiters:
            _limiters[model] = RateLimiter(REQUESTS_PER_MINUTE)
        return _limiters[model]


def create_gemini_client():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError("GEMINI_API_KEY is not set")

    return genai.Client(api_key=api_key)
def generate_content_with_retry(client, prompt: str, config=None, model=None):
    model = model or DEFAULT_MODEL
    max_attempts = 4

    for attempt in range(max_attempts):
        try:
            get_limiter(model).wait()

            return client.models.generate_content(
                model=model,
                contents=prompt,
                config=config
            )

        except (errors.ServerError, errors.APIError) as exc:
            status_code = getattr(exc, "code", None)

            if status_code not in (429, 500, 502, 503, 504):
                raise

            if status_code == 429:
                error_message = str(exc)

                if "PerDay" in error_message or "per day" in error_message.lower():
                    logger.error("Gemini daily quota exhausted.")
                    raise GeminiDailyQuotaExceeded(error_message) from exc

                retry_match = re.search(
                    r"Please retry in ([\d.]+)s",
                    error_message
                )

                delay = float(retry_match.group(1)) if retry_match else 60

            else:
                # Longer recovery window for temporary server overload.
                base_delay = min(10 * (2 ** attempt), 60)
                delay = base_delay + random.uniform(0, base_delay * 0.25)

            if attempt == max_attempts - 1:
                logger.exception(
                    "Gemini generation failed after %s attempts",
                    max_attempts
                )
                raise

            logger.warning(
                "Gemini HTTP %s. Retrying in %.1f seconds "
                "(attempt %s/%s).",
                status_code, delay, attempt + 1, max_attempts
            )
            time.sleep(delay)
def generate_text(client, prompt: str, config=None, model=None) -> str:
    response = generate_content_with_retry(client, prompt, config, model)

    if not response.text:
        raise ValueError("Gemini returned an empty response.")

    return response.text