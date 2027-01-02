"""Per-observation statistics and preemptible background sampling."""

from __future__ import annotations

import logging
import random
import threading
from math import fsum, isfinite

from .cores import Sampler
from .doors import door_indices
from .statistics import PosteriorStatistics

LOG = logging.getLogger("eye_inside.sampling")


class Batch:
    """A snapshot contains public sampler input and a separate, private door map."""

    def __init__(self, env, core, settings, error=None):
        self.core = core
        self.observation = env.get_observation()
        self.rooms, self.unentered = door_indices(env, self.observation["nodes"])
        self.frontiers = set(env.get_observed_frontiers())
        self.stats = PosteriorStatistics()
        self.random = random.Random(settings.seed)
        self.last = {}
        self.error = error

    def door_probabilities(self, probabilities):
        nodes = self.observation["nodes"]
        if len(probabilities) != len(nodes):
            raise ValueError("Particle filter returned the wrong number of nodes")
        forward = [0.] * len(nodes)
        backward = [0.] * len(nodes)
        # The environment numbers observed children after their parents.
        for i in reversed(range(len(nodes))):
            # A remote child can account for only part of its parent's mass.
            # Keep the full door estimate even when only leaves get map labels.
            if i in self.unentered:
                forward[i] = probabilities[i]
            else:
                forward[i] = fsum(forward[c] for c in nodes[i]["children"] if c >= 0)
        # Add siblings instead of subtracting from the root to retain small masses.
        for i, node in enumerate(nodes):
            children = [c for c in node["children"] if c >= 0]
            for c in children:
                backward[c] = backward[i] + fsum(forward[s] for s in children if s != c)
        values = {}
        for prefix, array in (("forward", forward), ("back", backward)):
            for key, i in self.rooms.items():
                p = array[i]
                if not isfinite(p) or not -1e-9 <= p <= 1 + 1e-9:
                    raise ValueError("Invalid door probability")
                values[prefix, str(key)] = min(1., max(0., p))
        return values

    def add(self, result, seed, threads):
        self.stats.add(result, self.door_probabilities(result["probabilities"]))
        self.last = {
            "rounds": result["rounds"], "population": result["population"],
            "unique_ancestors": result["unique_ancestors"], "seed": str(seed), "threads": threads,
        }

    def side_branches(self, forward):
        """Partition unentered subtrees using the full observation, before map filtering."""
        keys = {i: str(h) for h, i in self.rooms.items()}
        result = {}
        for i in self.unentered - self.frontiers:
            node = self.observation["nodes"][i]
            # A confirmed NONE child has zero mass and no public door key.
            children = [forward.get(keys[c]) for c in node["children"] if c in keys]
            total = forward.get(keys[i])
            if total is None or None in children:
                continue
            rest = total - fsum(children)
            if rest >= -1e-12:
                result[keys[i]] = rest if rest > 1e-12 else 0.
        return result

    def digest(self, settings):
        stats = self.stats
        if not stats.runs and not self.error:
            return None
        output = {
            "subtree_portal_prob": {}, "standard_error": {}, "door_ess": {},
            "backtrack_prob": {}, "backtrack_standard_error": {}, "backtrack_ess": {},
            "runs": stats.runs, "observed_nodes": len(self.observation["nodes"]),
            "repetition_mode": settings.repetition_mode, "paused": settings.paused,
            "core_name": self.core.name if self.core else settings.core,
            "max_mean_seconds": settings.max_mean_seconds,
            "evidence_ess": stats.evidence_ess, "zero_mass": stats.zero_mass,
            "evidence_relative_variance": stats.evidence_relative_variance,
            "seed": str(settings.seed), "threads": settings.threads,
            "rounds": [], "population": 0, "unique_ancestors": 0, **self.last,
        }
        if self.error:
            output["error"] = self.error
        elif stats.zero_mass == stats.runs:
            output["error"] = "No posterior mass"
        elif (settings.repetition_mode == "single"
              and self.last["unique_ancestors"] < settings.min_unique_ancestors):
            output["error"] = "Below ancestor threshold"
        else:
            for (side, key), estimate in stats.estimates().items():
                if side == "forward":
                    prob, error, ess = "subtree_portal_prob", "standard_error", "door_ess"
                else:
                    prob, error, ess = "backtrack_prob", "backtrack_standard_error", "backtrack_ess"
                output[prob][key] = estimate.mean
                output[error][key] = estimate.standard_error
                output[ess][key] = estimate.ess_per_run
            output["side_branch_prob"] = self.side_branches(output["subtree_portal_prob"])
        return output


class Scheduler:
    """Exactly one sampling worker. A poll or a pause never waits for a Bootstrap."""

    def __init__(self, settings):
        self.settings = settings
        self._condition = threading.Condition()
        self._batch = None
        self._worker = None
        self._failures = {}
        self._busy = self._closed = False
        self._thread = threading.Thread(target=self._run, name="Bootstrap scheduler", daemon=True)
        self._thread.start()

    def _more(self):
        batch = self._batch
        return bool(batch and not batch.error and self.settings.next_run(batch.stats.runs))

    def failures(self):
        with self._condition:
            return self._failures.copy()

    def update(self, settings, env, core, *, reset=False, reload=False, error=None):
        with self._condition:
            if reload:
                self._failures.clear()
            reset |= (settings.sampling_key != self.settings.sampling_key
                      or (settings.repetition_mode == "single"
                          and self.settings.repetition_mode != "single"))
            if reset or reload:
                self._batch = None
                if env is not None and not env.done():
                    self._batch = Batch(env, core, settings, error or self._failures.get(settings.core))
                if self._worker:
                    if self._busy:
                        # An obsolete observation may run for minutes in a custom core.
                        # Invalidate the snapshot first, then interrupt its native call.
                        self._worker.terminate()
                    elif reload or not self._batch or self._worker.core != core:
                        self._worker.close()
                        self._worker = None
            self.settings = settings
            self._condition.notify_all()

    def poll(self):
        with self._condition:
            result = {"running": bool(self._batch and not self._batch.error
                                      and (self._busy or self._more()))}
            if self._batch:
                digest = self._batch.digest(self.settings)
                if digest is not None:
                    result["belief_digest"] = digest
            return result

    def _run(self):
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._closed or self._more())
                if self._closed:
                    return
                batch, settings = self._batch, self.settings
                seed = settings.seed if not batch.stats.runs else batch.random.getrandbits(64)
                threads = settings.threads
                self._busy = True
                try:
                    if self._worker is None:
                        self._worker = Sampler(batch.core)
                except Exception as exc:
                    batch.error = self._failures[batch.core.id] = str(exc) or type(exc).__name__
                    self._busy = False
                    LOG.warning("Failed to start filter core %s: %s", batch.core.id, batch.error)
                    continue
                worker = self._worker
            try:
                result = worker.sample(batch.observation, seconds=settings.max_mean_seconds,
                                       seed=seed, threads=threads, overrides=settings.overrides)
                with self._condition:
                    if self._batch is batch:
                        batch.add(result, seed, threads)
            except Exception as exc:
                with self._condition:
                    if self._batch is batch:
                        batch.error = str(exc) or type(exc).__name__
                        if isinstance(exc, RuntimeError):
                            self._failures[batch.core.id] = batch.error
                        LOG.warning("Filter core %s failed: %s", batch.core.id, batch.error)
            finally:
                with self._condition:
                    self._busy = False
                    if self._batch is not batch or batch.error:
                        worker.close()
                        self._worker = None

    def close(self):
        with self._condition:
            self._closed = True
            self._batch = None
            if self._busy:
                self._worker.terminate()
            self._condition.notify_all()
        self._thread.join()
        if self._worker:
            self._worker.close()
            self._worker = None
