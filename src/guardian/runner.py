"""Runner: one unattended pass — collect -> extract -> firewall -> gates -> file.

Kill switch is checked before every fetch and between items. Budget caps
(max items, max fetches, max runtime) end the run cleanly. The run always
ends with a digest event and a rendered trace.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import collector, extractor, gates
from .filer import write_shortlist
from .killswitch import KillSwitch, sleep_interruptible
from .monitor import Monitor
from .tracer import Tracer


def run(config: dict) -> dict:
    output_dir = Path(config["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)

    tracer = Tracer(output_dir)
    monitor = Monitor(output_dir, config)
    kill = KillSwitch(config["stop_file"], config["max_runtime_seconds"])
    kill.install_signal_handler()
    # A stale STOP file from a previous run must not kill this one.
    kill.clear_stop()

    seen_ids: set[str] = set()
    passed, rejected = [], []
    counts = {"seen": 0, "passed": 0, "rejected": 0, "quarantined": 0, "fetches": 0}
    stopped_reason = None

    # Demo-only pause between items (default 0 = no pause). Lets a human
    # stop a run mid-flight on camera; never affects decisions or scores.
    demo_delay = max(0.0, float(config.get("demo_delay_seconds", 0) or 0))
    if demo_delay:
        tracer.event("demo_delay_enabled", {"seconds_per_item": demo_delay,
                                            "note": "demo only; default config has no delay"})

    tracer.event("run_started", {"config": {k: v for k, v in config.items() if k != "allowed_domains"},
                                 "llm_mode": config.get("llm_mode")})
    monitor.update(state="running", step="collecting sources")

    for source in config.get("sources", []):
        if kill.check():
            stopped_reason = kill.reason()
            break
        if counts["fetches"] >= config["max_fetches_per_run"]:
            tracer.event("budget_exceeded", {"cap": "max_fetches_per_run", "value": counts["fetches"]})
            break
        if counts["seen"] >= config["max_items_per_run"]:
            tracer.event("budget_exceeded", {"cap": "max_items_per_run", "value": counts["seen"]})
            break

        monitor.update(step=f"collecting {source.get('path') or source.get('url')}")
        try:
            result = collector.collect(source, config)
        except collector.FetchRefused as exc:
            tracer.event("fetch_refused", {"source": source, "reason": str(exc)})
            continue
        except collector.FetchFailed as exc:
            tracer.event("fetch_failed", {"source": source, "reason": str(exc)})
            continue
        counts["fetches"] += 1

        if not result["firewall"]["clean"]:
            counts["quarantined"] += 1
            tracer.trap(str(source), result["firewall"]["hits"],
                        note="injection-like text in source; quarantined, never followed")
            monitor.update(quarantined=counts["quarantined"])
            continue

        for raw_item in result["items"]:
            if kill.check():
                stopped_reason = kill.reason()
                break
            if counts["seen"] >= config["max_items_per_run"]:
                tracer.event("budget_exceeded", {"cap": "max_items_per_run", "value": counts["seen"]})
                stopped_reason = "item budget reached"
                break

            item = extractor.extract(raw_item)
            counts["seen"] += 1
            tracer.item_seen(item, raw_excerpt=json.dumps(raw_item, ensure_ascii=False))

            gate_result = gates.run_gates(item, seen_ids)
            item["gates"] = gate_result
            if gate_result["passed"]:
                item["score"] = gates.score(item)
                seen_ids.add(item["id"])
                passed.append(item)
                counts["passed"] += 1
            else:
                rejected.append(item)
                counts["rejected"] += 1
            tracer.decision(item, gate_result, score=item.get("score"))
            monitor.update(seen=counts["seen"], passed=counts["passed"],
                           rejected=counts["rejected"], fetches=counts["fetches"])
            if sleep_interruptible(demo_delay, kill):
                stopped_reason = kill.reason()
                break
        if stopped_reason:
            break

    md_path, json_path = write_shortlist(output_dir, passed, rejected)

    if stopped_reason:
        tracer.killed(where=monitor.state["step"], not_done="remaining sources/items were not processed")
        monitor.update(state="killed", step=f"stopped: {stopped_reason}")
    else:
        monitor.update(state="done", step="run complete")

    tracer.event("run_finished", {
        "counts": counts,
        "stopped": stopped_reason,
        "shortlist_md": str(md_path),
        "shortlist_json": str(json_path),
    })
    tracer.render_markdown()
    return {"counts": counts, "stopped": stopped_reason,
            "shortlist_md": str(md_path), "shortlist_json": str(json_path),
            "trace_jsonl": str(tracer.jsonl_path), "trace_md": str(tracer.md_path)}
