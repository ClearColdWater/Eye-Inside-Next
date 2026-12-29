"""Exercise core discovery and live failures without touching installed cores."""

import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from eye_inside import discover_cores
from test_bridge import FIRST, RUNTIME, WORLD, Wire


class RuntimeCoresTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=RUNTIME.parents[2], prefix="core test ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.user = self.home / "cores"
        self.bundled = self.home / "bundled-cores"
        self.baseline = RUNTIME.parents[1] / "bundled-cores/baseline"

    def start(self):
        backend = self.home / "runtime/backend"
        shutil.copytree(RUNTIME, backend, ignore=shutil.ignore_patterns("__pycache__"))
        wire = Wire(backend)
        self.addCleanup(wire.close)
        wire.ok("hello", protocol=2)
        return wire

    def install(self, directory, **changes):
        directory.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(self.baseline, directory)
        path = directory / "manifest.json"
        info = json.loads(path.read_bytes())
        info.update(id=directory.name, **changes)
        path.write_text(json.dumps(info), encoding="utf-8")
        return path

    def test_single_root_validation_isolates_individual_manifests(self):
        binary = "native.pyd" if sys.platform == "win32" else "native.so"
        digest = hashlib.sha256(b"test").hexdigest()
        field = dict(key="size", label="Size", type="int", default=2, min=1)
        broken = {
            "platform": dict(platform="other"),
            "python": dict(python="0.0"),
            "api": dict(api=True),
            "mismatch": dict(id="healthy"),
            "missing": dict(binary="missing/" + binary),
            "outside": dict(binary="../healthy/" + binary),
            "unsafe": dict(files={binary: digest, "../healthy/" + binary: digest}),
            "no-binary-hash": dict(files={}),
            "bad-hash": dict(files={binary: "0" * 64}),
            "resource": dict(files={binary: digest, "submission/missing.dat": digest}),
            "duplicate": dict(fields=[field, field]),
            "bounds": dict(fields=[dict(field, max=0)]),
            "default": dict(fields=[dict(field, default=False)]),
            "enum": dict(fields=[dict(field, type="enum", options=[])]),
            "nonfinite": dict(fields=[dict(field, meta=float("inf"))]),
            "advanced": dict(fields=[dict(field, advanced="false")]),
            "malformed": dict(fields=[None]),
        }
        for key, changes in {"healthy": {}, **broken}.items():
            directory = self.user / key
            directory.mkdir(parents=True)
            (directory / binary).write_bytes(b"test")
            info = dict(id=key, name="Test", version="1", binary=binary, fields=[field])
            info.update(changes)
            (directory / "manifest.json").write_text(json.dumps(info), encoding="utf-8")
        (self.user / "partial").mkdir()
        (self.user / "partial/manifest.json").write_bytes(b"{")
        errors = {}
        self.assertEqual(list(discover_cores(self.user, errors=errors)), ["healthy"])
        self.assertEqual(set(errors), {*broken, "partial"})
        self.assertIn("missing.dat", errors["resource"])
        self.assertIn("SHA-256", errors["bad-hash"])

    def test_reserved_ids_cannot_shadow_installed_or_missing_bundles(self):
        self.install(self.bundled / "baseline", name="Original")
        self.install(self.bundled / "obsolete")
        self.install(self.user / "baseline", name="Duplicate")
        self.install(self.user / "astra-persistent-v58")
        self.install(self.user / "extra")
        wire = self.start()
        caps = wire.ok("capabilities")
        self.assertEqual([c["id"] for c in caps["cores"]], ["baseline", "extra"])
        self.assertEqual(caps["cores"][0]["name"], "Original")
        self.assertIn("reserved", caps["core_errors"]["baseline"])
        self.assertIn("reserved", caps["core_errors"]["astra-persistent-v58"])
        self.assertIn("values", wire.ok("preview", core="baseline"))

    def test_empty_runtime_removal_reload_and_recovery_keep_selection(self):
        wire = self.start()
        caps = wire.ok("capabilities")
        self.assertEqual(caps["default_core"], "baseline")
        self.assertEqual(caps["cores"], [])
        self.assertIn("baseline", caps["core_errors"])
        self.assertEqual(wire.send("preview")["error"]["code"], "not_available")
        model = dict(core="custom", thread_count=2, max_mean_seconds=.051,
                     cores={"custom": {"pilot_rounds": 0, "final_particles": 321}})
        wire.ok("begin", **WORLD, config={"model": model})
        wire.ok("step", action_frontiers=[FIRST])
        self.assertIn("custom", wire.settle()["error"])
        self.install(self.bundled / "baseline")
        wire.ok("reload_cores")
        self.assertIn("custom", wire.settle()["error"])
        path = self.install(self.user / "custom")
        wire.ok("reload_cores")
        initial = wire.settle()
        self.assertEqual(initial["rounds"], [321])
        self.assertIn(FIRST, initial["subtree_portal_prob"])
        data = path.read_bytes()
        path.write_bytes(b"{")
        self.assertIn("custom", wire.ok("reload_cores")["core_errors"])
        wire.ok("configure", config={"model": {"cores": {}}})
        failed = wire.settle()
        self.assertEqual(failed["runs"], 0)
        self.assertEqual(failed["subtree_portal_prob"], {})
        self.assertIn("custom", failed["error"])
        path.write_bytes(data)
        wire.ok("reload_cores")
        self.assertEqual(initial, wire.settle())

    def test_worker_failure_is_local_and_preview_leaves_sampling_untouched(self):
        self.install(self.bundled / "baseline")
        # Syntactically valid, but only the worker can detect a native schema mismatch.
        self.install(self.user / "broken", fields=[])
        wire = self.start()
        wire.ok("begin", **WORLD, config={"model": dict(core="baseline", thread_count=2,
                                                         max_mean_seconds=.051)})
        normal = wire.settle()
        self.assertEqual(wire.send("preview", core="broken")["error"]["code"], "not_available")
        self.assertEqual(wire.settle(), normal)
        self.assertIn("broken", wire.ok("capabilities")["core_errors"])
        wire.ok("reload_cores")
        wire.ok("configure", config={"model": {"core": "broken"}})
        self.assertIn("broken", wire.settle()["error"])
        caps = wire.ok("capabilities")
        self.assertIn("broken", caps["core_errors"])
        self.assertEqual([c["id"] for c in caps["cores"]], ["baseline"])
        wire.ok("configure", config={"model": {"core": "baseline"}})
        self.assertEqual(wire.settle(), normal)
