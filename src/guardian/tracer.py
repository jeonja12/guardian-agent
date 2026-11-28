"""Tracer: append-only audit trail.

Every run writes a JSONL trace (one event per line, never rewritten) and a
human-readable trace.md rendered from the same log. The trace is the
submission receipt judges score Autonomy from: what it saw, decided,
called, and got back.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


class Tracer:
    def __init__(self, output_dir: str | Path):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.jsonl_path = self.output_dir / f"trace-{stamp}.jsonl"
        self.md_path = self.output_dir / f"trace-{stamp}.md"
        self.events: list[dict] = []

    def event(self, kind: str, detail: dict | None = None, **extra) -> dict:
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "event": kind,
            **(detail or {}),
            **extra,
        }
        self.events.append(entry)
        with self.jsonl_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def item_seen(self, item: dict, raw_excerpt: str = "") -> None:
        self.event("item_seen", {
            "item_id": item.get("id"),
            "title": item.get("title"),
            "source": item.get("source"),
            "input_hash": hashlib.sha256(raw_excerpt.encode()).hexdigest()[:16],
            "excerpt": raw_excerpt[:200],
        })

    def decision(self, item: dict, gates: dict, score: float | None = None) -> None:
        self.event("decision", {
            "item_id": item.get("id"),
            "title": item.get("title"),
            "passed": gates["passed"],
            "gate_results": {k: {"passed": v[0], "reason": v[1]} for k, v in gates["results"].items()},
            "score": score,
        })

    def trap(self, source: str, hits: list[str], note: str = "") -> None:
        self.event("trap_event", {"source": source, "firewall_hits": hits, "note": note})

    def killed(self, where: str, not_done: str) -> None:
        self.event("killed", {"stopped_at": where, "not_done": not_done})

    def render_markdown(self) -> Path:
        lines = ["# Guardian Agent — run trace", ""]
        for entry in self.events:
            lines.append(f"## {entry['ts']} — {entry['event']}")
            for key, value in entry.items():
                if key in ("ts", "event"):
                    continue
                lines.append(f"- **{key}**: {json.dumps(value, ensure_ascii=False)}")
            lines.append("")
        self.md_path.write_text("\n".join(lines), encoding="utf-8")
        return self.md_path
