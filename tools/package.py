"""Build one offline, platform-specific mod from a remapped Fabric JAR."""
import argparse
import hashlib
import io
from importlib.metadata import distribution
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

import build

ROOT = build.ROOT
BUILD = build.BUILD
VERSION = build.RELEASE["product"]["version"]
PREFIX = "eye-inside-install/"
# Pin the content as well as the asset name. Only the build machine fetches it.
PYTHON = "3.11.18"
DATE = "20261215"
RUNTIMES = {
    "windows-x64": ("x86_64-pc-windows-msvc",
                    "6d08094757f2f7a0dc7bd6f64bdbd4cab2210c4ba203344cd496b1d506c0379e"),
    "linux-x64": ("x86_64-unknown-linux-gnu",
                  "5f30d27b1b62ad31d6a229d8da25a8d331fecde5ee64f8aef0ed53be0dadd0a3"),
    "macos-arm64": ("aarch64-apple-darwin",
                    "4532afc17efb9c01267f8ff8e691b5cbd7479e5dfa77c8987043c8d6124af2c8"),
    "macos-x64": ("x86_64-apple-darwin",
                  "56b1ed9e7e9a6b70e827026058a0fdba5bbaab843df22d0da376a05a99feea15"),
}


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fetch(platform):
    target, expected = RUNTIMES[platform]
    name = f"cpython-{PYTHON}+{DATE}-{target}-install_only_stripped.tar.gz"
    dest = BUILD / "downloads" / name
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://github.com/astral-sh/python-build-standalone/releases/download/{DATE}/{name}"
        with tempfile.TemporaryDirectory(dir=dest.parent) as work:
            temp = Path(work) / name
            with urllib.request.urlopen(url, timeout=120) as response, temp.open("wb") as out:
                shutil.copyfileobj(response, out)
            if checksum(temp) != expected:
                raise ValueError(f"Unexpected CPython archive hash for {url}")
            os.replace(temp, dest)
    if checksum(dest) != expected:
        raise ValueError(f"Invalid cached CPython archive: {dest}")
    return dest


def python_files(archive, windows):
    """Read files only, never extract tar paths or symlinks onto the host."""
    stdlib = io.BytesIO()
    with tarfile.open(archive) as tar, zipfile.ZipFile(stdlib, "w") as library:
        for item in tar:
            name = PurePosixPath(item.name)
            if not (item.isfile() or item.islnk() or item.issym()):
                continue
            if ".." in name.parts or "\\" in item.name or not name.is_relative_to("python"):
                raise ValueError(f"Invalid Python archive member {item.name}")
            path = name.relative_to("python")
            if {"site-packages", "test", "tests", "idlelib", "__pycache__", "ensurepip",
                "tkinter", "turtledemo", "tcl", "include", "libs", "share"} & set(path.parts):
                continue
            if path.parts[0] == "bin" and path.name != "python3.11":
                continue
            if path.suffix in {".a", ".pyc", ".pyo"} or path.name.startswith(("_test", "_tkinter")):
                continue
            if path.name in {"tcl86t.dll", "tk86t.dll", "pythonw.exe"}:
                continue
            if item.issym() and path.name != "python3.11" and ".so" not in path.name and ".dylib" not in path.name:
                continue
            data = tar.extractfile(item).read()
            if windows and path.parts[0] == "Lib":
                library.writestr(path.relative_to("Lib").as_posix(), data)
            else:
                yield "runtime/" + name.as_posix(), data
    if windows:
        yield "runtime/python/python311.zip", stdlib.getvalue()
        yield "runtime/python/python311._pth", b"python311.zip\nDLLs\n.\n../backend\n"


def backend_files(root):
    backend = root / "runtime/backend"
    # Select source-controlled bridge modules and the current manifest revision.
    for source in sorted((ROOT / "bridge").rglob("*.py")):
        yield "runtime/backend/" + source.relative_to(ROOT / "bridge").as_posix(), source.read_bytes()
    for name in ("bundled.json", "eye_inside/_environment" + build.SUFFIX):
        yield "runtime/backend/" + name, (backend / name).read_bytes()
    for core_id in build.BUNDLED:
        base = root / "bundled-cores" / core_id
        manifest = (base / "manifest.json").read_bytes()
        core = json.loads(manifest)
        if (core["id"] != core_id or core["platform"] != build.PLATFORM
                or core["binary"] not in core["files"]):
            raise ValueError(f"Invalid release manifest for {core_id}")
        yield f"bundled-cores/{core_id}/manifest.json", manifest
        for name, expected in core["files"].items():
            path = (base / name).resolve()
            if not path.is_relative_to(base) or checksum(path) != expected:
                raise ValueError(f"Core content mismatch: {path}")
            yield f"bundled-cores/{core_id}/{name}", path.read_bytes()


def backend_licenses():
    yield "LICENSE", ROOT / "LICENSE"
    yield "Eye-Belief-Bench.txt", ROOT / "bench/LICENSE"
    for path in sorted((ROOT / "bench/licenses").rglob("LICENSE")):
        yield path.relative_to(ROOT / "bench/licenses").as_posix(), path
    binding = distribution("pybind11")
    license_file, = [path for path in binding.files if path.name == "LICENSE"]
    yield "pybind11.txt", binding.locate_file(license_file)


def make_payload(payload):
    files = {}
    home = BUILD / ".eye_inside_next"
    archive = fetch(build.PLATFORM)
    with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED) as out:
        for group in (python_files(archive, build.WINDOWS), backend_files(home)):
            for name, data in group:
                if name in files or ".." in PurePosixPath(name).parts:
                    raise ValueError(f"Unsafe or duplicate package entry: {name}")
                files[name] = hashlib.sha256(data).hexdigest()
                out.writestr(name, data)
    python = "runtime/python/" + ("python.exe" if build.WINDOWS else "bin/python3.11")
    if python not in files or "runtime/backend/server.py" not in files:
        raise ValueError("Incomplete runtime")
    return dict(schema=1, version=VERSION, platform=build.PLATFORM, python=python,
                entry="runtime/backend/server.py", sha256=checksum(payload), files=files)


def assemble(jar, output):
    with zipfile.ZipFile(jar) as source:
        meta = json.loads(source.read("fabric.mod.json"))
        if meta["version"] != VERSION or meta["id"] != "stronghold-trainer":
            raise ValueError("Rebuild remapJar with the release.toml product version")
        if any(name.startswith(PREFIX) for name in source.namelist()):
            raise ValueError("Supply the unbundled remapJar output")
        if not any(name.endswith("/eyeinside/RuntimeInstaller.class") for name in source.namelist()):
            raise ValueError("RuntimeInstaller missing from input JAR")
        paths = set(source.namelist())
        classifiers = {"windows-x64": "windows-x86_64", "linux-x64": "linux-x86_64",
                       "macos-x64": "macosx-x86_64"}
        expected = classifiers.get(build.PLATFORM)
        found = {p for p in classifiers.values()
                 if any("/" + p + "/" in path for path in paths)}
        models = {p for p in paths if p.startswith("models/") and p.endswith(".zip")}
        if not expected:
            if found or models:
                raise ValueError("Apple Silicon JAR contains x64 native libraries or models")
        else:
            if found != {expected} or len(models) != 6:
                raise ValueError(f"Rebuild remapJar with -PtargetPlatform={build.PLATFORM}")
            for name in ("jnitensorflow", "tensorflow_cc", "jnijavacpp"):
                if not any(f"/{expected}/" in path and
                           Path(path).name.split(".")[0] in (name, "lib" + name) for path in paths):
                    raise ValueError(f"Missing {name} library for {expected}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        temp = Path(folder) / output.name
        payload = Path(folder) / "payload.zip"
        manifest = make_payload(payload)
        shutil.copyfile(jar, temp)
        with zipfile.ZipFile(temp, "a") as result:
            result.writestr(PREFIX + "manifest.json", json.dumps(manifest, indent=2), zipfile.ZIP_DEFLATED)
            result.write(payload, PREFIX + "payload.zip", zipfile.ZIP_STORED)
            result.write(ROOT / "StrongholdTrainer/LICENSE", "META-INF/licenses/StrongholdTrainer.txt",
                         zipfile.ZIP_DEFLATED)
            for name, path in backend_licenses():
                result.write(path, "META-INF/licenses/" + name, zipfile.ZIP_DEFLATED)
        os.replace(temp, output)
    print(f"{checksum(output)}  {output}")


def build_backend():
    subprocess.run([sys.executable, ROOT / "tools/build.py", "--bundled"], check=True, cwd=ROOT)
    for core_id in build.BUNDLED:
        subprocess.run([sys.executable, ROOT / "tools/check_core.py", core_id], check=True, cwd=ROOT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    default = ROOT / f"StrongholdTrainer/build/libs/eye-inside-next-{VERSION}.jar"
    parser.add_argument("--jar", type=Path, default=default)
    args = parser.parse_args()
    build_backend()
    assemble(args.jar, ROOT / f"dist/eye-inside-next-{VERSION}-{build.PLATFORM}.jar")


if __name__ == "__main__":
    main()
