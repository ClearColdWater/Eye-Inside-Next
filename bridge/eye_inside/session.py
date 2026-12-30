"""One in-game connection owns the exploration state and its current batch."""

from __future__ import annotations

from ._environment import ShortSightedEnvironment, generate_stronghold, hardware_threads
from .cores import Sampler
from .floor_map import MAP_VIEWS
from .manifests import Catalog
from .sampling import Scheduler
from .settings import Settings, check_id, integer


class RequestError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def parse_hash(value):
    if not isinstance(value, str) or not value.removeprefix("-").isascii() or not value.removeprefix("-").isdigit():
        raise ValueError("Expected a decimal ancestry hash")
    return integer(int(value), "hash", -(1 << 63), (1 << 64) - 1) % (1 << 64)


class Session:
    selection = {"environment": "short_sighted", "model": "eye_belief"}

    def __init__(self, root=None):
        self.root = root
        self.catalog = Catalog.load(root)
        # Retain the last known schema across a temporary removal or failed update.
        self._known = self.catalog.cores.copy()
        self.settings = Settings(self.catalog.default)
        self.scheduler = Scheduler(self.settings)
        self.env = self.world = None
        self.history = []

    @property
    def cores(self):
        failures = self.scheduler.failures()
        return {key: core for key, core in self.catalog.cores.items() if key not in failures}

    def capabilities(self):
        model = {"id": "eye_belief", "kind": "belief", "displayName": "Eye Belief",
                 "available": True, "config": {"schemaVersion": 1, "title": "Eye Belief",
                                                  "sections": []}}
        env = {"id": "short_sighted", "displayName": "Short Sighted",
               "config": {"schemaVersion": 1, "title": "Short Sighted", "sections": []},
               "models": [model]}
        failures = self.scheduler.failures()
        return {"environments": [env],
                "cores": [c.describe() for c in self.catalog.cores.values() if c.id not in failures],
                "core_errors": {**self.catalog.errors, **failures},
                "default_core": self.catalog.default, "threads": hardware_threads()}

    def _unavailable(self, key):
        detail = self.catalog.errors.get(key, "not installed")
        return f"Unavailable core {key}: {detail}"

    def _update(self, settings, *, reset=False, reload=False):
        core = self.catalog.cores.get(settings.core)
        self.scheduler.update(settings, self.env, core, reset=reset, reload=reload,
                              error=None if core else self._unavailable(settings.core))
        self.settings = settings

    def begin(self, params):
        settings = self.settings.update(params.get("config", {}), self.cores)
        seed = integer(params.get("worldSeed"), "worldSeed", -(1 << 63), (1 << 63) - 1)
        x = integer(params.get("chunkX"), "chunkX", -(1 << 31), (1 << 31) - 1)
        z = integer(params.get("chunkZ"), "chunkZ", -(1 << 31), (1 << 31) - 1)
        world = generate_stronghold(seed, x, z)
        self.env = ShortSightedEnvironment(world)
        self.world = world
        self.history = []
        self._update(settings, reset=True)
        return {**self.selection, **self._observation_update()}

    def _observation_update(self):
        result = self.scheduler.poll()
        view = MAP_VIEWS.get(self.selection["environment"])
        if view is not None:
            result["map_view"] = view(self.env)
        return result

    def step(self, params):
        if self.env is None:
            raise RequestError("not_started", "No active stronghold")
        actions = params.get("action_frontiers")
        if not isinstance(actions, list) or not actions:
            raise ValueError("Expected a nonempty list of action frontiers")
        actions = [parse_hash(h) for h in actions]
        try:
            for action in actions:
                if self.env.done() or action not in self.env.get_action_frontiers_ancestry_hash():
                    raise RequestError("not_frontier", f"Not a reachable frontier: {action}")
                self.env.step(action)
        except Exception:
            # Roll back a partially applied replay. No sampling begins until
            # every action in the new segment has passed validation.
            self.env = ShortSightedEnvironment(self.world)
            for action in self.history:
                self.env.step(action)
            raise
        self.history.extend(actions)
        self._update(self.settings, reset=True)
        return self._observation_update()

    def preview(self, params):
        key = check_id(params.get("core", self.settings.core))
        failure = self.scheduler.failures().get(key)
        if failure:
            raise RequestError("not_available", failure)
        if key not in self.catalog.cores:
            raise RequestError("not_available", self._unavailable(key))
        overrides = params.get("overrides", self.settings.cores.get(key, {}))
        config = dict(core=key, cores={key: overrides},
                      max_mean_seconds=params.get("max_mean_seconds", self.settings.max_mean_seconds),
                      thread_count=params.get("thread_count", self.settings.thread_count))
        settings = self.settings.update({"model": config}, self.cores)
        count = self.env.get_observed_count() if self.env else 16
        # Never load an extension into the bridge or interrupt the active run
        # to preview a draft for another core.
        try:
            with Sampler(self.catalog.cores[key]) as sampler:
                values = sampler.preview(count, seconds=settings.max_mean_seconds,
                                         threads=settings.threads, overrides=overrides)
        except (OSError, RuntimeError) as exc:
            self.catalog.errors[key] = str(exc)
            del self.catalog.cores[key]
            raise RequestError("not_available", str(exc)) from exc
        return {"values": values, "observed_nodes": count, "threads": settings.threads}

    def command(self, cmd, params):
        if cmd in ("select_env", "select_model"):
            key = "environment" if cmd == "select_env" else "model"
            if params.get(key) != self.selection[key]:
                raise RequestError("not_available", f"Unavailable {key}")
            return self.selection
        if cmd == "capabilities":
            return self.capabilities()
        if cmd == "reload_cores":
            self.catalog = Catalog.load(self.root)
            settings = self.settings.migrate(self._known, self.catalog.cores)
            self._known.update(self.catalog.cores)
            self._update(settings, reload=True)
            return self.capabilities()
        if cmd == "preview":
            return self.preview(params)
        if cmd == "configure":
            self._update(self.settings.update(params.get("config"), self.cores))
            return {"configured": True, **self.scheduler.poll()}
        if cmd == "begin":
            return self.begin(params)
        if cmd == "step":
            return self.step(params)
        if cmd == "poll":
            return self.scheduler.poll()
        if cmd == "stop":
            self.env = self.world = None
            self.history = []
            self._update(self.settings, reset=True)
            return {"stopped": True, "running": False}
        raise RequestError("unknown_command", f"Unknown command {cmd!r}")

    def close(self):
        self.scheduler.close()
