"""Discover installed cores and run one extension per child process."""

from __future__ import annotations

import importlib.util
import multiprocessing as mp
from multiprocessing.connection import wait
import os
from pathlib import Path

from ._environment import hardware_threads
from .manifests import Catalog, Core, discover_cores
from .particles import Posterior
from .settings import valid


def _sample_particles(native, pipe, args):
    if getattr(native, "particle_format", None) != 1:
        raise ValueError("This core does not support particle snapshots. Rebuild it to enable them.")

    # Bound the size of each multiprocessing message. The worker never keeps a
    # second copy of the whole population, and the user's functions run locally.
    batch = []

    def collect(*row):
        batch.append(row)
        if len(batch) == 128:
            pipe.send((None, batch))
            batch.clear()

    result = native.sample(*args, particle_sink=collect)
    if batch:
        pipe.send((None, batch))
    return result


def _worker(core, pipe):
    # A submission may open relative files under submission/ or write to stdout.
    # The pipe is independent of stdout and stderr.
    try:
        pipe.send("attached")
        try:
            os.chdir(core.binary.parent)
            spec = importlib.util.spec_from_file_location("native", core.binary)
            native = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(native)
            if native.schema() != core.fields:
                raise ValueError("Native settings differ from the installed manifest")
        except Exception as exc:
            pipe.send((False, f"{type(exc).__name__}: {exc}"))
            return
        pipe.send((True, None))
        while True:
            request = pipe.recv()
            if request is None:
                return
            operation, args = request
            try:
                if operation == "sample_particles":
                    result = _sample_particles(native, pipe, args)
                else:
                    result = getattr(native, operation)(*args)
            except Exception as exc:
                pipe.send((False, f"{type(exc).__name__}: {exc}"))
            else:
                pipe.send((True, result))
    except EOFError:
        pass
    finally:
        pipe.close()


class Sampler:
    """Synchronous Python API. Use a context manager and the spawn entry-point guard.

    One Sampler accepts one request at a time. Its working directory, C++ symbols,
    extension lifetime and submission resources belong to its worker process.
    """

    def __init__(self, core: str | Core | None = None, *, root: Path | None = None):
        if core is None or isinstance(core, str):
            catalog = Catalog.load(root)
            key = catalog.default if core is None else core
            if key not in catalog.cores:
                raise ValueError(f"Unavailable core {key}: {catalog.errors.get(key, 'not installed')}")
            core = catalog.cores[key]
        self.core = core
        self._ready = False
        ctx = mp.get_context("spawn")
        self._pipe, child = ctx.Pipe()
        self._process = ctx.Process(
            target=_worker, args=(self.core, child), daemon=True,
            name=f"Eye Belief {self.core.id}",
        )
        self._process.start()
        child.close()
        # On Windows the spawned child takes ownership of a duplicated pipe
        # handle while unpickling. Killing it before then leaves the writer in
        # the parent, so recv() can never observe EOF after a rapid room change.
        try:
            if (self._pipe not in wait([self._pipe, self._process.sentinel], timeout=4)
                    or self._pipe.recv() != "attached"):
                raise RuntimeError("Worker stopped or timed out during startup")
        except Exception as exc:
            self.terminate()
            self.close()
            detail = str(exc) or type(exc).__name__
            raise RuntimeError(f"Failed to load core {self.core.id}: {detail}") from exc

    def _call(self, operation, *args):
        try:
            # Wait for native import outside the scheduler lock. Poll, stop and
            # a new observation can interrupt even a stuck module initializer.
            if not self._ready:
                if not self._pipe.poll(8):
                    self.terminate()
                    raise RuntimeError(f"Filter core {self.core.id} load timed out")
                ok, reason = self._pipe.recv()
                if not ok:
                    raise RuntimeError(f"Failed to load core {self.core.id}: {reason}")
                self._ready = True
            self._pipe.send((operation, args))
            if operation == "preview" and not self._pipe.poll(8):
                self.terminate()
                raise RuntimeError(f"Filter core {self.core.id} preview timed out")
            ok, result = self._pipe.recv()
            if operation == "sample_particles":
                rows = []
                while ok is None:
                    rows.extend(result)
                    ok, result = self._pipe.recv()
                if ok:
                    result["posterior"] = Posterior._from_rows(rows)
        except (EOFError, OSError) as exc:
            raise RuntimeError(f"Filter core {self.core.id} disconnected") from exc
        if not ok:
            raise ValueError(result)
        return result

    def sample(self, observation: dict, *, seconds=0.5, threads=0, seed=42,
               overrides: dict | None = None, include_moments=False, include_particles=False) -> dict:
        """Run one independent bootstrap.

        include_particles adds a read-only Posterior under "posterior". Its
        layouts remain valid after the worker exits. "particles" is still the
        final target count. include_moments selects the built-in feature moments.
        """
        operation = "sample_particles" if include_particles else "sample"
        return self._call(operation, observation, seconds, threads or hardware_threads(),
                          seed, overrides or {}, include_moments)

    def preview(self, nodes: int, *, seconds=0.5, threads=0, overrides=None) -> dict:
        values = self._call("preview", nodes, seconds, threads or hardware_threads(), overrides or {})
        if (not isinstance(values, dict) or len(values) != len(self.core.fields)
                or any(not valid(spec, values.get(spec["key"])) for spec in self.core.fields)):
            raise RuntimeError(f"Filter core {self.core.id} returned an invalid preview")
        return values

    def terminate(self):
        """Interrupt obsolete native work, including a stalled third-party core."""
        if self._process.is_alive():
            self._process.terminate()

    def close(self):
        if self._pipe.closed:
            return
        try:
            self._pipe.send(None)
        except (EOFError, OSError):
            pass
        self._pipe.close()
        self._process.join(timeout=0.5)
        if self._process.is_alive():
            self._process.kill()
            self._process.join()
        self._process.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
