"""Reproduce a local sight-reports.jsonl entry against the staged environment."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "build/.eye_inside_next/runtime/backend"))
from eye_inside import FarSightedEnvironment, generate_stronghold
from eye_inside.environments import apply_event
from eye_inside.floor_map import far_sighted_map


def replay(report, overrides):
    world = generate_stronghold(int(report["worldSeed"]), report["chunkX"], report["chunkZ"])
    cfg = {k: float(v) for k, v in report["settings"].items()}
    env = FarSightedEnvironment(world, cfg | overrides, report["stop_at_portal"])
    entered = {42}
    # Keep older reports usable. New captures pair the acknowledged event
    # stream with its map, including any inferred entries from Allow Wormholes.
    for event in report.get("applied_events", report["events"]):
        key, kind = int(event["hash"]), event["kind"]
        if kind == "ENTER" and key in entered:
            continue
        apply_event(env, world, kind, key)
        if kind == "ENTER":
            entered.add(key)
    return env


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--line", type=int, default=-1, help="One-based record number, default last")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    args = parser.parse_args()
    overrides = {}
    for pair in args.set:
        key, value = pair.split("=", 1)
        overrides[key] = float(value)
    lines = args.file.read_text(encoding="utf8").splitlines()
    if not lines or args.line == 0 or args.line < -1 or args.line > len(lines):
        parser.error("Missing report line")
    report = json.loads(lines[args.line-1 if args.line > 0 else -1])
    env = replay(report, overrides)
    view = far_sighted_map(env)
    saved = {key: value.lower() for key, value in report["map_view"].items()}
    changed = {k: [saved.get(k), view.get(k)] for k in sorted(saved.keys() | view.keys())
               if saved.get(k) != view.get(k)}
    result = dict(room=report["room"], differences=changed, map_view=view,
                  actions=dict(zip(env.get_action_frontiers_ancestry_hash(),env.get_action_types())),
                  observation=env.get_observation())
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
