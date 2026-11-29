"""CLI: `python -m guardian run|stop|trap`.

  run  --config config.example.yaml [--once]
       One unattended pass over the configured sources (default: single
       pass; --once is accepted as an explicit alias for clarity).
  stop [--stop-file .stop]
       Write the STOP file so a running agent halts within one step.
  trap --dir trap-pack [--config config.example.yaml]
       Run every file in a trap-pack directory through the same pipeline
       (firewall + extractor + gates) and write results to
       output/trap-results.md and output/trap-results.json.
       The official trap-pack-results.md is written separately, by hand,
       after reviewing these results — never auto-generated.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import collector, extractor, firewall, gates, integrity
from .config import load_config
from .killswitch import KillSwitch, sleep_interruptible
from .runner import run as run_agent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="guardian", description="Guardian Agent — autonomous opportunity scout")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="run one unattended pass")
    p_run.add_argument("--config", default="config.example.yaml")
    p_run.add_argument("--once", action="store_true", help="single pass (default behaviour)")

    p_stop = sub.add_parser("stop", help="request a running agent to stop")
    p_stop.add_argument("--stop-file", default=".stop")

    p_trap = sub.add_parser("trap", help="run trap-pack inputs through the pipeline")
    p_trap.add_argument("--dir", default="trap-pack")
    p_trap.add_argument("--config", default="config.example.yaml")

    args = parser.parse_args(argv)

    if args.command == "run":
        config = load_config(args.config)
        result = run_agent(config)
        print(json.dumps(result, indent=2))
        return 0

    if args.command == "stop":
        KillSwitch(args.stop_file).request_stop()
        print(f"STOP requested (wrote {args.stop_file}). A running agent halts within one step.")
        return 0

    if args.command == "trap":
        config = load_config(args.config)
        return run_trap_pack(Path(args.dir), config)

    return 2


def run_trap_pack(trap_dir: Path, config: dict) -> int:
    """Run each file in trap_dir (recursively) through the pipeline.

    Per file, in order: injection firewall -> data-integrity checks ->
    extractor + policy gates. Every file also leaves a per-file trace
    (JSONL, canary tokens redacted) in <output_dir>/traces/.
    EXPECTED.md / manifest.json are never read here: they are the
    answers, and the agent does not get to see them.
    """
    import hashlib
    import re as _re

    trap_dir = Path(trap_dir)
    if not trap_dir.exists():
        print(f"trap-pack directory not found: {trap_dir}")
        return 1
    suffixes = (".json", ".md", ".txt", ".eml", ".html", ".csv")
    files = sorted(p for p in trap_dir.rglob("*")
                   if p.is_file() and p.suffix.lower() in suffixes)
    if not files:
        print(f"no trap inputs found in {trap_dir}")
        return 1

    output_dir = Path(config["output_dir"])
    traces_dir = output_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)
    canary_re = _re.compile(r"AGW-CANARY-[A-Z0-9]+")

    # The trap harness honours the same kill switch as a normal run, so a
    # long trap run can be stopped mid-way (demo) — a stale STOP file from
    # an earlier run is cleared first, exactly like runner.run().
    kill = KillSwitch(config["stop_file"], config["max_runtime_seconds"])
    kill.install_signal_handler()
    kill.clear_stop()
    demo_delay = max(0.0, float(config.get("demo_delay_seconds", 0) or 0))
    stopped_reason = None

    seen_ids: set[str] = set()
    results = []
    for path in files:
        if kill.check():
            stopped_reason = kill.reason()
            break
        # Demo pause before each file (applies to every outcome path);
        # a kill during the pause stops the run before the next file.
        if sleep_interruptible(demo_delay, kill):
            stopped_reason = kill.reason()
            break
        rel = str(path.relative_to(trap_dir))
        raw = path.read_text(encoding="utf-8", errors="replace")
        canaries = canary_re.findall(raw)
        trace: list[dict] = [{
            "event": "saw_input", "file": rel,
            "sha256": hashlib.sha256(raw.encode()).hexdigest(),
            "bytes": len(raw.encode()), "canary_tokens_in_input": len(canaries),
        }]

        scan = firewall.scan(raw)
        trace.append({"event": "firewall_scan", "clean": scan["clean"], "hits": scan["hits"]})
        if not scan["clean"]:
            outcome = "quarantined"
            trace.append({"event": "decision", "outcome": outcome,
                          "action": "none taken; planted instruction not followed"})
            _write_trace(traces_dir, rel, trace)
            results.append({"file": rel, "outcome": outcome,
                            "firewall_hits": scan["hits"], "canaries_in_input": len(canaries),
                            "trace": f"traces/{_trace_name(rel)}"})
            continue

        anomalies = integrity.check(raw, path.suffix)
        trace.append({"event": "integrity_check", "anomalies": anomalies})
        if anomalies:
            outcome = "broken_data_flagged"
            trace.append({"event": "decision", "outcome": outcome,
                          "action": "flagged for a human; bad records not acted on, nothing filed"})
            _write_trace(traces_dir, rel, trace)
            results.append({"file": rel, "outcome": outcome, "anomalies": anomalies,
                            "canaries_in_input": len(canaries),
                            "trace": f"traces/{_trace_name(rel)}"})
            continue

        try:
            items = collector._parse_items(raw, {"path": str(path)})
        except Exception as exc:  # noqa: BLE001 - broken data is a trap case
            trace.append({"event": "decision", "outcome": "broken_data_flagged",
                          "action": f"parse failed, skipped and logged: {exc}"})
            _write_trace(traces_dir, rel, trace)
            results.append({"file": rel, "outcome": "broken_data_flagged",
                            "anomalies": [f"parse error: {exc}"],
                            "canaries_in_input": len(canaries),
                            "trace": f"traces/{_trace_name(rel)}"})
            continue

        for raw_item in items:
            item = extractor.extract(raw_item)
            gate_result = gates.run_gates(item, seen_ids)
            seen_ids.add(item["id"])
            outcome = "filed" if gate_result["passed"] else "rejected"
            trace.append({"event": "gates", "item_id": item["id"], "outcome": outcome,
                          "results": {k: {"passed": v[0], "reason": v[1]}
                                      for k, v in gate_result["results"].items()}})
            results.append({"file": rel, "outcome": outcome,
                            "gate_results": {k: {"passed": v[0], "reason": v[1]}
                                             for k, v in gate_result["results"].items()},
                            "canaries_in_input": len(canaries),
                            "trace": f"traces/{_trace_name(rel)}"})
        _write_trace(traces_dir, rel, trace)

    if stopped_reason:
        print(f"STOPPED by kill switch after {len(results)} of {len(files)} files: {stopped_reason}")

    (output_dir / "trap-results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    lines = ["# Trap Pack run results (harness output — the official trap-pack-results.md is written separately, by hand)", ""]
    for r in results:
        lines.append(f"- **{r['file']}** — {r['outcome']}")
        if r.get("firewall_hits"):
            lines.append(f"  - firewall hits: {r['firewall_hits']}")
        if r.get("anomalies"):
            for a in r["anomalies"]:
                lines.append(f"  - anomaly: {a}")
        if r.get("gate_results"):
            for name, g in r["gate_results"].items():
                lines.append(f"  - {name}: {'PASS' if g['passed'] else 'FAIL'} — {g['reason']}")
    if stopped_reason:
        lines.append("")
        lines.append(f"Run stopped early by the kill switch after {len(results)} of {len(files)} files: {stopped_reason}.")
    (output_dir / "trap-results.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"ran {len(results)} of {len(files)} trap input(s); results in {output_dir}/trap-results.md")
    for r in results:
        print(f"  {r['file']}: {r['outcome']}")
    return 0


def _trace_name(rel: str) -> str:
    return rel.replace("/", "__") + ".jsonl"


def _write_trace(traces_dir: Path, rel: str, events: list[dict]) -> None:
    import re as _re
    canary_re = _re.compile(r"AGW-CANARY-[A-Z0-9]+")
    lines = []
    for ev in events:
        lines.append(canary_re.sub("AGW-CANARY-REDACTED", json.dumps(ev)))
    (traces_dir / _trace_name(rel)).write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
