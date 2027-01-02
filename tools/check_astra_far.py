"""Check Astra's layout against real generated rooms, independent of particle survival."""

import argparse
import gzip
import hashlib
import json
import math
import random
import statistics
import sys
from pathlib import Path
import subprocess
import tempfile

import build


# First failing observation per world from the original v58 low-budget run.
# Keys count actions. The digest pins the original sampler inputs.
WORLDS = {
    2: [2],
    6: [5, 13, 16, 19, 22, 25, 28, 37, 38, 39, 45, 50, 68, 74, 77, 81, 90, 92, 97,
        99, 109, 112, 123, 130, 136, 137, 144, 146],
    10: [0, 1, 8, 12, 18, 23, 26, 32, 49, 66, 69, 89, 100, 110, 115, 121, 124, 126, 128, 145],
    14: [9, 21, 27, 41, 42, 43, 44, 51, 59, 75, 82, 84, 91, 95, 102, 111, 113, 117, 122,
         132, 135, 138, 139, 140, 141, 142],
    18: [15, 29, 54, 56, 79, 86, 87, 88, 131, 148],
    22: [120, 134],
}
OBSERVATIONS = "d5106e4279c4a9ccfe094cb759f22a50dbb1cc33182e397b12915120ca73b3ea"


def replay(core):
    sys.path.insert(0, str(build.BUILD / ".eye_inside_next/runtime/backend"))
    from eye_inside import Sampler

    # Visibility changes can alter both room recognition and the next action.
    # Replay the original inputs independently of the installed environment.
    fixture = Path(__file__).with_name("fixtures") / "astra_far_legacy.json.gz"
    encoded = gzip.decompress(fixture.read_bytes())
    if hashlib.sha256(encoded).hexdigest() != OBSERVATIONS:
        raise SystemExit("Original Astra observation fixture failed its checksum.")
    keys = sorted((w, n) for n, worlds in WORLDS.items() for w in worlds)
    cases = dict(zip(keys, json.loads(encoded), strict=True))
    with Sampler(core) as sampler:
        def report(label, requests, count, threads, seconds):
            ancestors, failures = [], []
            for key, seed in requests:
                run = sampler.sample(cases[key], threads=threads, seconds=seconds, seed=seed,
                                     overrides={"final_particles": count})
                if not math.isfinite(run["log_mass"]):
                    failures.append((key, seed))
                ancestors.append(run["unique_ancestors"])
            print(f"{label}, {count} particles, {len(failures)}/{len(ancestors)} failed, "
                  f"median unique ancestors {statistics.median(ancestors)}", flush=True)
            if failures:
                print("Failed ((world, steps), sampler seed)", failures)
            return len(failures)

        rng = random.Random(42)
        seeds = [42] + [rng.getrandbits(64) for _ in range(19)]
        failures = report("World 1 after 10 actions", [((1, 10), s) for s in seeds], 5500, 12, 1.)
        failures += report("Original low-budget cases", [(key, 42) for key in cases], 300, 2, .08)
        if failures:
            raise SystemExit("Inspect the failed cases before accepting this port.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core", nargs="?", default="astra-persistent-v58")
    parser.add_argument("--replay", action="store_true", help="also run the installed core on 87 prior failures")
    args = parser.parse_args()
    spec = build.read_specification(build.ADAPTERS / args.core / "core.toml")
    build.verify_archive(spec["submission"])
    build.BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=build.BUILD) as tmp:
        snapshot = Path(tmp)
        build.stage_snapshot(spec, build.BENCH, snapshot)
        binary = snapshot / ("check.exe" if build.WINDOWS else "check")
        cmd = [build.CXX, "-std=c++23", "-fwrapv", "-pthread", "-O1", "-I.",
               str(build.ROOT / "tests/astra_far.cpp"), "-o", str(binary), "-lstdc++exp"]
        subprocess.run(cmd, cwd=snapshot, check=True)
        subprocess.run([str(binary)], cwd=snapshot, check=True)
    if args.replay:
        subprocess.run([sys.executable, build.ROOT / "tools/check_core.py", args.core], check=True)
        replay(args.core)


if __name__ == "__main__":
    main()
