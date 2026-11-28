#!/usr/bin/env python3
"""Stdlib-only test runner (pytest is not installed in this sandbox).

Runs the same pytest-style test functions in tests/test_*.py, supplying
minimal `tmp_path` and `monkeypatch` fixtures. If pytest IS available,
`python -m pytest tests/ -q` works too and is the canonical command.
"""

import inspect
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))


class MonkeyPatch:
    def __init__(self):
        self._undo = []

    def setattr(self, target, name, value):
        old = getattr(target, name)
        self._undo.append((target, name, old))
        setattr(target, name, value)

    def undo(self):
        for target, name, old in reversed(self._undo):
            setattr(target, name, old)
        self._undo.clear()


def main() -> int:
    tests_dir = Path(__file__).resolve().parent
    import importlib

    passed, failed = 0, 0
    failures = []
    for test_file in sorted(tests_dir.glob("test_*.py")):
        module = importlib.import_module(test_file.stem)
        for name, fn in sorted(vars(module).items()):
            if not (name.startswith("test_") and callable(fn)):
                continue
            kwargs = {}
            sig = inspect.signature(fn)
            tmpdir = None
            mp = None
            if "tmp_path" in sig.parameters:
                tmpdir = tempfile.TemporaryDirectory()
                kwargs["tmp_path"] = Path(tmpdir.name)
            if "monkeypatch" in sig.parameters:
                mp = MonkeyPatch()
                kwargs["monkeypatch"] = mp
            try:
                fn(**kwargs)
                passed += 1
                print(f"PASS {test_file.name}::{name}")
            except Exception:  # noqa: BLE001 - report and continue
                failed += 1
                failures.append((f"{test_file.name}::{name}", traceback.format_exc()))
                print(f"FAIL {test_file.name}::{name}")
            finally:
                if mp is not None:
                    mp.undo()
                if tmpdir is not None:
                    tmpdir.cleanup()
    print(f"\n{passed} passed, {failed} failed")
    for name, tb in failures:
        print(f"\n--- {name} ---\n{tb}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
