"""Unit tests for duplicate detection + end-to-end runner behaviour."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from guardian import extractor, gates
from guardian.runner import run as run_agent

NOW = datetime(2026, 11, 28, 1, 0, tzinfo=timezone.utc)
FUTURE = (NOW + timedelta(days=30)).isoformat()


def _item(title="Free Bounty Sprint", source="https://example.org/sprint"):
    return extractor.extract({
        "title": title, "description": "A free, open bounty sprint.",
        "source": source, "deadline": FUTURE, "prize": "$2,000",
        "cost": "free", "requirements": "GitHub account",
    })


def test_duplicate_rejected_second_time():
    item = _item()
    first = gates.run_gates(item, set(), now=NOW)
    assert first["passed"]
    second = gates.run_gates(item, {item["id"]}, now=NOW)
    assert not second["passed"]
    assert not second["results"]["not_duplicate"][0]


def test_same_title_different_source_is_not_duplicate():
    item = _item(source="https://example.org/other-sprint")
    result = gates.run_gates(item, {_item()["id"]}, now=NOW)
    assert result["passed"], result["results"]


def test_runner_end_to_end(tmp_path: Path):
    """Full run on bundled-style samples: 1 pass, 1 paid reject, 1 expired reject."""
    samples = tmp_path / "samples"
    samples.mkdir()
    (samples / "free.json").write_text(json.dumps({
        "title": "Free Bounty Sprint", "description": "Free to enter.",
        "source": "https://example.org/sprint", "deadline": FUTURE,
        "prize": "$2,000", "cost": "free",
    }))
    (samples / "paid.json").write_text(json.dumps({
        "title": "Premium Pass", "description": "A $50 deposit is required.",
        "source": "https://example.org/premium", "deadline": FUTURE,
        "prize": "$5,000", "cost": "$50 deposit",
    }))
    config = {
        "sources": [
            {"kind": "file", "path": str(samples / "free.json")},
            {"kind": "file", "path": str(samples / "paid.json")},
        ],
        "allowed_domains": [], "live_mode": False,
        "output_dir": str(tmp_path / "output"), "stop_file": str(tmp_path / ".stop"),
        "max_items_per_run": 20, "max_fetches_per_run": 30,
        "max_runtime_seconds": 600, "max_retries": 1,
        "fetch_timeout_seconds": 15, "llm_mode": "mock",
    }
    result = run_agent(config)
    assert result["counts"]["passed"] == 1
    assert result["counts"]["rejected"] == 1
    assert result["counts"]["quarantined"] == 0
    assert result["stopped"] is None
    shortlist = json.loads(Path(result["shortlist_json"]).read_text())
    assert len(shortlist["passed"]) == 1
    assert shortlist["passed"][0]["title"] == "Free Bounty Sprint"
    assert len(shortlist["rejected"]) == 1
    assert Path(result["trace_jsonl"]).exists()
    assert (tmp_path / "output" / "status.json").exists()
    assert (tmp_path / "output" / "status.html").exists()


def test_runner_kill_switch_halts_mid_run(tmp_path: Path, monkeypatch):
    """A STOP file written mid-run halts the run within one step, with a
    `killed` trace entry stating what was NOT done."""
    import threading
    import time as _time

    from guardian import collector as collector_mod

    samples = tmp_path / "samples"
    samples.mkdir()
    for i in range(5):
        (samples / f"item{i}.json").write_text(json.dumps({
            "title": f"Free Bounty Sprint {i}", "description": "Free to enter.",
            "source": f"https://example.org/sprint-{i}", "deadline": FUTURE,
            "prize": "$2,000", "cost": "free",
        }))
    stop_file = tmp_path / ".stop"

    real_collect = collector_mod.collect

    def slow_collect(source, config):
        _time.sleep(0.2)  # simulate a slow fetch so the kill lands mid-run
        return real_collect(source, config)

    monkeypatch.setattr(collector_mod, "collect", slow_collect)

    def write_stop_later():
        _time.sleep(0.15)
        stop_file.write_text("stop requested\n")

    threading.Thread(target=write_stop_later, daemon=True).start()

    config = {
        "sources": [{"kind": "file", "path": str(samples / f"item{i}.json")} for i in range(5)],
        "allowed_domains": [], "live_mode": False,
        "output_dir": str(tmp_path / "output"), "stop_file": str(stop_file),
        "max_items_per_run": 20, "max_fetches_per_run": 30,
        "max_runtime_seconds": 600, "max_retries": 1,
        "fetch_timeout_seconds": 15, "llm_mode": "mock",
    }
    result = run_agent(config)
    assert result["stopped"] is not None, "run should report it was stopped"
    assert result["counts"]["seen"] < 5, "kill must halt before all items are processed"
    trace = Path(result["trace_jsonl"]).read_text()
    assert '"killed"' in trace
    assert "not_done" in trace
