"""Build the standalone Python API from the same checked backend as the mod."""
from pathlib import Path, PurePosixPath
import os
import tempfile

from packaging.tags import sys_tags
from packaging.version import Version
from wheel.wheelfile import WheelFile

import build
from package import VERSION, backend_files, backend_licenses, build_backend, checksum

NAME = "eye-inside-next"
VERSION_PY = str(Version(VERSION))
BASE = f"{NAME.replace('-', '_')}-{VERSION_PY}"
INFO = BASE + ".dist-info"


def wheel_tag():
    # Linux release builds run auditwheel before claiming manylinux compatibility.
    if build.PLATFORM == "linux-x64":
        return "cp311-cp311-linux_x86_64"
    tag = next(sys_tags())
    if (tag.interpreter, tag.abi) != ("cp311", "cp311"):
        raise SystemExit(f"Expected a standard CPython 3.11 build, got {tag}")
    return str(tag)


def wheel_files(home):
    for name, data in backend_files(home):
        if name.startswith("runtime/backend/eye_inside/"):
            yield name.removeprefix("runtime/backend/"), data
        elif name == "runtime/backend/bundled.json":
            yield "eye_inside/_bundled/bundled.json", data
        elif name.startswith("bundled-cores/"):
            yield "eye_inside/_bundled/" + name.removeprefix("bundled-cores/"), data


def write_wheel(path, tag):
    licenses = list(backend_licenses())
    metadata = [
        "Metadata-Version: 2.4",
        f"Name: {NAME}",
        f"Version: {VERSION_PY}",
        "Summary: Generate Minecraft strongholds and infer hidden layouts from partial observations",
        "Requires-Python: ==3.11.*",
        "License-Expression: MIT",
        *(f"License-File: {name}" for name, _ in licenses),
        "Project-URL: Source, https://github.com/ClearColdWater/Eye-Inside-Next",
        f"Project-URL: Documentation, https://github.com/ClearColdWater/Eye-Inside-Next/blob/v{VERSION}/docs/python-api.md",
        "Description-Content-Type: text/markdown",
        "",
        "# Eye Inside Next",
        "",
        "Use `eye_inside` to generate strongholds, explore them with limited visibility, "
        "and estimate room counts and portal probabilities from observations. "
        "The wheel includes the native environment and the bundled particle filters. "
        "It runs independently of Minecraft and Java.",
        "",
        "```python",
        "from eye_inside import ShortSightedEnvironment, generate_stronghold",
        "",
        "world = generate_stronghold(42, -7, 9)",
        "env = ShortSightedEnvironment(world)",
        "print(env.get_observation())",
        "```",
        "",
    ]
    seen = set()
    with WheelFile(str(path), "w") as archive:
        for name, data in wheel_files(build.BUILD / ".eye_inside_next"):
            if name in seen or ".." in PurePosixPath(name).parts or "\\" in name:
                raise ValueError(f"Unsafe or duplicate wheel member: {name}")
            seen.add(name)
            archive.writestr(name, data)
        for name, source in licenses:
            archive.writestr(f"{INFO}/licenses/{name}", source.read_bytes())
        archive.writestr(f"{INFO}/METADATA", "\n".join(metadata))
        archive.writestr(f"{INFO}/WHEEL", "Wheel-Version: 1.0\nGenerator: eye-inside-next\n"
                         f"Root-Is-Purelib: false\nTag: {tag}\n")


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    """PEP 517 entry point. A source build needs bench/ but no Java checkout."""
    build_backend()
    tag = wheel_tag()
    dest = Path(wheel_directory) / f"{BASE}-{tag}.whl"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as work:
        path = Path(work) / dest.name
        write_wheel(path, tag)
        os.replace(path, dest)
    print(f"{checksum(dest)}  {dest}")
    return dest.name


if __name__ == "__main__":
    build_wheel(build.ROOT / "dist")
