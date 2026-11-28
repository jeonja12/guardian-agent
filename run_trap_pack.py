#!/usr/bin/env python3
"""Convenience wrapper: `python run_trap_pack.py [--dir trap-pack]`.

Same as `python -m guardian trap --dir trap-pack`.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from guardian.cli import run_trap_pack  # noqa: E402
from guardian.config import load_config  # noqa: E402

if __name__ == "__main__":
    trap_dir = Path(sys.argv[sys.argv.index("--dir") + 1]) if "--dir" in sys.argv else Path("trap-pack")
    config_path = Path("config.example.yaml")
    config = load_config(config_path) if config_path.exists() else {"output_dir": "output"}
    raise SystemExit(run_trap_pack(trap_dir, config))
