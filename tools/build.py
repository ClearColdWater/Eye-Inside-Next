"""Build and install the backend with the same CPython that will launch it."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import platform
import zipfile
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import tomllib

import pybind11

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
ADAPTERS = ROOT / "adapters"
BENCH = ROOT / "bench"
RELEASE = tomllib.loads((ROOT / "release.toml").read_text(encoding="utf-8"))
CORES = RELEASE["cores"]
BUNDLED = CORES["bundled"]
if CORES["default"] not in BUNDLED or len(set(BUNDLED)) != len(BUNDLED):
    raise SystemExit("Expected unique bundled IDs including the default core")
WINDOWS = os.name == "nt"
MAC = sys.platform == "darwin"
ARCH = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine().lower())
PLATFORM = ("windows" if WINDOWS else "macos" if MAC else "linux") + "-" + str(ARCH)
PYTHON = f"{sys.version_info.major}.{sys.version_info.minor}"
SUFFIX = ".pyd" if WINDOWS else ".so"
CXX = os.environ.get("CXX", "g++")
FLAGS = ["-std=c++23", "-O3", "-DNDEBUG", "-fwrapv", "-pthread",
         "-shared", "-s", "-I" + pybind11.get_include(), "-I" + sysconfig.get_path("include"),
         "-Icpp"]
LINK = ["-lstdc++exp"]
if WINDOWS:
    LINK += ["-static", "-L" + str(Path(sys.base_prefix) / "libs"),
             f"-lpython{sys.version_info.major}{sys.version_info.minor}"]
else:
    FLAGS += ["-fPIC", "-fvisibility=hidden"]
    LINK += ["-static-libstdc++", "-static-libgcc"]
    if MAC:
        FLAGS[FLAGS.index("-shared")] = "-bundle"
        FLAGS.remove("-s")
        LINK += ["-undefined", "dynamic_lookup"]


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    which = p.add_mutually_exclusive_group()
    which.add_argument("--all", action="store_true", help="compile every adapters/*/core.toml (default)")
    which.add_argument("--bundled", action="store_true", help="build the release.toml selection only")
    which.add_argument("--core", action="append", help="registered folder name or path to core.toml")
    which.add_argument("--submission", type=Path, help="standalone submission/ directory")
    p.add_argument("--id", help="stable ID for --submission")
    p.add_argument("--name", help="display name for --submission")
    p.add_argument("--version", default="local")
    p.add_argument("--settings", type=Path, help="optional adapter for --submission")
    p.add_argument("--bench-dir", type=Path, default=BENCH,
                   help="benchmark, sampler and env sources (default: bench/). Does not select a submission")
    p.add_argument("--minecraft-dir", type=Path, default=BUILD,
                   help="write a development runtime in <dir>/.eye_inside_next (defaults to local build/)")
    p.add_argument("--jar", type=Path, help="also install this remapped mod jar into <dir>/mods")
    p.add_argument("--package-core", action="store_true",
                   help="write a standalone core ZIP to dist/ without installing the backend")
    p.add_argument("--force", action="store_true", help="recompile even when inputs are unchanged")
    args = p.parse_args()
    if args.package_core and (args.jar or args.minecraft_dir != BUILD):
        p.error("--package-core does not install to a game directory")
    if args.submission and not args.id:
        p.error("--submission requires --id")
    if not args.submission and (args.settings or args.id or args.name):
        p.error("--settings, --id and --name require --submission")
    return args


def specifications(args):
    if args.submission:
        yield dict(id=args.id, name=args.name or args.id, version=args.version,
                   submission=args.submission.resolve(), settings=args.settings and args.settings.resolve())
        return
    if args.bundled:
        paths = [ADAPTERS / core_id / "core.toml" for core_id in BUNDLED]
    elif args.core:
        paths = []
        for selected in args.core:
            path = Path(selected)
            if not path.exists():
                path = ADAPTERS / selected
            paths.append(path / "core.toml" if path.is_dir() else path)
    else:
        paths = sorted(ADAPTERS.glob("*/core.toml"))
    for path in paths:
        spec = read_specification(path)
        if spec["id"] in BUNDLED and path.resolve() != (ADAPTERS / spec["id"] / "core.toml").resolve():
            raise SystemExit(f"Reserved bundled ID: {spec['id']}")
        yield spec


def read_specification(path):
    info = tomllib.loads(path.read_text(encoding="utf-8"))
    submission = (path.parent / info["submission"]).resolve()
    settings = (path.parent / info["settings"]).resolve() if info.get("settings") else None
    overlay = (path.parent / info["overlay"]).resolve() if info.get("overlay") else None
    return dict(id=info["id"], name=info["name"], version=info["version"],
                submission=submission, settings=settings, overlay=overlay)


def versioned_name(name, version):
    suffix = f" {version}"
    return name if name.endswith(suffix) else name + suffix


def compile_module(source, target, includes, settings=None):
    cmd = [CXX, *FLAGS, "-I" + str(includes)]
    if settings:
        cmd.append(f'-DEYE_SETTINGS="{settings.as_posix()}"')
    print("Compiling", source.relative_to(ROOT), flush=True)
    subprocess.run([*cmd, str(source), "-o", str(target), *LINK], check=True, cwd=ROOT)
    if MAC:
        libs = subprocess.check_output(["otool", "-L", str(target)], text=True).splitlines()[1:]
        for line in libs:
            if not line.strip().startswith(("/usr/lib/", "/System/Library/")):
                raise SystemExit(f"Non-system macOS dependency: {line.strip()}")


def file_digests(directory):
    for path in sorted(p for p in directory.rglob("*") if p.is_file()):
        with path.open("rb") as f:
            yield path.relative_to(directory).as_posix(), hashlib.file_digest(f, "sha256").digest()


def verify_archive(submission):
    # Keep checksums outside the submitted tree so they never enter the benchmark.
    sums = submission.parent / "SHA256SUMS"
    if not sums.is_file():
        raise SystemExit(f"Missing archive inventory: {sums}")
    expected = sums.read_text(encoding="utf-8").splitlines()
    actual = [f"{value.hex()}  submission/{name}" for name, value in file_digests(submission)]
    if sorted(expected) != sorted(actual):
        different = sorted(set(expected) ^ set(actual))
        detail = different[0] if different else "duplicate checksum"
        raise SystemExit(f"Submission differs from {sums}: {detail}")


def digest(*items):
    h = hashlib.sha256()
    for item in items:
        if isinstance(item, Path):
            if item.is_dir():
                for name, value in file_digests(item):
                    h.update(name.encode())
                    h.update(value)
            else:
                h.update(hashlib.sha256(item.read_bytes()).digest())
        else:
            h.update(str(item).encode())
        h.update(b"\0")
    return h.hexdigest()


def publish(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.read_bytes() == data:
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


def write_json(path, data):
    publish(path, (json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode())


def build_environment(bench, output, common, force):
    dest = output / "eye_inside"
    target = dest / ("_environment" + SUFFIX)
    stamp = dest / "environment.json"
    key = digest(common, ROOT / "cpp/environment")
    if not force and target.is_file() and stamp.is_file() and json.loads(stamp.read_bytes())["build"] == key:
        return
    with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
        module = Path(tmp) / target.name
        compile_module(ROOT / "cpp/environment/module.cpp", module, bench)
        subprocess.run([sys.executable, "-c", "import _environment as e; e.hardware_threads()"],
                       check=True, cwd=tmp)
        publish(target, module.read_bytes())
        write_json(stamp, {"build": key})


def read_schema(directory):
    # Use a child so that native.pyd is unloaded before publishing it on Windows.
    code = ("import json, native, pathlib; pathlib.Path('fields.json').write_text("
            "json.dumps(native.schema(), allow_nan=False), encoding='utf-8')")
    subprocess.run([sys.executable, "-c", code], check=True, cwd=directory)
    fields = json.loads((directory / "fields.json").read_bytes())
    (directory / "fields.json").unlink()
    return fields


def common_key(bench):
    if bench == BENCH and not (bench / "benchmark/contract.hpp").is_file():
        raise SystemExit("Missing benchmark sources. Run git submodule update --init -- bench "
                         "from the project root or build with --bench-dir PATH.")
    compiler = subprocess.check_output([CXX, "--version"])
    return digest(FLAGS, LINK, compiler, sys.implementation.cache_tag, pybind11.__version__,
                  bench / "sampler", bench / "env", *sorted((bench / "benchmark").glob("*.hpp")))


# Astra's archived reach.hpp mixes CRLF and LF. Apply the LF patch to a
# temporary copy with the same text conversion on every build host.
OVERLAY_GIT_CONFIG = "core.autocrlf=input"


def stage_submission(info, destination):
    """Materialize the exact game sources without modifying the upstream archive."""
    shutil.copytree(info["submission"], destination)
    overlay = info.get("overlay")
    if not overlay:
        return
    # Run outside the enclosing checkout even for a snapshot under build/.
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(destination.parent.resolve()))
    subprocess.run(["git", "-c", OVERLAY_GIT_CONFIG, "apply", "--no-index",
                    "--whitespace=error", str(overlay / "port.patch")],
                   cwd=destination, env=env, check=True)
    for header in overlay.glob("*.hpp"):
        target = destination / header.name
        if target.exists():
            raise SystemExit(f"Overlay header would replace {target.name}. Use port.patch for edits.")
        shutil.copy2(header, target)


def stage_snapshot(info, bench, snapshot):
    for folder in ("benchmark", "sampler", "env"):
        shutil.copytree(bench / folder, snapshot / folder,
                        ignore=shutil.ignore_patterns("reference", "tests"))
    stage_submission(info, snapshot / "submission")


def core_key(info, common):
    # A core.toml may have its own helper headers next to the adapter.
    settings = info["settings"]
    adapters = sorted(settings.parent.glob("*.hpp")) if settings else []
    if info.get("overlay"):
        adapters.extend((info["overlay"], OVERLAY_GIT_CONFIG))
    return digest(common, ROOT / "cpp/sampling", ROOT / "cpp/config", ROOT / "cpp/environment/codec.hpp",
                  info["submission"], settings, *adapters, info["version"])


def build_core(info, bench, output, common, force):
    core_id = info["id"]
    submission, settings = info["submission"], info["settings"]
    dest = output / ("bundled-cores" if core_id in BUNDLED else "cores") / core_id
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / "manifest.json"
    source = ROOT / "cpp/sampling/module.cpp"
    key = core_key(info, common)
    old = json.loads(path.read_bytes()) if path.exists() and not force else {}
    if not force and old.get("build") == key and (dest / old["binary"]).is_file():
        fields, binary = old["fields"], old["binary"]
    else:
        # The harness includes ../submission/submission.hpp relative to assembly.hpp.
        # Keep that layout private to this build, with no writes into the benchmark.
        with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
            snapshot = Path(tmp)
            stage_snapshot(info, bench, snapshot)
            module = snapshot / ("native" + SUFFIX)
            compile_module(source, module, snapshot, settings)
            fields = read_schema(snapshot)
            # A live worker can have the previous DLL locked and its data files open.
            # Only the manifest points to the active revision. Never overwrite a live DLL.
            revision = "bin-" + digest(key, module)[:24]
            location = dest / revision
            if not location.exists():
                with tempfile.TemporaryDirectory(dir=dest) as incoming:
                    bundle = Path(incoming) / "bundle"
                    shutil.copytree(snapshot / "submission", bundle / "submission")
                    shutil.copy2(module, bundle / module.name)
                    bundle.rename(location)
            binary = f"{revision}/{module.name}"
    current = (dest / binary).parent
    files = {f"{current.name}/{name}": value.hex() for name, value in file_digests(current)}
    if old.get("files") and old.get("build") == key and files != old["files"]:
        raise SystemExit(f"Changed files in {current}. Use a clean build directory.")
    write_json(path, dict(id=core_id, name=info["name"], version=info["version"],
                          build=key, binary=binary, fields=fields, platform=PLATFORM,
                          python=PYTHON, api=1, files=files))
    print(f"{versioned_name(info['name'], info['version'])} ({core_id}) - {len(fields)} settings")
    return dest


def package_core(dest):
    manifest = json.loads((dest / "manifest.json").read_bytes())
    version = re.sub(r"[^a-zA-Z0-9._-]", "_", manifest["version"])
    name = dest.name if dest.name.endswith("-" + version) else f"{dest.name}-{version}"
    archive = ROOT / "dist" / f"{name}-{PLATFORM}.zip"
    archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as out:
        for key in ["manifest.json", *manifest["files"]]:
            out.write(dest / key, f"{dest.name}/{key}")
    print("Core package:", archive)
    return archive


def main():
    args = arguments()
    bench = args.bench_dir.resolve()
    game = args.minecraft_dir.resolve()
    output = game / ".eye_inside_next"
    if (PLATFORM not in {"windows-x64", "linux-x64", "macos-x64", "macos-arm64"}
            or sys.implementation.name != "cpython" or PYTHON != "3.11" or sys.maxsize <= 2**32):
        raise SystemExit("Use CPython 3.11 on a supported 64-bit platform")
    if args.submission and args.id in BUNDLED:
        raise SystemExit(f"Reserved bundled ID: {args.id}")
    specs = list(specifications(args))
    if args.bundled and [spec["id"] for spec in specs] != BUNDLED:
        raise SystemExit("Registered adapter IDs must match the release manifest")
    if not specs or len({s["id"] for s in specs}) != len(specs):
        raise SystemExit("Expected one or more unique core IDs")
    for spec in specs:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,63}", spec["id"]):
            raise SystemExit("Invalid filter core ID")
        if not (spec["submission"] / "submission.hpp").is_file():
            raise SystemExit(f"Missing submission.hpp in {spec['submission']}")
        if not args.submission and spec["submission"].is_relative_to(ROOT / "submissions"):
            verify_archive(spec["submission"])
        if spec["settings"] and not spec["settings"].is_file():
            raise SystemExit(f"Missing adapter {spec['settings']}")
        if not all(isinstance(spec[k], str) and spec[k].strip() for k in ("name", "version")):
            raise SystemExit("Core name and version must be nonempty strings")
    BUILD.mkdir(exist_ok=True)
    common = common_key(bench)
    if args.package_core:
        if len(specs) == 1 and specs[0]["id"] in BUNDLED:
            raise SystemExit("This ID is reserved by release.toml. Use --submission with a distinct --id.")
        if len(specs) != 1:
            raise SystemExit("Select one --core or --submission for --package-core")
        with tempfile.TemporaryDirectory(dir=BUILD) as folder:
            package_core(build_core(specs[0], bench, Path(folder), common, args.force))
        return
    backend = output / "runtime/backend"
    if (output / "runtime/python").exists():
        raise SystemExit("Refusing to overwrite an installed release. Use --package-core or a development instance.")
    build_environment(bench, backend, common, args.force)
    write_json(backend / "bundled.json", dict(CORES, version=RELEASE["product"]["version"]))
    for spec in specs:
        build_core(spec, bench, output, common, args.force)
    for source in (ROOT / "bridge").rglob("*.py"):
        publish(backend / source.relative_to(ROOT / "bridge"), source.read_bytes())
    config_path = output / "config.json"
    config = json.loads(config_path.read_bytes()) if config_path.is_file() else {}
    config.update(pythonExecutable=sys.executable, backendEntry="runtime/backend/server.py")
    write_json(config_path, config)
    if args.jar:
        publish(game / "mods" / args.jar.name, args.jar.read_bytes())
    print("Backend:", output)


if __name__ == "__main__":
    main()
