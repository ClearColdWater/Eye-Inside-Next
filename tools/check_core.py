"""Check one registered core against the local build and sample a real observation."""

import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

import build


def verify_resources(source, installed):
    # The worker reads relative to its own bin-* directory. A DLL can still
    # load and return a posterior when an optional lookup table is missing.
    expected = dict(build.file_digests(source))
    actual = dict(build.file_digests(installed))
    for name in sorted(expected.keys() | actual.keys()):
        if expected.get(name) != actual.get(name):
            issue = "missing" if name not in actual else "unexpected" if name not in expected else "changed"
            raise SystemExit(f"Runtime file {issue}: {installed / name}")
    return len(expected)


def verify_package(core, spec):
    source = spec["submission"]
    if not (source / "submission.hpp").is_file():
        raise SystemExit(f"Missing submission.hpp in {source}")
    if source.is_relative_to(build.ROOT / "submissions"):
        build.verify_archive(source)
    manifest = core.binary.parent.parent / "manifest.json"
    key = build.core_key(spec, build.common_key(build.BENCH))
    if (any(getattr(core, k) != spec[k] for k in ("id", "name", "version"))
            or json.loads(manifest.read_bytes())["build"] != key):
        raise SystemExit(f"Stale installation. Run python tools/build.py --core {core.id}")
    revision = "bin-" + build.digest(key, core.binary)[:24]
    if core.binary.parent.name != revision:
        raise SystemExit(f"Binary does not match its build: {core.binary}")
    installed = core.binary.parent / "submission"
    if spec.get("overlay"):
        with tempfile.TemporaryDirectory(dir=build.BUILD) as temp:
            staged = Path(temp) / "submission"
            build.stage_submission(spec, staged)
            return verify_resources(staged, installed)
    return verify_resources(source, installed)


def verify_preview(sampler, nodes, seconds):
    from eye_inside.settings import valid

    fields = {f["key"]: f for f in sampler.core.fields}
    values = sampler.preview(nodes, seconds=seconds, threads=2)
    if fields.keys() != values.keys() or len(fields) != len(sampler.core.fields):
        raise SystemExit("Preview fields differ from the installed schema")
    for key, field in fields.items():
        if not valid(field, values[key]):
            raise SystemExit(f"Invalid preview for {key}: {values[key]}")
        if field["auto"]:
            if field["default"] is not None or not field.get("auto_description"):
                raise SystemExit(f"Invalid Auto declaration for {key}")
        elif values[key] != field["default"]:
            raise SystemExit(f"Fixed default differs from preview for {key}")
    if sampler.preview(nodes, seconds=seconds, threads=2, overrides=values) != values:
        raise SystemExit("Preview changed when reapplying the resolved settings")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core", help="registered adapter ID, e.g. astra-persistent-v58")
    args = parser.parse_args()
    runtime = build.BUILD / ".eye_inside_next/runtime/backend"
    if not (runtime / "server.py").is_file():
        raise SystemExit("Build the local runtime with python tools/build.py --all first")
    sys.path.insert(0, str(runtime))
    from eye_inside import Sampler, ShortSightedEnvironment, discover_cores, generate_stronghold

    core = discover_cores().get(args.core)
    if core is None:
        raise SystemExit(f"Core not installed: {args.core}")
    path = build.ADAPTERS / core.id / "core.toml"
    if not path.is_file():
        raise SystemExit(f"Missing adapter: {path}")
    count = verify_package(core, build.read_specification(path))
    print(f"{build.versioned_name(core.name, core.version)} ({core.id}): build and {count} packaged files verified")

    env = ShortSightedEnvironment(generate_stronghold(42, -7, 9))
    env.step(42000000294)
    observation = env.get_observation()
    nodes = len(observation["nodes"])
    with Sampler(core) as sampler:
        for size, seconds in ((nodes, 0.5), (32, 0.51), (64, 2.0)):
            verify_preview(sampler, size, seconds)
        run = sampler.sample(observation, seconds=0.5, threads=2, seed=42)
    rounds = run["rounds"]
    if (not rounds or run["particles"] != rounds[-1] or rounds[-1] < 256
            or min(rounds) < 16 or len(run["round_seeds"]) != len(rounds)):
        raise SystemExit(f"Invalid round diagnostics: {rounds}")
    probabilities = run["probabilities"]
    if (not run["population"] or not math.isfinite(run["log_evidence"])
            or len(probabilities) != nodes or not math.isclose(probabilities[0], 1.0)
            or not all(0 <= p <= 1 + 1e-12 for p in probabilities)):
        raise SystemExit("The test observation produced no usable posterior")
    print(f"{len(core.fields)} settings verified. Sample: {nodes} nodes, targets {rounds}, "
          f"population {run['population']}, log evidence {run['log_evidence']:.6g}")


if __name__ == "__main__":
    main()
