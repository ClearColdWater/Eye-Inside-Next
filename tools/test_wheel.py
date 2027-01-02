"""Install, exercise and uninstall the distribution offline in a fresh venv."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import venv

from packaging.tags import sys_tags
from packaging.utils import parse_wheel_filename

from build_wheel import BASE, NAME, VERSION_PY, build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=build.ROOT / "dist")
    args = parser.parse_args()
    supported = set(sys_tags())
    wheels = [path for path in args.dist.glob(f"{BASE}-*.whl")
              if parse_wheel_filename(path.name)[3] & supported]
    if len(wheels) != 1:
        raise SystemExit(f"Expected one compatible {BASE} wheel in dist/, found {wheels}")
    with tempfile.TemporaryDirectory(prefix="Eye wheel ") as folder:
        work = Path(folder)
        env = work / "Python 测试"
        venv.create(env, with_pip=True)
        python = env / ("Scripts/python.exe" if build.WINDOWS else "bin/python")
        clean = dict(os.environ, PATH=str(Path(os.environ["SystemRoot"]) / "System32")
                     if build.WINDOWS else "", PIP_CONFIG_FILE=os.devnull)
        for key in ("PYTHONPATH", "PYTHONHOME", "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"):
            clean.pop(key, None)

        def run(*args):
            subprocess.run([python, "-I", *args], cwd=work, env=clean, check=True, timeout=120)

        wheel = Path(shutil.copy2(wheels[0], work))
        pip = ["-m", "pip", "--isolated", "--disable-pip-version-check"]
        run(*pip, "install", "--no-index", "--no-deps", "--no-cache-dir", wheel)
        run(*pip, "check")
        smoke = shutil.copy2(build.ROOT / "tests/wheel_smoke.py", work)
        run(smoke, NAME, VERSION_PY, json.dumps(build.CORES))
        run(*pip, "uninstall", "-y", NAME)
        if any(env.rglob("eye_inside")) or any(env.rglob(f"{BASE}.dist-info")):
            raise SystemExit("Uninstall left package files behind")
    print(f"Verified offline installation, sampling and removal of {wheel.name}")


if __name__ == "__main__":
    main()
