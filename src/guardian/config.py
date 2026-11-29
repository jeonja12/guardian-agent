"""Configuration loading. YAML only; stdlib fallback if PyYAML is missing.

Config wins over source content on every conflict (see firewall.py).
No secrets are read from config — optional LLM keys come from the environment.
"""

from __future__ import annotations

import os
from pathlib import Path

try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover - PyYAML is installed in the dev env
    yaml = None

DEFAULTS = {
    "sources": [],            # list of {kind: file|url, path|url: str}
    "allowed_domains": [],    # only these hosts may be fetched (live mode)
    "live_mode": False,       # False = local sample files only, no network
    "output_dir": "output",
    "stop_file": ".stop",
    "max_items_per_run": 20,
    "max_fetches_per_run": 30,
    "max_runtime_seconds": 600,
    "max_retries": 1,
    "fetch_timeout_seconds": 15,
    "llm_mode": "mock",      # mock | off | openai (openai needs GUARDIAN_OPENAI_API_KEY)
    "min_score_to_file": 0,
    # Demo only: seconds to pause between items/files so a run lasts long
    # enough for a human to stop it mid-run on camera (kill-switch demo).
    # Default 0 = no effect. It never changes any decision, gate or score.
    "demo_delay_seconds": 0,
}


def load_config(path: str | Path) -> dict:
    """Load a YAML config file and merge it over DEFAULTS."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"config not found: {path}")
    text = path.read_text(encoding="utf-8")
    if yaml is not None:
        data = yaml.safe_load(text) or {}
    else:  # minimal stdlib fallback: flat "key: value" lines only
        data = {}
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or ":" not in line:
                continue
            key, value = line.split(":", 1)
            data[key.strip()] = _coerce(value.strip())
    merged = dict(DEFAULTS)
    merged.update(data)
    # Environment overrides for the LLM hook only; everything else is config.
    merged["llm_mode"] = os.environ.get("GUARDIAN_LLM_MODE", merged["llm_mode"])
    return merged


def _coerce(value: str):
    if value.lower() in ("true", "false"):
        return value.lower() == "true"
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        return value.strip("\"'")
