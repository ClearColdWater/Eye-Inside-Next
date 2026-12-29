"""Exercise the actual loopback server, spawned native worker and JSON boundaries."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
import tomllib
import unittest

import eye_inside
from eye_inside import ShortSightedEnvironment, generate_stronghold

RUNTIME = Path(eye_inside.__file__).resolve().parents[1]
FIRST = "42000000294"
WORLD = {"worldSeed": 42, "chunkX": -7, "chunkZ": 9}
FAST = {"max_mean_seconds": .051, "thread_count": 2,
        "cores": {"baseline": {"pilot_rounds": 0}}}


class Wire:
    def __init__(self, runtime=RUNTIME):
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            server.settimeout(15)
            self.process = subprocess.Popen(
                [sys.executable, "-u", runtime / "server.py", "--port", str(server.getsockname()[1])],
                cwd=runtime.parent, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            )
            self.sock, _ = server.accept()
        self.sock.settimeout(10)
        self.reader = self.sock.makefile("rb")

    def send(self, cmd, **params):
        self.sock.sendall((json.dumps({"cmd": cmd, "params": params}) + "\n").encode())
        return json.loads(self.reader.readline())

    def ok(self, cmd, **params):
        reply = self.send(cmd, **params)
        if not reply["ok"]:
            raise AssertionError(reply)
        return reply["result"]

    def settle(self, at_least=0):
        until = time.monotonic() + 12
        while time.monotonic() < until:
            result = self.ok("poll")
            if not result["running"] or (at_least and result.get("belief_digest", {}).get("runs", 0) >= at_least):
                return result.get("belief_digest")
            time.sleep(.015)
        raise AssertionError(f"Did not settle: {result}")

    def close(self):
        self.reader.close()
        self.sock.close()
        try:
            status = self.process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
            raise
        finally:
            errors = self.process.stderr.read().decode(errors="replace")
            self.process.stderr.close()
        if status or "Traceback" in errors:
            raise AssertionError(f"Bridge exit {status}: {errors}")


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.wire = Wire()
        self.addCleanup(self.wire.close)
        self.ok = self.wire.ok
        hello = self.ok("hello", protocol=2, modVersion="test")
        self.assertEqual(hello["protocol"], 2)
        release = Path(__file__).resolve().parents[1] / "release.toml"
        product = tomllib.loads(release.read_text(encoding="utf-8"))["product"]
        self.assertEqual(hello["backendVersion"], product["version"])

    def configure(self, **values):
        return self.ok("configure", config={"model": values})

    def begin(self, **model):
        return self.ok("begin", **WORLD, config={"model": {**FAST, **model}})

    def test_handshake_and_schema(self):
        self.assertTrue(self.ok("ping")["pong"])
        caps = self.ok("capabilities")
        self.assertEqual(caps["default_core"], "baseline")
        self.assertIsInstance(caps["core_errors"], dict)
        self.assertIn("baseline", [spec["id"] for spec in caps["cores"]])
        self.assertGreater(caps["threads"], 0)
        self.ok("select_env", environment="short_sighted")
        self.ok("select_model", model="eye_belief")
        self.assertEqual(self.ok("preview", core="baseline", max_mean_seconds=1.2)["values"][
            "final_particles"], 6000)
        self.assertEqual(self.wire.send("step", action_frontiers=[FIRST])["error"]["code"], "not_started")
        for model in ({"max_mean_seconds": 0}, {"thread_count": -1}, {"thread_count": 1 << 32},
                      {"seed": False},
                      {"cores": {"baseline": {"min_gamma": 0}}}, {"runs_per_observation": 1}):
            bad = self.wire.send("configure", config={"model": model})
            self.assertEqual(bad["error"]["code"], "bad_request")
        self.assertTrue(self.ok("shutdown")["closing"])

    def test_observation_priority_replay_and_rollback(self):
        self.begin()
        reply = self.wire.send("step", action_frontiers=[FIRST, FIRST])
        self.assertEqual(reply["error"]["code"], "not_frontier")
        self.ok("step", action_frontiers=[FIRST])
        digest = self.wire.settle()
        self.assertEqual(digest["runs"], 1)
        self.assertEqual(digest["rounds"], [256])
        self.assertEqual(digest["seed"], "42")
        self.assertEqual(digest["threads"], 2)
        self.assertIsNone(digest["evidence_ess"])
        self.assertIn(FIRST, digest["subtree_portal_prob"])
        self.assertEqual(digest["backtrack_prob"][FIRST], 0)
        second = next(key for key in digest["subtree_portal_prob"] if key not in ("42", FIRST))
        self.ok("step", action_frontiers=[second])
        longer = self.wire.settle()
        self.begin()
        self.ok("step", action_frontiers=[FIRST, second])
        self.assertEqual(longer, self.wire.settle())

    def test_paused_observations_fixed_continuous_live_configuration(self):
        self.begin(repetition_mode="continuous", paused=True, min_unique_ancestors=1000000)
        self.assertEqual(self.wire.settle()["runs"], 1)
        self.ok("step", action_frontiers=[FIRST])
        initial = self.wire.settle()
        self.assertEqual(initial["runs"], 1)
        self.assertNotIn("error", initial)
        self.configure(repetition_mode="fixed", runs_per_observation=3, paused=False)
        triple = self.wire.settle()
        self.assertEqual(triple["runs"], 3)
        self.assertNotEqual(initial["seed"], triple["seed"])
        self.assertGreater(triple["evidence_ess"], 0)
        self.assertTrue(any(x is not None and x > 0 for x in triple["standard_error"].values()))
        self.configure(runs_per_observation=5)
        self.assertEqual(self.wire.settle()["runs"], 5)
        self.configure(repetition_mode="continuous")
        repeated = self.wire.settle(at_least=6)
        self.configure(paused=True)
        paused = self.wire.settle()
        self.assertGreaterEqual(paused["runs"], max(6, repeated["runs"]))
        self.assertEqual(self.wire.settle(), paused)
        self.configure(seed=0, max_mean_seconds=.12)
        reset = self.wire.settle()
        self.assertEqual(reset["runs"], 1)
        self.assertEqual(reset["observed_nodes"], initial["observed_nodes"])
        self.assertEqual(reset["seed"], "0")
        self.assertEqual(reset["rounds"], [600])
        self.configure(repetition_mode="single")
        filtered = self.wire.settle()
        self.assertEqual(filtered["error"], "Below ancestor threshold")
        self.assertFalse(filtered["subtree_portal_prob"])
        self.configure(min_unique_ancestors=0)
        self.assertTrue(self.wire.settle()["subtree_portal_prob"])
        self.ok("reload_cores")
        self.assertEqual(self.wire.settle()["observed_nodes"], initial["observed_nodes"])
        self.ok("stop")
        self.assertIsNone(self.wire.settle())

    def test_portal_room_stops_sampling(self):
        world = generate_stronghold(42, -7, 9)
        pieces = [world.get_piece(i) for i in range(len(world))]
        portal = next(p for p in pieces if p["piece_type"] == 7)
        actions = []
        while portal["parent"] >= 0:
            actions.append(str(portal["ancestry_hash"]))
            portal = pieces[portal["parent"]]
        self.begin(repetition_mode="continuous")
        self.ok("step", action_frontiers=list(reversed(actions)))
        self.assertIsNone(self.wire.settle())
        self.assertFalse(self.ok("poll")["running"])

    def test_interrupt_active_bootstrap_and_stop(self):
        self.begin(max_mean_seconds=.15, repetition_mode="continuous")
        self.wire.settle(at_least=1)
        self.ok("step", action_frontiers=[FIRST])
        self.configure(**FAST, repetition_mode="single")
        snapshot = self.wire.settle()
        self.assertEqual(snapshot["rounds"], [256])
        self.assertGreater(snapshot["observed_nodes"], 2)
        self.ok("stop")
        self.assertEqual(self.ok("poll"), {"running": False})
