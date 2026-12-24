"""Bounded, local JSON-file storage for completed research reports.

Persists the auditable bundle (report_id, query, final_report, evidences,
citation_validation, semantic_validation, deterministic_findings) keyed by the
existing ``report_id``.  The knowledge graph is intentionally NOT persisted to
keep files small and avoid duplicating graph payloads.

Design notes:
- Files live under a configurable base directory (default
  ``backend/data/reports``), one ``<report_id>.json`` per report.
- Writes are atomic: write to a temp file in the same directory, then
  ``os.replace`` onto the target.  A crash mid-write cannot leave a
  partially written report.
- A maximum of ``MAX_REPORTS`` (default 50) reports are retained; the oldest
  (by filename/mtime ordering) are evicted once the cap is exceeded.
- Reads never raise for missing/malformed/unreadable files: they return
  ``None`` so callers can respond 404.
- ``report_id`` values are validated to be URL-safe identifiers before being
  used as filenames, preventing path traversal.
"""

import json
import logging
import os
import re
import tempfile
import threading
from typing import Any, Optional

logger = logging.getLogger(__name__)

# Base directory for report bundles. Overridable for tests/deployments.
_REPORTS_DIR = os.getenv(
    "AURIX_REPORTS_DIR",
    os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "reports"),
)

MAX_REPORTS = int(os.getenv("AURIX_REPORTS_MAX", "50"))

# report_id is a UUID4 string; accept a conservative URL-safe subset so it is
# safe to use as a filename and reject separators / traversal sequences.
_REPORT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")

# Serialized bundle keys we persist. knowledge_graph is intentionally excluded.
_BUNDLE_KEYS = (
    "report_id",
    "query",
    "final_report",
    "evidences",
    "citation_validation",
    "semantic_validation",
    "deterministic_findings",
    "requirements",
    "research_gaps",
    "research_process",
    "key_findings",
    "references",
    "displayed_references",
    "generated_at",
    "status",
)

_write_lock = threading.Lock()


def _json_default(obj):
    """Explicit JSON serialization for known non-serializable types.

    Raises TypeError for unknown types so callers never silently corrupt
    data by coercing arbitrary objects into misleading strings.
    """
    from datetime import date, datetime
    from uuid import UUID

    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, UUID):
        return str(obj)
    if isinstance(obj, set):
        return sorted(obj)
    if isinstance(obj, bytes):
        return obj.decode("utf-8", errors="replace")
    # Unknown types: refuse to serialize silently.
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _reports_dir() -> str:
    return _REPORTS_DIR


def _report_path(report_id: str) -> str:
    return os.path.join(_reports_dir(), f"{report_id}.json")


def is_valid_report_id(report_id: str) -> bool:
    """Return True if ``report_id`` is safe to use as a filename/lookup key.

    Rejects path separators, traversal sequences, and any character outside a
    conservative URL-safe set. This prevents path traversal (e.g. ``../...``)
    and malformed IDs.
    """
    if not isinstance(report_id, str):
        return False
    if not report_id or len(report_id) > 128:
        return False
    # Explicitly reject traversal/separator characters even though the regex
    # below already excludes them; kept for clarity/defence in depth.
    if ".." in report_id or "/" in report_id or "\\" in report_id:
        return False
    return bool(_REPORT_ID_RE.match(report_id))


def _list_report_files() -> list:
    """Return existing report file paths sorted oldest-first by mtime."""
    directory = _reports_dir()
    try:
        entries = os.listdir(directory)
    except FileNotFoundError:
        return []
    except OSError as exc:
        logger.warning("Could not list reports dir %s: %s", directory, exc)
        return []

    files = [
        os.path.join(directory, name)
        for name in entries
        if name.endswith(".json") and is_valid_report_id(name[: -len(".json")])
    ]
    # Sort by mtime; fall back to name if mtime is unavailable.
    def _mtime(path: str) -> float:
        try:
            return os.path.getmtime(path)
        except OSError:
            return 0.0

    return sorted(files, key=_mtime)


def _evict_if_needed() -> None:
    """Evict oldest reports until the cap is satisfied. Best-effort."""
    if MAX_REPORTS <= 0:
        return
    files = _list_report_files()
    excess = len(files) - MAX_REPORTS
    if excess <= 0:
        return
    for path in files[:excess]:
        try:
            os.remove(path)
            logger.info("Evicted old report file: %s", path)
        except OSError as exc:
            logger.warning("Could not evict old report %s: %s", path, exc)


def save_report(bundle: dict[str, Any]) -> bool:
    """Persist ``bundle`` atomically under its ``report_id``.

    Returns True on success, False if persistence failed. Failures are logged
    but never raised so callers can still return a successful research response.
    """
    if not isinstance(bundle, dict):
        logger.warning("save_report: bundle is not a dict; skipping")
        return False

    report_id = bundle.get("report_id")
    if not is_valid_report_id(report_id):
        logger.warning("save_report: invalid report_id %r; skipping", report_id)
        return False

    # Keep only the audited bundle keys; drop graph/secrets/env.
    stored = {key: bundle.get(key) for key in _BUNDLE_KEYS if key in bundle}
    # Ensure the identity fields are present even if caller omitted them.
    stored.setdefault("report_id", report_id)

    directory = _reports_dir()
    try:
        os.makedirs(directory, exist_ok=True)
    except OSError as exc:
        logger.error("Could not create reports dir %s: %s", directory, exc)
        return False

    target = _report_path(report_id)
    # Serialize first so JSON errors happen before touching the filesystem.
    # Use explicit _json_default instead of default=str to avoid silently
    # coercing non-serializable objects into misleading strings.
    try:
        payload = json.dumps(stored, ensure_ascii=False, default=_json_default)
    except (TypeError, ValueError) as exc:
        logger.error("Could not serialize report %s: %s", report_id, exc)
        return False

    try:
        with _write_lock:
            # Atomic write: temp file in the same directory, then rename.
            fd, tmp_path = tempfile.mkstemp(
                dir=directory, prefix=".tmp_report_", suffix=".json"
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
                    tmp_file.write(payload)
                    tmp_file.flush()
                    os.fsync(tmp_file.fileno())
                os.replace(tmp_path, target)
            finally:
                # Clean up the temp file if the replace did not happen.
                if os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass
    except OSError as exc:
        logger.error("Could to write report %s: %s", report_id, exc)
        return False

    # Enforce retention after a successful write.
    _evict_if_needed()
    return True


def load_report(report_id: str) -> Optional[dict[str, Any]]:
    """Load a stored report bundle by ``report_id``.

    Returns the bundle dict, or ``None`` if the report is missing, the ID is
    invalid, or the file is malformed/unreadable. Never raises for expected
    miss/malformed conditions.
    """
    if not is_valid_report_id(report_id):
        return None

    path = _report_path(report_id)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        # Includes JSON decode errors and permission/read errors.
        logger.warning("Could not read report %s: %s", report_id, exc)
        return None

    if not isinstance(data, dict):
        logger.warning("Report %s is not a JSON object; treating as missing", report_id)
        return None
    return data


def report_exists(report_id: str) -> bool:
    """Cheap existence check that still validates the ID and read safety."""
    if not is_valid_report_id(report_id):
        return False
    return os.path.isfile(_report_path(report_id))


def clear_reports() -> int:
    """Remove all stored report files. Intended for tests/ops. Returns count."""
    directory = _reports_dir()
    removed = 0
    try:
        entries = os.listdir(directory)
    except FileNotFoundError:
        return 0
    except OSError as exc:
        logger.warning("Could not list reports dir %s: %s", directory, exc)
        return 0
    for name in entries:
        if not name.endswith(".json"):
            continue
        candidate_id = name[: -len(".json")]
        if not is_valid_report_id(candidate_id):
            continue
        try:
            os.remove(os.path.join(directory, name))
            removed += 1
        except OSError as exc:
            logger.warning("Could not remove report %s: %s", name, exc)
    return removed