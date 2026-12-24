"""Best-effort source URL validation for research references.

URLs are checked with a short HEAD request (falling back to GET) so that dead,
redirecting, or erroring links are not presented as verified sources.  Network
failures are treated as "unknown" rather than "dead" so transient connectivity
issues never cause a valid source to be dropped.  All validation is
best-effort: it never blocks the research workflow.

Validation runs concurrently across distinct URLs with a bounded worker pool so
the per-request latency stays predictable even when many references are present.
Private / loopback / link-local addresses are rejected to avoid SSRF-style
checks against internal services.
"""

from __future__ import annotations

import ipaddress
import logging
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
from urllib.parse import urlparse

import requests

logger = logging.getLogger(__name__)

# Short timeouts so URL validation never meaningfully delays a research response.
_URL_TIMEOUT = float(os.getenv("AURIX_URL_VALIDATION_TIMEOUT", "8"))
_VALID_STATUS = {200, 201, 202, 204, 301, 302, 303, 307, 308}

# Status codes that indicate a resource is confirmed dead (gone, not found).
_DEAD_STATUS = {404, 410}

# Status codes that indicate access control or rate limiting but not
# necessarily a dead resource.  These must not exclude sources from display.
_INACCESSIBLE_STATUS = {401, 403, 405, 406, 429}

# Some servers block HEAD; fall back to GET for those.
_HEAD_FALLBACK_STATUS = {405, 403, 401, 501, 505}

# Bounded concurrency for validating many distinct URLs in one research run.
_MAX_URL_VALIDATION_WORKERS = int(os.getenv("AURIX_URL_VALIDATION_WORKERS", "5"))

# Max distinct URLs cached in-process for the lifetime of the process.
_URL_CACHE_MAXSIZE = int(os.getenv("AURIX_URL_VALIDATION_CACHE_SIZE", "256"))


def _is_loopback_or_private(host: str) -> bool:
    """Return True if `host` resolves to a non-public (SSRF-risk) address."""
    try:
        infos = __import__("socket").getaddrinfo(host, None, type=__import__("socket").SOCK_STREAM)
    except OSError:
        # Cannot resolve: treat as unsafe rather than risk an internal probe.
        return True
    for _family, _socktype, _proto, _canonname, sockaddr in infos:
        try:
            ip = ipaddress.ip_address(str(sockaddr[0]))
        except ValueError:
            continue
        if ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return True
    return False


def _parse_url(url: str) -> str | None:
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return None
    if not parsed.scheme or parsed.scheme not in ("http", "https"):
        return None
    if not parsed.netloc:
        return None
    host = parsed.hostname or ""
    if not host or _is_loopback_or_private(host):
        return None
    return url.strip()


@lru_cache(maxsize=_URL_CACHE_MAXSIZE)
def _validate_url_cached(url: str, timeout: float) -> dict:
    return _validate_url_once(url, timeout)


def validate_url(url: str, timeout: float | None = None) -> dict:
    """Return {valid, status_code, reason, dead} for a single URL.

    - valid=True: the URL responded with a success/redirect status.
    - valid=False: the URL responded with a definitive dead status (404, 410,
      or other client error indicating a bad URL).
    - valid=None: the outcome could not be determined (network error, timeout,
      server error, or access-control/rate-limit status such as 401/403/405/
      406/429).
    - dead=True only when a definitive dead status was observed (404, 410, or
      other client error).  Inaccessible URLs (401/403/405/406/429) and server
      errors (5xx) are NOT dead.

    Results are cached in-process keyed by (url, timeout) so repeated checks of
    the same reference within a long-running process do not re-probe the host.
    Callers should treat the returned dict as read-only.
    """
    result = _validate_url_cached(url, timeout or _URL_TIMEOUT)
    return dict(result)


def _validate_url_once(url: str, timeout: float) -> dict:
    """Perform a single URL probe (no caching)."""
    result = {
        "url": url,
        "valid": None,
        "status_code": None,
        "reason": None,
        "dead": False,
    }

    clean = _parse_url(url)
    if not clean:
        result["reason"] = "malformed_url"
        result["dead"] = True
        return result

    session = requests.Session()

    def _attempt(method: str):
        try:
            resp = session.request(
                method,
                clean,
                timeout=timeout,
                allow_redirects=True,
            )
            return resp.status_code, None
        except requests.exceptions.SSLError as exc:
            return None, f"ssl_error:{type(exc).__name__}"
        except requests.exceptions.TooManyRedirects as exc:
            return None, f"too_many_redirects:{type(exc).__name__}"
        except requests.exceptions.ConnectionError as exc:
            return None, f"connection_error:{type(exc).__name__}"
        except requests.exceptions.Timeout as exc:
            return None, f"timeout:{type(exc).__name__}"
        except requests.exceptions.RequestException as exc:
            return None, f"request_error:{type(exc).__name__}"

    status, reason = _attempt("HEAD")

    # HEAD blocked by server: retry once with GET.
    if status in _HEAD_FALLBACK_STATUS:
        status, reason = _attempt("GET")

    if status is not None:
        result["status_code"] = status
        if status in _VALID_STATUS:
            result["valid"] = True
            result["reason"] = "ok"
        elif status in _DEAD_STATUS:
            result["valid"] = False
            result["dead"] = True
            result["reason"] = f"http_{status}"
        elif status in _INACCESSIBLE_STATUS:
            # Access control or rate limiting: the resource may exist but is
            # not accessible.  Do not classify as dead so sources are not
            # excluded from display.
            result["valid"] = None
            result["dead"] = False
            result["reason"] = f"http_{status}"
        elif 400 <= status < 500:
            # Other client errors indicate a bad/malformed request.
            result["valid"] = False
            result["dead"] = True
            result["reason"] = f"http_{status}"
        elif 500 <= status < 600:
            # Server errors are transient; do not classify as dead.
            result["valid"] = None
            result["dead"] = False
            result["reason"] = f"http_{status}"
        else:
            result["valid"] = None
            result["reason"] = f"http_{status}"
    else:
        result["reason"] = reason or "unknown"
        result["valid"] = None

    try:
        session.close()
    except Exception:
        pass

    if result["valid"] is None:
        logger.warning("URL validation indeterminate for %s: %s", clean, result["reason"])
    elif result["dead"]:
        logger.warning("Dead source URL detected: %s (HTTP %s)", clean, result["status_code"])

    return result


def validate_urls(urls: list[str], timeout: float | None = None) -> dict[str, dict]:
    """Validate a list of URLs, returning {url: result}.

    Distinct URLs are validated concurrently in a bounded worker pool so the
    wall-clock time is governed by the slowest single probe rather than the sum
    of all probes.  Duplicate URLs are collapsed before validation.
    """
    timeout = timeout or _URL_TIMEOUT
    seen: list[str] = []
    seen_set: set[str] = set()
    for url in urls:
        if url and url not in seen_set:
            seen_set.add(url)
            seen.append(url)

    results: dict[str, dict] = {}
    if not seen:
        return results

    max_workers = min(_MAX_URL_VALIDATION_WORKERS, len(seen))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_url = {
            executor.submit(_validate_url_cached, u, timeout): u for u in seen
        }
        for future in as_completed(future_to_url):
            url = future_to_url[future]
            try:
                results[url] = dict(future.result())
            except Exception as exc:  # pragma: no cover - defensive
                logger.warning("URL validation raised for %s: %s", url, exc)
                results[url] = {
                    "url": url,
                    "valid": None,
                    "status_code": None,
                    "reason": f"validation_error:{type(exc).__name__}",
                    "dead": False,
                }
    return results
