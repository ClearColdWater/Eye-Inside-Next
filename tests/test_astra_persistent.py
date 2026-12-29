import math
import unittest

from eye_inside import Sampler, ShortSightedEnvironment, generate_stronghold


MAX_PARTICLES = 2**32 - 1 - 4 * 65536


class AstraPersistentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sampler = Sampler("astra-persistent-v58")
        cls.addClassCleanup(cls.sampler.close)

    def test_settings_expose_only_the_two_submission_parameters(self):
        core = self.sampler.core
        self.assertEqual((core.name, core.version), ("Astra Persistent v58", "v58"))
        fields = {field["key"]: field for field in core.fields}
        self.assertEqual(set(fields), {"final_particles", "resample_threshold"})
        self.assertTrue(all(f["advanced"] is True for f in fields.values()))
        final = fields["final_particles"]
        self.assertTrue(final["auto"])
        self.assertIsNone(final["default"])
        self.assertEqual((final["min"], final["max"]), (256, MAX_PARTICLES))
        threshold = fields["resample_threshold"]
        self.assertFalse(threshold["auto"])
        self.assertEqual(threshold["default"], 0.66)

    def test_continuous_budget_preserves_benchmark_anchors_and_node_scaling(self):
        for nodes, seconds, expected in (
            (25, 0.001, 256),
            (25, 0.5, 2750),
            (25, 0.51, 2805),
            (25, 2, 11000),
            (64, 0.5, 1911),
            (64, 2, 7645),
            (64, 4, 15291),  # Scale before truncating the node-dependent target.
            (160, 1, 2600),
            (25, 1e20, MAX_PARTICLES),
        ):
            with self.subTest(nodes=nodes, seconds=seconds):
                self.assertEqual(self.sampler.preview(nodes, seconds=seconds),
                                 {"final_particles": expected, "resample_threshold": 0.66})

    def test_manual_overrides_and_bounds(self):
        for threshold in (0, 1.5):
            manual = {"final_particles": 256, "resample_threshold": threshold}
            self.assertEqual(self.sampler.preview(25, overrides=manual), manual)
        self.assertEqual(self.sampler.preview(25)["final_particles"], 2750)
        for key, value in (("final_particles", 255), ("final_particles", MAX_PARTICLES + 1),
                           ("resample_threshold", -1), ("resample_threshold", math.inf),
                           ("pilot_particles", 900)):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.sampler.preview(25, overrides={key: value})

    def test_pilot_starts_at_25_nodes_and_tracks_the_effective_final_target(self):
        env = ShortSightedEnvironment(generate_stronghold(3, -7, 9))
        for index in range(1, 14):
            env.step_index(index)
        before = env.get_observation()
        env.step_index(14)
        after = env.get_observation()
        self.assertEqual((len(before["nodes"]), len(after["nodes"])), (24, 25))

        for obs, seconds, overrides, rounds in (
            (before, 0.2, {}, [1100]),
            (after, 0.2, {}, [640, 1100]),
            (after, 0.2, {"final_particles": 4205}, [700, 4205]),
            (after, 0.1, {}, [640, 550]),
            (after, 2.0, {}, [1700, 11000]),
        ):
            with self.subTest(rounds=rounds):
                run = self.sampler.sample(obs, seconds=seconds, threads=2, seed=42, overrides=overrides)
                self.assertEqual(run["rounds"], rounds)
                self.assertEqual(len(set(run["round_seeds"])), len(rounds))
                self.assertFalse(run["final_resampled"])
                self.assertEqual(run["particles"], rounds[-1])
                self.assertEqual(run["population"], rounds[-1])
                self.assertTrue(0 < run["unique_ancestors"] <= rounds[-1])
                self.assertTrue(math.isfinite(run["log_evidence"]))
                self.assertEqual(run["log_mass"], run["log_evidence"])
                self.assertEqual(len(run["probabilities"]), len(obs["nodes"]))
                self.assertAlmostEqual(run["probabilities"][0], 1.0)
