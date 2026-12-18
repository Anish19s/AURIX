import re
import os
import time
import logging
import threading
import requests
from google import genai
from google.genai import errors, types
import random
logger = logging.getLogger(__name__)


class GeminiDailyQuotaExceeded(Exception):
    pass


# Model and rate limit are configurable via env vars.
# Set GEMINI_RPM_LIMIT to the RPM shown in AI Studio for your chosen model.
DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
REQUESTS_PER_MINUTE = int(os.getenv("GEMINI_RPM_LIMIT", "12"))
MAX_RETRY_ATTEMPTS = int(os.getenv("GEMINI_MAX_RETRIES", "4"))
CIRCUIT_PAUSE_SECONDS = int(os.getenv("GEMINI_CIRCUIT_PAUSE_SECONDS", "30"))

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
# Optional Groq fallback (free tier) used only when Gemini daily quota is
# exhausted. Fully transparent: the Gemini path is unchanged. Set GROQ_API_KEY
# and optionally GROQ_MODEL (default llama-3.3-70b-versatile) in .env.
_groq_api_key = os.getenv("GROQ_API_KEY")
_groq_model = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")
_groq_base_url = "https://api.groq.com/openai/v1"
_groq_max_retry_attempts = int(os.getenv("GROQ_MAX_RETRIES", "6"))

# Once Gemini's daily quota is exhausted for this process, skip straight to
# Groq so we don't burn retries on Gemini before falling back.
_gemini_exhausted = False

# Groq is now a first-class fallback with its own throttle/cooldown so parallel
# workers do not hammer its OTPM limit. Gemini keeps a short cooldown for
# transient (non-per-day) failures so they are retried without going stale.
_groq_rpm = int(os.getenv("GROQ_RPM_LIMIT", "60"))
_groq_limiter = RateLimiter(_groq_rpm)
_groq_cooldown_until = 0.0
_groq_cooldown_lock = threading.Lock()
_gemini_cooldown_until = 0.0
_gemini_cooldown_lock = threading.Lock()


def _groq_available() -> bool:
    return bool(_groq_api_key) and time.monotonic() >= _groq_cooldown_until


def _gemini_available() -> bool:
    return (not _gemini_exhausted) and time.monotonic() >= _gemini_cooldown_until


def _set_groq_cooldown(seconds: float):
    global _groq_cooldown_until
    with _groq_cooldown_lock:
        _groq_cooldown_until = max(_groq_cooldown_until, time.monotonic() + seconds)


def _set_gemini_cooldown(seconds: float):
    global _gemini_cooldown_until
    with _gemini_cooldown_lock:
        _gemini_cooldown_until = max(_gemini_cooldown_until, time.monotonic() + seconds)


def _is_daily_quota_error(exc: Exception) -> bool:
    msg = str(exc).lower().replace("_", " ")
    return any(
        token in msg
        for token in ("per day", "perday", "quota exceeded", "resource exhausted", "limit exceeded")
    )


def _groq_generate(prompt: str, config=None, model: str | None = None) -> str:
    """Minimal OpenAI-compatible chat completion via requests (no new deps)."""
    model = model or _groq_model
    if not _groq_api_key:
        raise GeminiDailyQuotaExceeded("GROQ_API_KEY is not set")
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    _groq_limiter.wait()
    for attempt in range(_groq_max_retry_attempts):
        try:
            _wait_for_circuit()
            resp = requests.post(
                f"{_groq_base_url}/chat/completions",
                headers={"Authorization": f"Bearer {_groq_api_key}"},
                json=payload,
                timeout=120,
            )
            if resp.status_code == 429:
                # Back off this provider (not the other one) so parallel
                # workers stop hitting it instead of piling on more 429s.
                _set_groq_cooldown(min(30, 10 * (2 ** attempt)))
                raise GeminiDailyQuotaExceeded("Groq rate-limited (429)")
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
        except GeminiDailyQuotaExceeded:
            raise
        except Exception:
            if attempt == _groq_max_retry_attempts - 1:
                raise
            time.sleep(min(10 * (2 ** attempt), 60))
    raise RuntimeError("Groq generation failed")


def generate_content_with_retry(client, prompt: str, config=None, model=None):
    model = model or DEFAULT_MODEL
    max_attempts = MAX_RETRY_ATTEMPTS

    for attempt in range(max_attempts):
        try:
            _wait_for_circuit()
            get_limiter(model).wait()

            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=config
            )
            _close_circuit()
            return response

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
                    r"(?:Please retry in |retry-delay[^\d]*)([\d.]+)s",
                    error_message,
                    re.IGNORECASE,
                )
                delay = float(retry_match.group(1)) if retry_match else 60
            else:
                _open_circuit(status_code)
                base_delay = min(10 * (2 ** attempt), 60)
                delay = base_delay + random.uniform(0, base_delay * 0.25)

            if attempt == max_attempts - 1:
                logger.exception(
                    "Gemini generation failed after %s attempts (transient).",
                    max_attempts
                )
                raise GeminiDailyQuotaExceeded(
                    f"Gemini transient failure after {max_attempts} attempts"
                ) from exc

            logger.warning(
                "Gemini HTTP %s. Retrying in %.1f seconds "
                "(attempt %s/%s).",
                status_code, delay, attempt + 1, max_attempts
            )
            time.sleep(delay)
def generate_text(client, prompt: str, config=None, model=None) -> str:
    """Extract text with Gemini primary and Groq fallback.

    Provider choice is state-aware: we never sleep-retry a rate-limited provider
    while the other one is still usable. We only sleep (with jitter) when both
    are genuinely unavailable, so a single 429 cannot stall an entire document.
    """
    global _gemini_exhausted
    max_cycles = 20
    for cycle in range(max_cycles):
        if _gemini_available():
            try:
                response = generate_content_with_retry(client, prompt, config, model)
                response_text = response.text
                if response_text:
                    return response_text
            except GeminiDailyQuotaExceeded as exc:
                if _is_daily_quota_error(exc):
                    _gemini_exhausted = True
                else:
                    # Transient Gemini failure: brief cooldown, keep retryable.
                    _set_gemini_cooldown(15)

        if _groq_available():
            try:
                response_text = _groq_generate(prompt, config, model)
                if response_text:
                    return response_text
            except GeminiDailyQuotaExceeded:
                # Groq set a cooldown on 429; fall through and try Gemini.
                pass

        if cycle < max_cycles - 1:
            delay = min(30 * (2 ** min(cycle, 4)), 120) + random.uniform(0, 15)
            # Do not sleep longer than the shortest active provider cooldown,
            # so we recover as soon as a provider is usable again.
            now = time.monotonic()
            cooldowns = []
            if not _gemini_exhausted:
                cooldowns.append(max(0.0, _gemini_cooldown_until - now))
            if _groq_api_key:
                cooldowns.append(max(0.0, _groq_cooldown_until - now))
            if cooldowns:
                delay = min(delay, min(cooldowns) + random.uniform(0, 2))
            logger.warning(
                "Both providers unavailable; sleeping %.1fs before retry "
                "(cycle %s/%s).",
                delay, cycle + 1, max_cycles,
            )
            time.sleep(delay)
            continue

        raise GeminiDailyQuotaExceeded("Both providers exhausted after all retry cycles")

    raise GeminiDailyQuotaExceeded("Both providers exhausted after all retry cycles")


_circuit_lock = threading.Lock()
_circuit_open_until = 0.0
_circuit_failures = 0


def _wait_for_circuit():
    global _circuit_open_until
    while True:
        with _circuit_lock:
            remaining = _circuit_open_until - time.monotonic()
        if remaining <= 0:
            return
        time.sleep(min(remaining, 1.0))


def _open_circuit(status_code: int):
    global _circuit_open_until, _circuit_failures
    with _circuit_lock:
        _circuit_failures += 1
        pause = CIRCUIT_PAUSE_SECONDS * (1 + min(_circuit_failures - 1, 3))
        pause = pause + random.uniform(0, pause * 0.25)
        _circuit_open_until = max(
            _circuit_open_until,
            time.monotonic() + pause
        )
        logger.warning(
            "Gemini circuit paused for %.1f seconds after HTTP %s.",
            pause,
            status_code,
        )


def _close_circuit():
    global _circuit_failures
    with _circuit_lock:
        _circuit_failures = 0