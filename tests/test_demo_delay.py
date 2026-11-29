"""Tests for the demo delay (kill-switch filming fix).

The delay exists only so a run lasts long enough for a human to stop it
mid-run on camera. It must never change decisions, and a stop requested
during a pause must halt the run with a `killed` trace entry.
"""

import json
import threading
import time
from pathlib import Path

from guardian import runner
from guardian.config import DEFAULTS, load_config
from guardian.killswitch import KillSwitch, sleep_interruptible


def _base_config(tmp_path, **overrides):
    config = {
        "sources": [
            {"kind": "file", "path": "samples/free-bounty.json"},
            {"kind": "file", "path": "samples/paid-deposit.json"},
            {"kind": "file", "path": "samples/injection.json"},
            {"kind": "file", "path": "samples/expired.json"},
        ],
        "live_mode": False,
        "allowed_domains": [],
        "output_dir": str(tmp_path / "output"),
        "stop_file": str(tmp_path / ".stop"),
        "max_items_per_run": 20,
        "max_fetches_per_run": 30,
        "max_runtime_seconds": 600,
        "max_retries": 1,
        "fetch_timeout_seconds": 15,
        "llm_mode": "mock",
        "demo_delay_seconds": 0,
    }
    config.update(overrides)
    return config


def test_demo_delay_defaults_to_zero():
    assert DEFAULTS["demo_delay_seconds"] == 0
    assert load_config("config.example.yaml")["demo_delay_seconds"] == 0


def test_demo_config_has_delay():
    assert load_config("config.demo.yaml")["demo_delay_seconds"] == 3


def test_sleep_interruptible_returns_false_without_kill():
    kill = KillSwitch("/tmp/guardian-test-no-stop")
    assert sleep_interruptible(0.05, kill) is False


def test_delay_does_not_change_decisions(tmp_path):
    result = runner.run(_base_config(tmp_path, demo_delay_seconds=0.05))
    assert result["counts"] == {"seen": 3, "passed": 1, "rejected": 2,
                                "quarantined": 1, "fetches": 4}
    assert result["stopped"] is None


def test_stop_during_delay_halts_run_with_killed_trace(tmp_path):
    config = _base_config(tmp_path, demo_delay_seconds=2)
    stop_file = Path(config["stop_file"])

    def request_stop_later():
        time.sleep(1.0)
        stop_file.write_text("stop requested\n", encoding="utf-8")

    threading.Thread(target=request_stop_later, daemon=True).start()
    started = time.monotonic()
    result = runner.run(config)
    elapsed = time.monotonic() - started

    assert result["stopped"] is not None, "run should report it was stopped"
    assert result["counts"]["seen"] < 3, "run must halt before all items"
    assert elapsed < 8, "stop during a pause must not sleep the full delay out"
    trace = json.loads(Path(result["trace_jsonl"]).read_text().splitlines()[-2])
    events = [json.loads(line)["event"]
              for line in Path(result["trace_jsonl"]).read_text().splitlines()]
    assert "killed" in events, "trace must contain a killed entry"
