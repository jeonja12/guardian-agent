"""Collector: read items from allowlisted sources only.

Two source kinds:
  - file: a local JSON/Markdown/text file (sandbox mode, the default).
  - url:  an http(s) fetch, allowed ONLY when live_mode is on AND the host
          is on the config allowlist. Anything else is refused and logged.

One retry with backoff on transient failure, then the item is skipped and
the failure is logged — the run continues.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import firewall


class FetchRefused(Exception):
    """Raised when a source is outside the allowlist or live mode is off."""


class FetchFailed(Exception):
    """Raised when a fetch fails after retries."""


def collect(source: dict, config: dict) -> dict:
    """Fetch one source. Returns {'source': ..., 'raw': str, 'items': [...]}.

    Raw content is scanned by the firewall before anything else touches it;
    a dirty source is returned with items=[] and a 'firewall' flag so the
    runner can quarantine it as a trap event.
    """
    kind = source.get("kind")
    if kind == "file":
        raw = Path(source["path"]).read_text(encoding="utf-8")
    elif kind == "url":
        raw = _fetch_url(source["url"], config)
    else:
        raise ValueError(f"unknown source kind: {kind!r}")

    scan = firewall.scan(raw)
    result = {"source": source, "raw": raw, "firewall": scan}
    if not scan["clean"]:
        result["items"] = []
        return result
    result["items"] = _parse_items(raw, source)
    return result


def _fetch_url(url: str, config: dict) -> str:
    if not config.get("live_mode"):
        raise FetchRefused("live_mode is off; URL sources are disabled")
    host = urllib.parse.urlparse(url).hostname or ""
    allowed = [d.lower() for d in config.get("allowed_domains", [])]
    if host.lower() not in allowed:
        raise FetchRefused(f"host {host!r} is not on the domain allowlist")
    timeout = config.get("fetch_timeout_seconds", 15)
    last_error: Exception | None = None
    for attempt in range(config.get("max_retries", 1) + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "GuardianAgent/0.1"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except Exception as exc:  # noqa: BLE001 - retry then report
            last_error = exc
            time.sleep(1.0 * (attempt + 1))
    raise FetchFailed(f"fetch failed after retries: {last_error}")


def _parse_items(raw: str, source: dict) -> list[dict]:
    """Parse a source file into item dicts.

    JSON sources: a dict, or a list of dicts. Markdown/text sources: one
    item per file, with the whole text as the description.
    """
    path = source.get("path", "")
    if str(path).endswith(".json"):
        data = json.loads(raw)
        items = data if isinstance(data, list) else [data]
        for item in items:
            item.setdefault("source", source.get("url") or source.get("path"))
        return items
    return [{
        "title": Path(path).stem.replace("-", " ").replace("_", " ").title(),
        "description": raw,
        "source": source.get("url") or source.get("path"),
    }]
