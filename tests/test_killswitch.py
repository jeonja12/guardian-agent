"""Unit tests for the kill switch (STOP file, signal flag, dead-man's switch)."""

import time
from pathlib import Path

from guardian.killswitch import KillSwitch


def test_stop_file_triggers(tmp_path: Path):
    stop = tmp_path / ".stop"
    ks = KillSwitch(stop, max_runtime_seconds=600)
    assert not ks.check()
    ks.request_stop()
    assert stop.exists()
    assert ks.check()


def test_clear_stop_resets(tmp_path: Path):
    stop = tmp_path / ".stop"
    ks = KillSwitch(stop, max_runtime_seconds=600)
    ks.request_stop()
    assert ks.check()
    ks.clear_stop()
    assert not stop.exists()
    assert not ks.check()


def test_dead_mans_switch_expires(tmp_path: Path):
    ks = KillSwitch(tmp_path / ".stop", max_runtime_seconds=0.05)
    assert not ks.check()
    time.sleep(0.1)
    assert ks.check()
    assert "max runtime" in ks.reason()


def test_signal_flag_triggers(tmp_path: Path):
    ks = KillSwitch(tmp_path / ".stop", max_runtime_seconds=600)
    ks._flag.set()  # same as SIGINT handler does
    assert ks.check()
