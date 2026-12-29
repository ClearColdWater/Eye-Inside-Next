import math
import unittest

from eye_inside import PosteriorStatistics, Sampler, ShortSightedEnvironment, generate_stronghold


class NativeCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sampler = Sampler("baseline")
        cls.addClassCleanup(cls.sampler.close)

    def setUp(self):
        self.env = ShortSightedEnvironment(generate_stronghold(42, -7, 9))
        self.env.step(42000000294)
        self.obs = self.env.get_observation()

    def test_schema_distinguishes_auto_from_fixed_defaults(self):
        fields = {f["key"]: f for f in self.sampler.core.fields}
        self.assertEqual(len(fields), 9)
        self.assertTrue(all(f["advanced"] is True for f in fields.values()))
        self.assertEqual({k for k, f in fields.items() if f["auto"]},
                         {"pilot_particles", "final_particles"})
        self.assertEqual(fields["multi_steps"]["subgroup"], "Bootstrap")
        self.assertEqual(fields["multi_steps"]["default"], 3)
        self.assertIs(fields["final_resample"]["default"], True)
        self.assertEqual(fields["pilot_rounds"]["default"], 6)
        self.assertIsNone(fields["pilot_particles"]["default"])
        for key in ("min_gamma", "max_gamma", "gamma_exponent"):
            self.assertEqual(fields[key]["group"], "Plackett–Luce (PL)")
            self.assertEqual(fields[key]["requires_positive"], "pilot_rounds")
        self.assertEqual(fields["pilot_particles"]["requires_positive"], "pilot_rounds")

    def test_budget_and_node_scaling_before_manual_overrides(self):
        for nodes, seconds, pilot, final in (
            (1, 0.0001, 16, 256),
            (20, 0.5, 249, 2000),  # Truncate 312.5 before multiplying by 0.8
            (32, 0.5, 156, 1250),
            (32, 0.51, 159, 1275),
            (32, 2, 625, 5000),
            (100, 2, 300, 2400),
        ):
            with self.subTest(nodes=nodes, seconds=seconds):
                values = self.sampler.preview(nodes, seconds=seconds)
                self.assertEqual((values["pilot_particles"], values["final_particles"]),
                                 (pilot, final))
        overrides = {"pilot_rounds": 0, "pilot_particles": 27, "min_gamma": 0.03}
        values = self.sampler.preview(32, seconds=2, overrides=overrides)
        self.assertEqual(values["pilot_particles"], 27)
        self.assertEqual(values["min_gamma"], 0.03)
        self.assertEqual(values["final_particles"], 5000)
        self.assertEqual(self.sampler.preview(32, seconds=2)["pilot_particles"], 625)

    def test_rejects_invalid_overrides_before_filter_execution(self):
        for key, value in (
            ("pilot_rounds", True), ("multi_steps", 0), ("pilot_particles", 15),
            ("final_particles", 255), ("final_particles", 2**32 - 1),
            ("final_resample", 1), ("min_gamma", 0), ("min_gamma", 1.01),
            ("max_gamma", 0.99), ("gamma_exponent", -0.01), ("gamma_exponent", 1.01),
            ("resample_threshold", -1), ("resample_threshold", math.inf), ("unknown", 4),
        ):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.sampler.preview(20, overrides={key: value})
        for seconds in (0, -1, math.nan, math.inf):
            with self.subTest(seconds=seconds), self.assertRaises(ValueError):
                self.sampler.preview(20, seconds=seconds)
        self.assertEqual(self.sampler.preview(20, overrides={"resample_threshold": 2})[
            "resample_threshold"], 2)

    def test_native_bootstrap_with_and_without_final_resampling(self):
        for resample in (True, False):
            with self.subTest(resample=resample):
                result = self.sampler.sample(
                    self.obs, seconds=0.1, threads=2, seed=123, include_moments=True,
                    overrides={"pilot_rounds": 2, "final_resample": resample},
                )
                self.assertEqual(result["rounds"], [62, 62, 500])
                self.assertEqual(len(set(result["round_seeds"])), 3)
                self.assertEqual(result["final_resampled"], resample)
                self.assertEqual(result["particles"], 500)
                self.assertEqual(result["population"], 500)
                self.assertTrue(0 < result["unique_ancestors"] <= 500)
                self.assertTrue(math.isfinite(result["log_evidence"]))
                self.assertEqual(result["log_evidence"], result["log_mass"])
                probs = result["probabilities"]
                self.assertEqual(probs[:2], [1.0, 1.0])
                indices = self.env.get_action_frontiers_ancestry_hash().values()
                self.assertAlmostEqual(sum(probs[i] for i in indices), 1)
                stats = PosteriorStatistics()
                stats.add(result)
                for i, p in enumerate(probs):
                    self.assertAlmostEqual(stats.estimate(("subtree_portals", i)).mean, p)
                self.assertGreater(stats.estimate(("subtree_rooms", 0)).mean, 1)

    def test_no_pilots_and_repeatable_round_seed(self):
        options = dict(threads=1, seed=0, overrides={
            "pilot_rounds": 0, "pilot_particles": 50, "final_particles": 300,
        })
        result = self.sampler.sample(self.obs, **options)
        self.assertEqual(result["rounds"], [300])
        self.assertEqual(result, self.sampler.sample(self.obs, **options))
        self.assertNotIn("moments", result)

    def test_extinction_has_no_live_particles_or_stale_pilot_mass(self):
        # A portal cannot occur at depth 2. The observation remains well-formed.
        self.obs["nodes"][2]["outcome_likelihood"] = [0.0] * 14 + [1.0, 0.0]
        self.obs["nodes"][2]["branch_attempt_likelihood"] = None
        result = self.sampler.sample(self.obs, seconds=0.01, threads=1, include_moments=True,
                                     overrides={"pilot_rounds": 1})
        self.assertEqual(result["rounds"], [16, 256])
        self.assertEqual(result["population"], 0)
        self.assertEqual(result["unique_ancestors"], 0)
        self.assertEqual(result["log_mass"], -math.inf)
        self.assertEqual(result["log_evidence"], -math.inf)
        stats = PosteriorStatistics()
        stats.add(result)
        self.assertIsNone(stats.estimate(("subtree_portals", 0)).mean)
