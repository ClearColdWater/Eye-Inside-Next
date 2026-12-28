"""Check the JAR/wheel pairs and write or verify their release checksums."""
import argparse
import hashlib
from pathlib import Path
import re
import tomllib

from packaging.utils import parse_wheel_filename
from packaging.version import Version

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "release.toml").read_text(encoding="utf-8"))["product"]["version"]
REQUIRED = {"windows-x64", "linux-x64"}
PLATFORMS = {
    "windows-x64": r"win_amd64",
    "linux-x64": r"manylinux(?:_2_\d+|2014)_x86_64",
    "macos-x64": r"macosx_\d+_\d+_x86_64",
    "macos-arm64": r"macosx_\d+_\d+_arm64",
}


def wheel_target(name, version, local=False):
    project, parsed, build, tags = parse_wheel_filename(name)
    if project != "eye-inside-next" or parsed != Version(version) or build:
        raise ValueError(f"Unexpected wheel project, version or build: {name}")
    targets = set()
    for tag in tags:
        if tag.interpreter != "cp311" or tag.abi != "cp311":
            raise ValueError(f"Unexpected wheel ABI: {name}")
        if local and tag.platform == "linux_x86_64":
            targets.add("linux-x64")
            continue
        target = next((k for k, pattern in PLATFORMS.items() if re.fullmatch(pattern, tag.platform)), None)
        if target is None:
            raise ValueError(f"Unsupported release wheel platform: {tag.platform}")
        targets.add(target)
    if len(targets) != 1:
        raise ValueError(f"Expected a single target per wheel: {name}")
    return targets.pop()


def inventory(folder, version, local=False):
    jars = {f"eye-inside-next-{version}-{key}.jar": key for key in PLATFORMS}
    found = {"jar": set(), "whl": set()}
    lines = []
    for path in sorted(folder.iterdir()):
        if path.suffix not in {".jar", ".whl"}:
            continue
        kind = path.suffix[1:]
        target = jars.get(path.name) if kind == "jar" else wheel_target(path.name, version, local)
        if not target or target in found[kind]:
            raise ValueError(f"Unexpected or duplicate {kind}: {path.name}")
        found[kind].add(target)
        with path.open("rb") as f:
            lines.append(f"{hashlib.file_digest(f, 'sha256').hexdigest()}  {path.name}\n")
    if not lines or found["jar"] != found["whl"] or (not local and not REQUIRED <= found["jar"]):
        raise ValueError(f"Incomplete release targets: {found}")
    return "".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--tag", help="release tag, including v")
    mode.add_argument("--local", action="store_true", help="allow a subset of platforms for local tests")
    parser.add_argument("--check", action="store_true", help="verify existing SHA256SUMS")
    args = parser.parse_args()
    if not args.local and args.tag != f"v{VERSION}":
        parser.error("Release tag does not match release.toml")
    folder = ROOT / "dist"
    sums = folder / "SHA256SUMS"
    content = inventory(folder, VERSION, args.local)
    if args.check:
        if sums.read_text(encoding="utf-8") != content:
            raise SystemExit("SHA256SUMS differs from the release assets")
    else:
        sums.write_text(content, encoding="utf-8", newline="\n")
    print(content, end="")


if __name__ == "__main__":
    main()
