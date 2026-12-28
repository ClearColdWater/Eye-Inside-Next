"""Compare user-defined particle statistics with the native feature accumulator."""

import math
import unittest

from eye_inside import (
    Particle, PieceType, Posterior, PosteriorStatistics, Sampler,
    ShortSightedEnvironment, generate_stronghold,
)


class ParticleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = Sampler("baseline")
        cls.addClassCleanup(cls.baseline.close)
        cls.astra = Sampler("astra-persistent-v58")
        cls.addClassCleanup(cls.astra.close)

    def setUp(self):
        self.env = ShortSightedEnvironment(generate_stronghold(12345, 0, 0))
        self.env.step_index(1)
        self.obs = self.env.get_observation()

    def test_particle_statistics_reproduce_native_moments_with_both_weights(self):
        for sampler, resample in [(self.baseline, True), (self.baseline, False), (self.astra, False)]:
            with self.subTest(core=sampler.core.id, final_resample=resample):
                overrides = {"final_particles": 300}
                if sampler is self.baseline:
                    overrides.update(pilot_rounds=0, final_resample=resample)
                args = dict(threads=1, seed=42, overrides=overrides, include_moments=True)
                run = sampler.sample(self.obs, **args, include_particles=True)
                posterior = run.pop("posterior")
                self.assertEqual(run, sampler.sample(self.obs, **args))
                self.assertIsInstance(posterior, Posterior)
                self.assertIsInstance(posterior[0], Particle)
                self.assertEqual(run["particles"], 300)
                self.assertEqual(run["final_resampled"], resample)
                self.assertAlmostEqual(math.fsum(p.weight for p in posterior), 1)
                self.assertTrue(all(p.weight > 0 for p in posterior))
                slots = [p.index for p in posterior]
                self.assertEqual(slots, sorted(set(slots)))
                self.assertLess(slots[-1], run["population"])
                if resample:
                    self.assertEqual(len(posterior), run["population"])
                    self.assertTrue(all(p.weight == 1 / run["population"] for p in posterior))
                else:
                    self.assertGreater(len({p.weight for p in posterior}), 1)

                features = {name: [] for name in run["moments"]}
                for p in posterior:
                    self.assertEqual(p.portal.piece_type, PieceType.PORTAL_ROOM)
                    self.assertEqual(p.observed(0).ancestry_hash, 42)
                    self.assertEqual(p.observed(1).ancestry_hash, 42000000294)
                    # Reconstruct every subtree from parent links alone.
                    rooms = [1] * len(p.pieces)
                    portals = [0] * len(p.pieces)
                    libraries = [0] * len(p.pieces)
                    for room in reversed(p.pieces):
                        i = room.id
                        portals[i] += room.piece_type == PieceType.PORTAL_ROOM
                        libraries[i] += room.piece_type == PieceType.LIBRARY
                        if room.parent != -1:
                            for counts in (rooms, portals, libraries):
                                counts[room.parent] += counts[i]
                    self.assertEqual(portals[0], 1)
                    for key, counts in [("subtree_rooms", rooms), ("subtree_portals", portals),
                                        ("subtree_libraries", libraries)]:
                        features[key].append([0 if i is None else counts[i] for i in p.observation_map])
                    for key, attr in [("log1p_id", "id"), ("log1p_expand_order", "expand_order")]:
                        features[key].append([None if i is None else math.log1p(getattr(p.pieces[i], attr))
                                              for i in p.observation_map])
                for key, rows in features.items():
                    for node, expected in enumerate(run["moments"][key]):
                        values = iter(row[node] for row in rows)
                        triple = posterior.moment(lambda p: next(values))
                        for actual, target in zip(triple, expected):
                            self.assertTrue(math.isclose(actual, target, rel_tol=1e-12, abs_tol=1e-12),
                                            (key, node, actual, target))

    def test_missing_room_mapping_and_layout_lifetime(self):
        env = ShortSightedEnvironment(generate_stronghold(-1, -23, 15))
        env.step_index(1)
        env.step_index(4)  # Attempted but absent. Observation index 5 maps to room 4.
        with Sampler("baseline") as sampler:
            result = sampler.sample(env.get_observation(), threads=2, seconds=0.05,
                                    include_particles=True)
        posterior = result["posterior"]
        self.assertNotIn("moments", result)
        self.assertTrue(posterior)
        self.assertTrue(all(p.observed(4) is None for p in posterior))
        self.assertIsNone(posterior.mean(lambda p: p.observed(4)))
        p = posterior[0]
        self.assertEqual(p.observed(5).id, 4)
        self.assertEqual(p.observed(5).ancestry_hash, 494826422153510928)
        self.assertEqual(p.observed(1).children, (2, 3, -1, -1, 4))
        self.assertEqual(sorted(piece.expand_order for piece in p.pieces), list(range(len(p.pieces))))
        for piece in p.pieces[1:]:
            parent = p.pieces[piece.parent]
            self.assertEqual(parent.children[piece.which_child], piece.id)
            self.assertEqual(parent.depth + 1, piece.depth)
            self.assertEqual(len(piece.box), 6)
        with self.assertRaises(IndexError):
            p.pieces[len(p.pieces)]

    def test_custom_statistics_across_runs_and_conditional_means(self):
        stats = PosteriorStatistics()
        for seed in (1, 2, 3):
            run = self.baseline.sample(self.obs, seconds=0.05, threads=2, seed=seed,
                                       include_particles=True)
            pop = run["posterior"]
            depth = pop.moment(lambda p: p.portal.depth)
            prob = pop.moment(lambda p: p.portal.depth <= 8)
            self.assertAlmostEqual(prob[1], prob[2])
            self.assertAlmostEqual(pop.mean(lambda p: p.portal.depth), depth[1] / depth[0])
            self.assertEqual(pop.mean(lambda p: None if p.index % 2 else 12), 12)
            stats.add(run, {"depth": depth, "near": prob})
        self.assertGreater(stats.estimate("depth").mean, 0)
        self.assertIsNotNone(stats.estimate("near").standard_error)
        with self.assertRaises(ValueError):
            pop.mean(lambda p: math.nan)

    def test_extinction_returns_no_layouts_or_estimates(self):
        self.obs["nodes"][2]["outcome_likelihood"] = [0.0] * 14 + [1.0, 0.0]
        self.obs["nodes"][2]["branch_attempt_likelihood"] = None
        run = self.baseline.sample(self.obs, seconds=0.05, threads=1, include_particles=True)
        self.assertEqual(run["population"], 0)
        self.assertEqual(run["posterior"], ())
        self.assertIsNone(run["posterior"].mean(lambda p: p.portal.depth))
        self.assertEqual(run["posterior"].moment(lambda p: p.portal.depth), (0, 0, 0))
