
import os
import time
import logging

from google import genai
from google.genai import errors

logger = logging.getLogger(__name__)


def create_gemini_client():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError("GEMINI_API_KEY is not set")

    return genai.Client(api_key=api_key)


def generate_content_with_retry(client, prompt: str, config=None):
    max_attempts = 3

    for attempt in range(max_attempts):
        try:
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
