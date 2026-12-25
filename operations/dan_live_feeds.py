"""Read-only adapters for owner-configured HTTPS JSON feeds."""
import json
import urllib.request
from urllib.parse import urlsplit

MAX_BYTES = 256_000
TYPES = {"channel": {"email", "whatsapp", "call", "web form", "voice note"},
         "business": {"calendar", "payment", "accounting", "spreadsheet", "crm"}}


def validate_feed_url(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.fragment:
        raise ValueError("Enter an HTTPS feed URL without embedded credentials or fragments.")
    return url


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_feed(url, kind, *, token=None, opener=None):
    validate_feed_url(url)
    allowed = TYPES[kind]
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers, method="GET")
    opener = opener or urllib.request.build_opener(_NoRedirect()).open
    with opener(request, timeout=10) as response:
        payload = response.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError("The feed exceeded DAN's 256 KB read limit.")
    raw = json.loads(payload)
    rows = raw.get("items") if isinstance(raw, dict) else None
    if not isinstance(rows, list) or len(rows) > 100:
        raise ValueError("The feed must supply an items list with at most 100 records.")
    results = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Each feed item must be an object.")
        source, identifier, summary = (row.get(field) for field in ("source", "id", "summary"))
        if not all(isinstance(value, str) and value.strip() for value in (source, identifier, summary)):
            raise ValueError("Each feed item needs source, id and summary.")
        source, identifier = source.strip().casefold(), identifier.strip()
        key = (source, identifier)
        if source not in allowed or key in seen:
            raise ValueError("The feed contains an unsupported source or duplicate record.")
        seen.add(key)
        results.append((source, identifier[:120], summary.strip()[:1000]))
    return results

def requested_token_budget(config, default=8192):
    """Cap requested output tokens, including fallback attempts."""
    try:
        return max(256, min(100_000, int(config.get("task_output_token_budget", default))))
    except (TypeError, ValueError):
        return default
