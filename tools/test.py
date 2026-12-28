"""Run tests against the same staged modules and worker layout as the game."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "build" / ".eye_inside_next/runtime/backend"

if __name__ == "__main__":
    if not (RUNTIME / "server.py").is_file():
        raise SystemExit("Build the local runtime first with python tools/build.py --all")
    sys.path.insert(0, str(RUNTIME))
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    report = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(not report.wasSuccessful())
