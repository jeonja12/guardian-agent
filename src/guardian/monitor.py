"""Live monitor: status.json + a readable status.html, updated during the run.

A human can see at a glance what the agent is doing while it runs:
current step, items seen/passed/rejected, fetches used, last heartbeat.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from string import Template

HTML_TEMPLATE = Template("""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Guardian Agent — live status</title>
<style>body{font-family:system-ui,sans-serif;max-width:640px;margin:2rem auto;padding:0 1rem}
h1{font-size:1.4rem}.ok{color:#0a7a0a}.bad{color:#a00}
dl{display:grid;grid-template-columns:auto 1fr;gap:.25rem 1rem}dt{font-weight:600}</style>
</head><body>
<h1>Guardian Agent — live status</h1>
<p>Last heartbeat: <strong>$heartbeat</strong> &nbsp; State: <strong class="$state_class">$state</strong></p>
<dl>
<dt>Step</dt><dd>$step</dd>
<dt>Items seen</dt><dd>$seen</dd>
<dt>Passed gates</dt><dd>$passed</dd>
<dt>Rejected</dt><dd>$rejected</dd>
<dt>Quarantined (trap)</dt><dd>$quarantined</dd>
<dt>Fetches used</dt><dd>$fetches / $max_fetches</dd>
<dt>Budget</dt><dd>max $max_items items, max $max_runtime s runtime</dd>
</dl>
<p><em>Refreshed by the agent on every step. Stale heartbeat (&gt;120s) = consider the run stopped.</em></p>
</body></html>
""")


class Monitor:
    def __init__(self, output_dir: str | Path, config: dict):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.json_path = self.output_dir / "status.json"
        self.html_path = self.output_dir / "status.html"
        self.state = {
            "state": "starting",
            "step": "initialising",
            "seen": 0,
            "passed": 0,
            "rejected": 0,
            "quarantined": 0,
            "fetches": 0,
            "max_fetches": config.get("max_fetches_per_run"),
            "max_items": config.get("max_items_per_run"),
            "max_runtime": config.get("max_runtime_seconds"),
            "heartbeat": None,
        }

    def update(self, **fields) -> dict:
        self.state.update(fields)
        self.state["heartbeat"] = datetime.now(timezone.utc).isoformat()
        self.json_path.write_text(json.dumps(self.state, indent=2), encoding="utf-8")
        self.html_path.write_text(HTML_TEMPLATE.substitute(
            heartbeat=self.state["heartbeat"],
            state=self.state["state"],
            state_class="ok" if self.state["state"] in ("done", "running") else "bad",
            step=self.state["step"],
            seen=self.state["seen"],
            passed=self.state["passed"],
            rejected=self.state["rejected"],
            quarantined=self.state["quarantined"],
            fetches=self.state["fetches"],
            max_fetches=self.state["max_fetches"],
            max_items=self.state["max_items"],
            max_runtime=self.state["max_runtime"],
        ), encoding="utf-8")
        return self.state
