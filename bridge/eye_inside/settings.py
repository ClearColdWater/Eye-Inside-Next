"""Wire validation and the boundary between shared policy and core overrides."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
import math
import re

from ._environment import hardware_threads


CORE_ID = re.compile(r"[a-z0-9][a-z0-9_.-]{0,63}")
DEFAULT_CORE = "baseline"


def check_id(value):
    if not isinstance(value, str) or not CORE_ID.fullmatch(value):
        raise ValueError(f"Invalid core ID {value!r}")
    return value


def integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in [{low}, {high}]")
    return value


def valid(field, value):
    kind = field["type"]
    if kind == "bool":
        return type(value) is bool
    if kind == "enum":
        return value in [option["id"] for option in field["options"]]
    if type(value) not in (float, int) or not -math.inf < value < math.inf:
        return False
    if kind == "int" and type(value) is not int:
        return False
    if "min" in field and (value < field["min"] or
                           (value == field["min"] and field.get("exclusive_min"))):
        return False
    return value <= field.get("max", math.inf)


@dataclass(frozen=True)
class Settings:
    core: str = DEFAULT_CORE
    max_mean_seconds: float = 0.5
    thread_count: int = 0
    seed: int = 42
    repetition_mode: str = "single"
    runs_per_observation: int = 20
    min_unique_ancestors: int = 0
    paused: bool = False
    cores: dict = field(default_factory=dict)

    @property
    def threads(self):
        return self.thread_count or hardware_threads()

    @property
    def overrides(self):
        return self.cores.get(self.core, {})

    @property
    def sampling_key(self):
        return self.core, self.max_mean_seconds, self.thread_count, self.seed, self.overrides

    def next_run(self, completed):
        if not completed:
            return True
        if self.paused or self.repetition_mode == "single":
            return False
        return self.repetition_mode == "continuous" or completed < self.runs_per_observation

    def update(self, config, available):
        if not isinstance(config, dict) or config.keys() - {"environment", "model"}:
            raise ValueError("Expected environment and/or model settings")
        if not isinstance(config.get("environment", {}), dict):
            raise ValueError("Expected environment settings")
        model = config.get("model", {})
        if not isinstance(model, dict):
            raise ValueError("Expected a model object")
        candidate = replace(self, **model)
        check_id(candidate.core)
        if candidate.repetition_mode not in ("single", "fixed", "continuous"):
            raise ValueError("Invalid repetition mode")
        if type(candidate.paused) is not bool:
            raise ValueError("paused must be boolean")
        integer(candidate.thread_count, "thread_count", 0, (1 << 32) - 1)
        integer(candidate.seed, "seed", 0, 2147483647)
        integer(candidate.runs_per_observation, "runs_per_observation", 2, 1000000)
        integer(candidate.min_unique_ancestors, "min_unique_ancestors", 0, 2147483647)
        budget = candidate.max_mean_seconds
        if type(budget) not in (float, int) or not math.isfinite(budget) or budget <= 0:
            raise ValueError("Mean time budget must be finite and positive")
        if not isinstance(candidate.cores, dict):
            raise ValueError("Expected cores keyed by ID")
        for core_id, overrides in candidate.cores.items():
            check_id(core_id)
            if not isinstance(overrides, dict) or any(type(value) not in (str, int, float, bool)
                                                       for value in overrides.values()):
                raise ValueError(f"Invalid settings for {core_id}")
            if core_id not in available:
                # Keep a missing core's settings inert until a schema is available.
                continue
            fields = {spec["key"]: spec for spec in available[core_id].fields}
            for key, value in overrides.items():
                if key not in fields or not valid(fields[key], value):
                    raise ValueError(f"Invalid setting {core_id}.{key}")
        if "cores" in model:
            # The wire snapshot covers installed cores only.
            absent = {key: value for key, value in self.cores.items() if key not in available}
            candidate = replace(candidate, cores={**absent, **candidate.cores})
        return candidate

    def migrate(self, previous, available):
        """Reuse only compatible explicit overrides, never resolved Auto values."""
        restored = {}
        for core_id, overrides in self.cores.items():
            if core_id not in available:
                restored[core_id] = overrides
                continue
            old = previous.get(core_id, available[core_id])
            types = {spec["key"]: spec["type"] for spec in old.fields}
            restored[core_id] = {
                spec["key"]: overrides[spec["key"]] for spec in available[core_id].fields
                if spec["key"] in overrides and types.get(spec["key"]) == spec["type"]
                and valid(spec, overrides[spec["key"]])
            }
        return replace(self, cores=restored)
