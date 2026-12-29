"""Discover cores without importing native code into the bridge."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path, PureWindowsPath
import platform
import sys

from .settings import DEFAULT_CORE, check_id, valid

BACKEND = Path(__file__).resolve().parents[1]
PYTHON = f"{sys.version_info.major}.{sys.version_info.minor}"
CORE_API = 1
_OS = {"win32": "windows", "darwin": "macos"}.get(sys.platform, sys.platform)
_MACHINE = platform.machine().lower()
_ARCH = {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64"}.get(_MACHINE, _MACHINE)
PLATFORM = f"{_OS}-{_ARCH}"


def _text(obj, key):
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Expected a nonempty string for {key}")
    return value


def _check_fields(fields):
    if not isinstance(fields, list):
        raise ValueError("Expected a list of settings fields")
    types = {}
    for spec in fields:
        if not isinstance(spec, dict):
            raise ValueError("Expected a settings field object")
        key, kind = _text(spec, "key"), _text(spec, "type")
        _text(spec, "label")
        if key in types or kind not in ("int", "float", "enum", "bool"):
            raise ValueError(f"Duplicate key or unsupported field type for {key}")
        types[key] = kind
        for attr in ("group", "subgroup", "description", "auto_description", "requires_positive"):
            if attr in spec and not isinstance(spec[attr], str):
                raise ValueError(f"Invalid {attr} for {key}")
        for attr in ("auto", "exclusive_min", "advanced"):
            if attr in spec and type(spec[attr]) is not bool:
                raise ValueError(f"Invalid {attr} for {key}")
        for attr in ("min", "max"):
            if attr in spec and not (kind in ("int", "float") and valid({"type": kind}, spec[attr])):
                raise ValueError(f"Invalid {attr} for {key}")
        if spec.get("exclusive_min") and "min" not in spec:
            raise ValueError(f"Missing exclusive minimum for {key}")
        if "max" in spec and not valid(spec, spec["max"]):
            raise ValueError(f"Empty range for {key}")
        if kind == "enum":
            if not isinstance(spec.get("options"), list):
                raise ValueError(f"Missing enum options for {key}")
            choices = set()
            for option in spec["options"]:
                if not isinstance(option, dict) or _text(option, "id") in choices:
                    raise ValueError(f"Invalid or duplicate option for {key}")
                _text(option, "label")
                choices.add(option["id"])
        if spec.get("auto"):
            if kind not in ("int", "float") or spec.get("default") is not None:
                raise ValueError(f"Invalid Auto field {key}")
            _text(spec, "auto_description")
        elif not valid(spec, spec.get("default")):
            raise ValueError(f"Invalid default for {key}")
    for spec in fields:
        dependency = spec.get("requires_positive")
        if dependency is not None and types.get(dependency) not in ("int", "float"):
            raise ValueError(f"Invalid dependency {dependency} for {spec['key']}")


def _file(directory, name):
    # Manifest paths are portable, relative to the directory containing the manifest.
    if (not isinstance(name, str) or not name or PureWindowsPath(name).anchor
            or "\\" in name or ".." in Path(name).parts):
        raise ValueError(f"Invalid relative core path: {name}")
    path = (directory / name).resolve()
    if not path.is_relative_to(directory) or not path.is_file():
        raise ValueError(f"Missing or unsafe core file: {name}")
    return path


@dataclass(frozen=True)
class Core:
    id: str
    name: str
    version: str
    fields: list[dict]
    binary: Path

    def describe(self) -> dict:
        return dict(id=self.id, name=self.name, version=self.version, fields=self.fields)


def _read_core(directory):
    if directory.resolve() != directory:
        raise ValueError("Core directory must be inside its installation root")
    info = json.loads(_file(directory, "manifest.json").read_text(encoding="utf-8"))
    if not isinstance(info, dict) or check_id(info.get("id")) != directory.name:
        raise ValueError("Manifest ID must match the core directory name")
    for key, expected in (("platform", PLATFORM), ("python", PYTHON), ("api", CORE_API)):
        if key in info and (type(info[key]) is not type(expected) or info[key] != expected):
            raise ValueError(f"Incompatible {key}: expected {expected}, got {info[key]}")
    binary = _file(directory, _text(info, "binary"))
    if binary.suffix != (".pyd" if sys.platform == "win32" else ".so"):
        raise ValueError(f"Incompatible native extension: {binary.name}")
    if "files" in info:
        files = info["files"]
        if not isinstance(files, dict) or info["binary"] not in files:
            raise ValueError("Expected a file inventory including the core binary")
        for name, expected in files.items():
            with _file(directory, name).open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                    raise ValueError(f"SHA-256 mismatch for {name}")
    fields = info.get("fields")
    _check_fields(fields)
    # The wire format disallows NaN and Infinity, including in extension metadata.
    json.dumps(fields, allow_nan=False)
    return Core(directory.name, _text(info, "name"), _text(info, "version"), fields, binary)


@dataclass
class Catalog:
    default: str = DEFAULT_CORE
    cores: dict[str, Core] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)
    version: str = "unknown"

    def _add(self, directory):
        try:
            self.cores[directory.name] = _read_core(directory)
        except (OSError, ValueError, RuntimeError, OverflowError) as exc:
            self.errors[directory.name] = str(exc)

    def _scan(self, root, reserved=()):
        try:
            directories = sorted(root.resolve().iterdir())
        except FileNotFoundError:
            return
        except (OSError, RuntimeError) as exc:
            self.errors[root.name] = str(exc)
            return
        for directory in directories:
            try:
                if directory.name.startswith(".") or not directory.is_dir():
                    continue
            except OSError as exc:
                self.errors[directory.name] = str(exc)
                continue
            if directory.name in reserved:
                detail = self.errors.get(directory.name, "")
                self.errors[directory.name] = (detail + " Ignored user core with reserved bundled ID").strip()
            else:
                self._add(directory)

    @classmethod
    def load(cls, root=None):
        result = cls()
        if root is not None:
            result._scan(Path(root))
            return result
        game = BACKEND.name == "backend" and BACKEND.parent.name == "runtime"
        if game:
            bundles = BACKEND.parents[1] / "bundled-cores"
            config_path = BACKEND / "bundled.json"
        else:
            # Wheel installs share site-packages with unrelated distributions.
            bundles = BACKEND / "eye_inside/_bundled"
            config_path = bundles / "bundled.json"
        # Only the current release's bundled IDs are live. Old directories can
        # remain in place while an earlier worker has a library loaded.
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
            if not isinstance(config, dict) or not isinstance(config.get("bundled"), list):
                raise ValueError("Expected bundled core IDs")
            reserved = [check_id(core_id) for core_id in config["bundled"]]
            if config.get("default") not in reserved or len(reserved) != len(set(reserved)):
                raise ValueError("Invalid default or duplicate bundled core IDs")
            result.default = config["default"]
            if isinstance(config.get("version"), str):
                result.version = config["version"]
        except (OSError, ValueError, RuntimeError) as exc:
            result.errors["bundled.json"] = str(exc)
            reserved = [DEFAULT_CORE, "astra-persistent-v58"]
        for core_id in reserved:
            result._add(bundles / core_id)
        if game:
            result._scan(BACKEND.parents[1] / "cores", reserved)
        return result


def discover_cores(root: Path | None = None, *, errors=None) -> dict[str, Core]:
    """Scan the runtime, or only root/<id> when an explicit directory is supplied."""
    catalog = Catalog.load(root)
    if errors is not None:
        errors.update(catalog.errors)
    return catalog.cores
