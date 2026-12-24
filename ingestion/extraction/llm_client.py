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
from types import SimpleNamespace
from dotenv import load_dotenv

load_dotenv()

class GeminiDailyQuotaExceeded(Exception):
    pass


class GroqError(Exception):
    """Base Groq provider exception."""


class GroqOutputTokenLimitExceeded(GroqError):
    """Groq OTPM: requested output tokens exceed per-minute limit.

    Non-retryable for the identical request. Does not indicate a provider
    failure, so Groq must not be permanently disabled for this.
    """


class GroqRequestTooLargeError(GroqError):
    """Groq HTTP 413: request/prompt is too large.

    Non-retryable for the identical request until prompt budgeting reduces
    the payload. Do not retry the same request.
    """


class GroqAuthenticationError(GroqError):
    """Groq 401/403: authentication or permission failure. Non-retryable."""


class GroqRateLimitExceeded(GroqError):
    """Groq ordinary TPM/RPM rate limit. Retryable after cooldown."""


class GroqTransientError(GroqError):
    """Groq 5xx or network failure. Retryable with backoff."""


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

class CircuitBreaker:
    """Thread-safe circuit breaker with a single HALF-OPEN probe."""

    def __init__(self, name: str, failure_threshold: int = 3,
                 reset_timeout: float = 30):
        self.name = name
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout

        self.state = "CLOSED"
        self.failures = 0
        self.open_until = 0.0
        self.probe_in_progress = False
        self.lock = threading.Lock()

    def allow_request(self) -> bool:
        with self.lock:
            if self.state == "CLOSED":
                return True

            if self.state == "OPEN":
                if time.monotonic() < self.open_until:
                    return False

                self.state = "HALF-OPEN"
                self.probe_in_progress = False

            if self.state == "HALF-OPEN":
                if self.probe_in_progress:
                    return False

                self.probe_in_progress = True
                return True

            return False
    def record_neutral(self):
        """Release a HALF-OPEN probe without counting a provider failure."""
        with self.lock:
            if self.state == "HALF-OPEN":
                self.probe_in_progress = False

    def record_success(self):
        with self.lock:
            self.state = "CLOSED"
            self.failures = 0
            self.open_until = 0.0
            self.probe_in_progress = False

            logger.info("%s circuit CLOSED.", self.name)

    def record_failure(self):
        with self.lock:
            self.failures += 1

            if (self.state == "HALF-OPEN"
                    or self.failures >= self.failure_threshold):
                self.state = "OPEN"
                self.open_until = time.monotonic() + self.reset_timeout
                self.probe_in_progress = False

                logger.warning(
                    "%s circuit OPEN for %.1f seconds.",
                    self.name,
                    self.reset_timeout,
                )
    def retry_after(self) -> float:
        """Seconds remaining before an OPEN circuit can be retried."""
        with self.lock:
            if self.state == "OPEN":
                return max(0.0, self.open_until - time.monotonic())

            return 0.0

_gemini_circuit = CircuitBreaker(
    name="Gemini",
    failure_threshold=3,
    reset_timeout=CIRCUIT_PAUSE_SECONDS,
)

_groq_circuit = CircuitBreaker(
    name="Groq",
    failure_threshold=3,
    reset_timeout=30,
)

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

    http_options = types.HttpOptions(timeout=30000)
    return genai.Client(api_key=api_key, http_options=http_options)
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
_groq_disabled = False
# Groq is now a first-class fallback with its own throttle/cooldown so parallel
# workers do not hammer its OTPM limit. Gemini keeps a short cooldown for
# transient (non-per-day) failures so they are retried without going stale.
_groq_rpm = int(os.getenv("GROQ_RPM_LIMIT", "60"))
_groq_limiter = RateLimiter(_groq_rpm)
_groq_cooldown_until = 0.0
_groq_cooldown_lock = threading.Lock()
_gemini_cooldown_until = 0.0
_gemini_cooldown_lock = threading.Lock()

# Groq output-token budget.  Gemini uses max_output_tokens; Groq uses
# max_tokens.  A conservative default (well below Groq's 1000 OTPM limit on
# the free tier) prevents silent truncation while avoiding the pathological
# 800-token ceiling seen in production failures.
_GROQ_MAX_OUTPUT_TOKENS = int(os.getenv("GROQ_MAX_OUTPUT_TOKENS", "4000"))

# Groq request timeout (seconds).  120s is excessive for a fallback provider.
_GROQ_REQUEST_TIMEOUT = int(os.getenv("GROQ_REQUEST_TIMEOUT", "30"))

# Maximum failover cycles when both providers are unavailable.  The previous
# unconditional 20-cycle loop with exponential sleeps caused multi-minute
# stalls during provider outages.
_MAX_FAILOVER_CYCLES = int(os.getenv("MAX_FAILOVER_CYCLES", "3"))

# Overall per-call wall-clock budget for generate_text across every failover
# cycle.  Prevents a single research stage from stalling for minutes when both
# providers are degraded.  Gemini-to-Groq fallback and prompt compaction are
# preserved; the deadline only bounds how long a single call keeps retrying.
_GENERATE_TEXT_DEADLINE = float(os.getenv("AURIX_GENERATE_TEXT_DEADLINE", "90"))


def _groq_available() -> bool:
    return (
        bool(_groq_api_key)
        and not _groq_disabled
        and time.monotonic() >= _groq_cooldown_until
    )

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
        for token in ("perday", "per day", "daily quota")
    )
def _is_permanent_provider_error(exc: Exception) -> bool:
    """Identify provider errors that retries cannot fix."""

    if isinstance(exc, errors.APIError):
        status_code = getattr(exc, "code", None)
        return status_code in (401, 403, 404)

    if isinstance(exc, requests.HTTPError):
        response = exc.response
        return response is not None and response.status_code in (
            400,401, 403, 404
        )

    return False

def _is_transient_provider_error(exc: Exception) -> bool:
    """Identify temporary provider failures."""

    if isinstance(exc, GeminiDailyQuotaExceeded):
        return True

    if isinstance(exc, (requests.Timeout, requests.ConnectionError)):
        return True

    if isinstance(exc, requests.HTTPError):
        response = exc.response
        return response is not None and (
            response.status_code == 429
            or 500 <= response.status_code < 600
        )

    if isinstance(exc, errors.APIError):
        status_code = getattr(exc, "code", None)
        return status_code in (429, 500, 502, 503, 504)

    return False


def _retry_after_seconds(exc: Exception) -> float | None:
    """Best-effort Retry-After delay in seconds from a provider error.

    Parses "retry in Ns" style messages and any exposed headers.  Returns None
    when no retry-after information is available.
    """
    message = str(exc)
    match = re.search(
        r"(?:retry.in|retry.?after|retry-delay)[^\d]*([\d.]+)\s*s?",
        message, re.IGNORECASE,
    )
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            return None
    headers = getattr(exc, "headers", None) or getattr(getattr(exc, "response", None), "headers", None)
    if headers is not None:
        try:
            value = headers.get("Retry-After") or headers.get("retry-after")
            if value is not None:
                return float(value)
        except (ValueError, TypeError, AttributeError):
            return None
    return None

def _extract_output_budget(config) -> int | None:
    """Extract max_output_tokens from Gemini config or dict."""
    if config is None:
        return None
    if isinstance(config, dict):
        return config.get("max_output_tokens")
    return getattr(config, "max_output_tokens", None)


def _build_groq_payload(model: str, prompt: str, config=None) -> dict:
    """Build Groq chat/completions payload from Gemini-style config."""
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
    }

    response_mime_type = None
    if isinstance(config, dict):
        response_mime_type = config.get("response_mime_type")
    elif config is not None:
        response_mime_type = getattr(config, "response_mime_type", None)

    if response_mime_type == "application/json":
        payload["response_format"] = {"type": "json_object"}

    output_budget = _extract_output_budget(config)
    if output_budget is not None:
        payload["max_tokens"] = int(output_budget)
    else:
        payload["max_tokens"] = _GROQ_MAX_OUTPUT_TOKENS

    return payload


def _parse_groq_error(resp) -> tuple:
    """Parse a Groq error response into (category, details)."""
    details = {"status_code": resp.status_code}
    message = ""
    try:
        body = resp.json()
        error = body.get("error", {})
        message = error.get("message", "")
        details["code"] = error.get("code", resp.status_code)
        details["message"] = message
    except (ValueError, KeyError, AttributeError):
        message = resp.text or str(resp.status_code)
        details["message"] = message

    lower = message.lower()
    if "otpm" in lower or "output tokens per minute" in lower:
        return "otpm", details
    if resp.status_code == 429:
        return "rate_limit", details
    if resp.status_code in (401, 403):
        return "auth", details
    if resp.status_code in (400, 404):
        return "invalid", details
    if 500 <= resp.status_code < 600:
        return "server", details
    return "unknown", details


def _safe_groq_error_body(resp) -> str:
    """Return a short, non-secret snippet of a Groq error response."""
    try:
        body = resp.json()
        error = body.get("error", {}) if isinstance(body, dict) else {}
        message = error.get("message") if isinstance(error, dict) else None
        if message:
            return str(message)[:500]
        return str(body)[:500]
    except Exception:
        return (resp.text or "")[:500]


def _groq_generate(prompt: str, config=None, model: str | None = None) -> str:
    """Generate text using Groq with bounded retries for transient failures."""
    model = model or _groq_model

    if not _groq_api_key:
        raise RuntimeError("GROQ_API_KEY is not set")

    payload = _build_groq_payload(model, prompt, config)

    logger.info(
        "Groq request: provider=groq model=%s max_tokens=%s prompt_chars=%d prompt_tokens_estimate=%s",
        model,
        payload.get("max_tokens"),
        len(prompt),
        "see agents.prompt_budget",
    )

    for attempt in range(_groq_max_retry_attempts):
        try:
            # Every outbound request must pass through the limiter.
            _groq_limiter.wait()

            resp = requests.post(
                f"{_groq_base_url}/chat/completions",
                headers={"Authorization": f"Bearer {_groq_api_key}"},
                json=payload,
                timeout=_GROQ_REQUEST_TIMEOUT,
            )

            if resp.status_code == 429:
                headers = getattr(resp, "headers", None) or {}
                retry_after = headers.get("Retry-After") or headers.get("retry-after")
                if retry_after is not None:
                    try:
                        cooldown = float(retry_after)
                    except (ValueError, TypeError):
                        cooldown = min(30, 10 * (2 ** attempt))
                else:
                    cooldown = min(30, 10 * (2 ** attempt))
                _set_groq_cooldown(cooldown)
                raise GroqRateLimitExceeded("Groq rate-limited (429)")

            # 413 is a request-size/client error: do not retry the same payload.
            if resp.status_code == 413:
                raise GroqRequestTooLargeError(
                    "Groq HTTP 413 Payload Too Large: "
                    + _safe_groq_error_body(resp)
                )

            # Retry server-side failures, but not permanent client errors.
            if 500 <= resp.status_code < 600:
                resp.raise_for_status()

            resp.raise_for_status()

            data = resp.json()
            return data["choices"][0]["message"]["content"]

        except GroqRequestTooLargeError:
            raise

        except GroqRateLimitExceeded:
            raise

        except GeminiDailyQuotaExceeded:
            raise

        except requests.HTTPError:
            # HTTP 4xx errors are not transient (429/413 handled above).
            status = (
                resp.status_code
                if "resp" in locals() and resp is not None
                else None
            )

            if status is not None and 400 <= status < 500:
                raise

            if attempt == _groq_max_retry_attempts - 1:
                raise

        except requests.RequestException:
            # Network errors and timeouts can be transient.
            if attempt == _groq_max_retry_attempts - 1:
                raise

        if attempt < _groq_max_retry_attempts - 1:
            delay = min(5 * (2 ** attempt), 30)
            delay += random.uniform(0, 2)
            logger.warning(
                "Groq transient failure. Retrying in %.1fs "
                "(attempt %s/%s).",
                delay, attempt + 1, _groq_max_retry_attempts
            )
            time.sleep(delay)

    raise RuntimeError("Groq generation failed after all retries")


def generate_content_with_retry(
    client, prompt: str, config=None, model=None, deadline=None
):
    """Generate content via Gemini with bounded transient retries.

    ``deadline`` (monotonic clock seconds) bounds total retry wall time.  When
    the deadline is reached mid-retry, the last provider error is raised
    immediately instead of sleeping again, so a single research stage cannot
    stall for minutes while Gemini is degraded.
    """
    model = model or DEFAULT_MODEL
    max_attempts = MAX_RETRY_ATTEMPTS

    for attempt in range(max_attempts):
        try:
            get_limiter(model).wait()

            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=config,
            )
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

                retry_after = _retry_after_seconds(exc)
                delay = retry_after if retry_after is not None else 10
            else:
                retry_after = _retry_after_seconds(exc)
                if retry_after is not None:
                    delay = retry_after
                else:
                    base_delay = min(2 * (2 ** attempt), 30)
                    delay = base_delay + random.uniform(0, base_delay * 0.25)

            if attempt == max_attempts - 1:
                logger.error(
                    "Gemini generation failed after %s attempts. "
                    "Propagating original provider error.",
                    max_attempts,
                )
                raise

            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise
                delay = min(delay, remaining)

            logger.warning(
                "Gemini HTTP %s. Retrying in %.1f seconds "
                "(attempt %s/%s).",
                status_code, delay, attempt + 1, max_attempts,
            )
            time.sleep(delay)



def generate_text(
    client,
    prompt: str,
    config=None,
    model=None,
    prompt_builder=None,
    prompt_kwargs=None,
) -> str:
    """Generate text using Gemini primary and Groq fallback.

    When Gemini is unavailable and Groq is used as fallback, the prompt is
    rebuilt with ``provider="groq"`` so it fits Groq's input-token limits.
    ``prompt_builder`` and ``prompt_kwargs`` enable that rebuild.

    The whole call is bounded by ``_GENERATE_TEXT_DEADLINE`` seconds of wall
    time so provider degradation cannot stall a research stage for minutes.
    """
    global _gemini_exhausted, _groq_disabled
    if _gemini_exhausted and (_groq_disabled or not _groq_api_key):
        raise GeminiDailyQuotaExceeded(
            "No available LLM providers: Gemini and Groq are disabled."
        )
    max_cycles = _MAX_FAILOVER_CYCLES
    groq_too_large = False
    start = time.monotonic()
    deadline = start + _GENERATE_TEXT_DEADLINE

    # Build a Groq-appropriate prompt once, if a builder is supplied.
    groq_prompt = prompt
    if prompt_builder is not None and prompt_kwargs is not None:
        groq_kwargs = dict(prompt_kwargs)
        groq_kwargs["provider"] = "groq"
        groq_prompt = prompt_builder(**groq_kwargs)

    for cycle in range(max_cycles):

        # ---------- GEMINI ----------
        if time.monotonic() >= deadline:
            break
        if _gemini_available() and _gemini_circuit.allow_request():
            try:
                response = generate_content_with_retry(
                    client, prompt, config, model, deadline=deadline
                )

                response_text = response.text

                if not response_text:
                    raise RuntimeError("Gemini returned an empty response")

                _gemini_circuit.record_success()
                return response_text

            except GeminiDailyQuotaExceeded as exc:
                _gemini_circuit.record_failure()

                if _is_daily_quota_error(exc):
                    logger.error("Gemini daily quota exhausted.")
                    _gemini_exhausted = True
                else:
                    logger.warning("Gemini unavailable: %s", exc)
                    _set_gemini_cooldown(15)

            except Exception as exc:
                if _is_permanent_provider_error(exc):
                    _gemini_circuit.record_neutral()
                    _gemini_exhausted = True
                    logger.error(
                        "Gemini disabled for this process due to "
                        "permanent API error: %s", exc
                    )

                elif _is_transient_provider_error(exc):
                    _gemini_circuit.record_failure()
                    _set_gemini_cooldown(15)

                else:
                    _gemini_circuit.record_neutral()
                    logger.exception("Gemini generation failure.")

        # ---------- GROQ FALLBACK ----------
        if (
            not groq_too_large
            and _groq_available()
            and _groq_circuit.allow_request()
        ):
            try:
                response_text = _groq_generate(groq_prompt, config)

                if not response_text:
                    raise RuntimeError("Groq returned an empty response")

                _groq_circuit.record_success()
                return response_text

            except GroqRequestTooLargeError as exc:
                # 413 is a request-size/client error. Do not retry the same
                # payload; the compacted Groq prompt already fits within
                # Groq's limits, so a 413 here means Groq cannot serve it.
                groq_too_large = True
                _groq_circuit.record_neutral()
                logger.error(
                    "Groq rejected the compacted request as too large (HTTP 413); "
                    "not retrying Groq for this prompt. %s", exc
                )
                if _gemini_exhausted or not _gemini_available():
                    raise GroqRequestTooLargeError(
                        "Groq rejected the request as too large and Gemini "
                        "is unavailable. Reduce the prompt or provider quota."
                    ) from exc

            except GroqRateLimitExceeded as exc:
                # Rate limits are temporary; do not open the circuit for
                # these, and let the wait/retry logic handle recovery.
                _groq_circuit.record_neutral()
                _set_groq_cooldown(15)
                logger.warning("Groq rate-limited; backing off: %s", exc)

            except Exception as exc:
                if _is_permanent_provider_error(exc):
                    _groq_circuit.record_neutral()
                    _groq_disabled = True
                    logger.error(
                        "Groq disabled for this process due to "
                        "permanent API error: %s", exc
                    )

                elif _is_transient_provider_error(exc):
                    _groq_circuit.record_failure()

                else:
                    _groq_circuit.record_neutral()
                    logger.exception("Groq generation failure.")

        # ---------- WAIT AND RETRY ----------
        if _gemini_exhausted and (
            _groq_disabled or not _groq_api_key
        ):
            raise GeminiDailyQuotaExceeded(
                "No available LLM providers."
            )
        if groq_too_large and (_gemini_exhausted or not _gemini_available()):
            raise GroqRequestTooLargeError(
                "Groq rejected the request as too large and Gemini is "
                "unavailable. Reduce the prompt or provider quota."
            )
        if cycle < max_cycles - 1 and time.monotonic() < deadline:
            delay = min(10 * (2 ** cycle), 60)

            now = time.monotonic()
            remaining = deadline - now
            cooldowns = []

            if not _gemini_exhausted:
                gemini_wait = max(
                    0.0, _gemini_cooldown_until - now
                )
                gemini_wait = max(
                    gemini_wait, _gemini_circuit.retry_after()
                )
                cooldowns.append(gemini_wait)

            if _groq_api_key and not groq_too_large:
                groq_wait = max(
                    0.0, _groq_cooldown_until - now
                )
                groq_wait = max(
                    groq_wait, _groq_circuit.retry_after()
                )
                cooldowns.append(groq_wait)

            if cooldowns:
                delay = min(delay, min(cooldowns) + random.uniform(0, 2))

            # Never sleep past the overall per-call deadline.
            delay = min(delay, remaining)
            if delay <= 0:
                break

            logger.warning(
                "Both providers unavailable; sleeping %.1fs "
                "(cycle %s/%s).",
                delay, cycle + 1, max_cycles
            )

            time.sleep(delay)

    if groq_too_large:
        raise GroqRequestTooLargeError(
            "Groq rejected the request as too large and no fallback "
            "provider succeeded."
        )
    raise GeminiDailyQuotaExceeded(
        "Both providers unavailable after all retry cycles"
    )

def generate_content_with_failover(
    client, prompt: str, config=None, model=None,
    prompt_builder=None, prompt_kwargs=None,
):
    """Generate content with Gemini primary and Groq fallback.

    Returns a response-compatible object exposing `.text`.
    """
    response_text = generate_text(
        client,
        prompt,
        config=config,
        model=model,
        prompt_builder=prompt_builder,
        prompt_kwargs=prompt_kwargs,
    )

    return SimpleNamespace(text=response_text)