"""Synchronize Reforged -> standalone Bench -> the pinned Next working tree."""
import argparse
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
FILES = ("AbstractStrongholdEnvironment.hpp", "ShortSightedEnvironment.hpp",
         "SightGeometry.hpp", "FarSightedEnvironment.hpp")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reforged", type=Path, default=ROOT.parent / "Eye Belief Reforged")
    parser.add_argument("--bench", type=Path, default=ROOT.parent / "Eye-Belief-Bench")
    parser.add_argument("--write", action="store_true", help="copy the four shared headers")
    args = parser.parse_args()
    paths = (args.reforged / "src/env", args.bench / "env", ROOT / "bench/env")
    different = []
    for source, target in zip(paths, paths[1:]):
        for name in FILES:
            src, dst = source / name, target / name
            if dst.is_file() and src.read_text(encoding="utf8") == dst.read_text(encoding="utf8"):
                continue
            if args.write:
                shutil.copyfile(src, dst)
            else:
                different.append(str(dst))
    if different:
        raise SystemExit("Environment headers differ\n" + "\n".join(different))


if __name__ == "__main__":
    main()
