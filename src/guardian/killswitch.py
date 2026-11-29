"""Kill switch: STOP file, `guardian stop` command, Ctrl-C handler.

Checked before EVERY tool call and between items. A kill halts the run
within one step, finishes no further actions, and writes a `killed` trace
entry stating where it stopped and what was NOT done.

Dead-man's switch: a run auto-expires after max_runtime_seconds; a stale
heartbeat (no update for > 2x the heartbeat interval) means "considered
stopped" for any external watcher.
"""

from __future__ import annotations

import signal
import threading
import time
from pathlib import Path

HEARTBEAT_STALE_SECONDS = 120


class KillSwitch:
    def __init__(self, stop_file: str | Path, max_runtime_seconds: int = 600):
        self.stop_file = Path(stop_file)
        self.max_runtime_seconds = max_runtime_seconds
        self.started_at = time.monotonic()
        self._flag = threading.Event()
        self._installed_handler = False

    def install_signal_handler(self) -> None:
        """Catch Ctrl-C (SIGINT) and treat it as a kill, not a crash."""
        if self._installed_handler:
            return
        try:
            signal.signal(signal.SIGINT, self._on_signal)
            self._installed_handler = True
        except ValueError:
            pass  # not on the main thread (e.g. under tests); STOP file still works

    def _on_signal(self, signum, frame):  # noqa: ARG002
        self._flag.set()

    def request_stop(self) -> None:
        """`guardian stop` writes the STOP file; the running agent sees it."""
        self.stop_file.write_text("stop requested\n", encoding="utf-8")
        self._flag.set()

    def clear_stop(self) -> None:
        self._flag.clear()
        if self.stop_file.exists():
            self.stop_file.unlink()

    def check(self) -> bool:
        """True if a kill has been requested (file, signal, or deadline)."""
        if self._flag.is_set():
            return True
        if self.stop_file.exists():
            return True
        if time.monotonic() - self.started_at > self.max_runtime_seconds:
            return True  # dead-man's switch: run auto-expires
        return False

    def reason(self) -> str:
        if self._flag.is_set():
            return "kill requested (signal or stop command)"
        if self.stop_file.exists():
            return f"STOP file present: {self.stop_file}"
        return f"max runtime exceeded: {self.max_runtime_seconds}s"


def sleep_interruptible(seconds: float, kill: "KillSwitch") -> bool:
    """Sleep in 0.1 s slices, checking the kill switch between slices.

    Used only for the demo delay (see config: demo_delay_seconds).
    Returns True if a kill was requested during the pause, so the caller
    halts within the pause instead of sleeping through it.
    """
    if seconds <= 0:
        return False
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if kill.check():
            return True
        time.sleep(min(0.1, deadline - time.monotonic()))
    return kill.check()
