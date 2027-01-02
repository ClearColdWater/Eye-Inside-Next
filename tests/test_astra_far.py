"""Real FarSightedEnvironment trajectories, including ambiguous internal nodes."""

import copy
import math
import os
import unittest

from eye_inside import FarSightedEnvironment, PieceType, Sampler, generate_stronghold


def observe(seed, steps, *, free=False):
    env = FarSightedEnvironment(generate_stronghold(seed, -23, 15), stop_at_portal=not free)
    for _ in range(steps):
        env.step_index(env.get_actions()[0])
    return env.get_observation()


def support(node):
    return {i for i, p in enumerate(node["outcome_likelihood"]) if p}


def outcome(room):
    if room is None:
        return 15
    return (6, room.custom_data - 1, 11, 3, 4, 9, 13 - room.custom_data,
            14, 10, 7, 8, 5)[room.piece_type]


class AstraFarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sampler = Sampler(os.environ.get("EYE_INSIDE_ASTRA_TEST_CORE", "astra-persistent-v58"))
        cls.addClassCleanup(cls.sampler.close)

    def sample(self, obs, *, count=640, seed=42, particles=True):
        return self.sampler.sample(obs, threads=4, seed=seed, include_particles=particles,
                                   overrides={"final_particles": count})

    def check_particles(self, obs, run):
        self.assertTrue(math.isfinite(run["log_mass"]))
        self.assertTrue(run["posterior"])
        self.assertEqual(len(run["probabilities"]), len(obs["nodes"]))
        self.assertAlmostEqual(math.fsum(p.weight for p in run["posterior"]), 1.)
        for p in run["posterior"]:
            self.assertEqual(len(p.observation_map), len(obs["nodes"]))
            for i, node in enumerate(obs["nodes"][1:], 1):
                room = p.observed(i)
                self.assertGreater(node["outcome_likelihood"][outcome(room)], 0, (i, room))
                for side, child in enumerate(node["children"]):
                    if child >= 0:
                        self.assertIsNotNone(room)
                        self.assertEqual(room.children[side], -1 if p.observed(child) is None
                                         else p.observation_map[child], (i, side, child))
                attempts = node["branch_attempt_likelihood"]
                if attempts:
                    for side, active in enumerate(room.attempted_sides, 1):
                        if attempts[side] in (0, 1):
                            self.assertEqual(active, bool(attempts[side]), (i, side))

    def test_ambiguous_parent_flat_child_and_unresolved_short_lengths(self):
        obs = observe(46, 9)
        nodes = obs["nodes"]
        self.assertEqual(nodes[15]["children"][0], 16)
        self.assertEqual(support(nodes[15]), set(range(3, 11)))
        self.assertEqual(support(nodes[16]), set(range(16)))
        self.assertEqual(support(nodes[8]), {0, 1, 2})
        self.assertEqual(support(nodes[9]), {0, 1, 2})
        run = self.sample(obs)
        self.check_particles(obs, run)
        self.assertGreater(run["unique_ancestors"], 1)
        # An all-positive likelihood still contributes its scale exactly once.
        scaled = copy.deepcopy(obs)
        scaled["nodes"][16]["outcome_likelihood"] = [.25] * 16
        # Each particle visits this child at a different time. Resampling
        # before all visits would give the two runs different ancestors.
        def evidence(o):
            return self.sampler.sample(o, threads=4, seed=42, overrides={
                "final_particles": 1600, "resample_threshold": 0})["log_mass"]
        self.assertAlmostEqual(evidence(scaled) - evidence(obs), math.log(.25), places=8)

    def test_library_quota_is_reserved_then_released(self):
        obs = observe(9, 2)
        self.assertEqual(obs["nodes"][4]["children"][0], 8)
        self.assertEqual(support(obs["nodes"][8]), {12, 13})
        run = self.sample(obs)
        self.check_particles(obs, run)
        # A missed reservation decrement used to wrap to 255. It excluded
        # the second library while another observed expansion was pending.
        def witness(p):
            a, b = p.observed(4).expand_order, p.observed(5).expand_order
            return a < b and any(r.piece_type == PieceType.LIBRARY and r.id != p.observed(8).id
                                 and a < p.pieces[r.parent].expand_order < b for r in p.pieces)
        self.assertTrue(any(witness(p) for p in run["posterior"]))

    def test_two_ambiguous_ancestors_with_informative_descendants(self):
        for world, steps, parent, child, leaf, expected in (
                (963, 2, 6, 7, 9, {5}), (34, 2, 5, 6, 7, {11}),
                (172, 9, 23, 24, 25, {12, 13}), (66, 11, 26, 27, 28, {14})):
            with self.subTest(world=world):
                obs = observe(world, steps)
                nodes = obs["nodes"]
                for i, j in ((parent, child), (child, leaf)):
                    self.assertGreater(len(support(nodes[i])), 1)
                    self.assertEqual(nodes[i]["children"][0], j)
                self.assertEqual(support(nodes[leaf]), expected)
                run = self.sample(obs)
                self.check_particles(obs, run)
                self.assertEqual(len(run["rounds"]), 1 + (len(nodes) >= 25))
                if expected == {14}:
                    for index in (parent, child, leaf):
                        self.assertAlmostEqual(run["probabilities"][index], 1.)

    def test_mixed_descendant_and_observed_failed_attempt(self):
        obs = observe(13, 2)
        nodes = obs["nodes"]
        self.assertEqual(nodes[8]["children"][0], 11)
        self.assertEqual(nodes[11]["children"][0], 12)
        self.assertEqual(support(nodes[12]), {0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 15})
        run = self.sample(obs)
        self.check_particles(obs, run)
        sampled = {outcome(p.observed(12)) for p in run["posterior"]}
        self.assertTrue({0, 1, 2, 15} <= sampled)
        self.assertTrue(sampled & set(range(3, 11)))
        # Refine the same attempt without dropping its ID or its ancestors.
        for possible in ({15}, {0, 2}):
            with self.subTest(possible=possible):
                nodes[12]["outcome_likelihood"] = [float(k in possible) for k in range(16)]
                run = self.sample(obs)
                self.check_particles(obs, run)
                self.assertEqual({outcome(p.observed(12)) for p in run["posterior"]}, possible)
                if possible == {15}:
                    self.assertEqual(run["probabilities"][12], 0.)

    def test_impossible_early_portal_keeps_zero_likelihood(self):
        obs = observe(0, 0)
        self.assertEqual(obs["nodes"][2]["children"][0], 3)
        obs["nodes"][3]["outcome_likelihood"] = [float(k == 14) for k in range(16)]
        run = self.sample(obs)
        self.assertEqual(run["log_mass"], -math.inf)
        self.assertFalse(run["posterior"])

    def test_large_free_exploration_keeps_original_ids(self):
        # Cross the old 112-node cutoff, both 64-bit words and 8-bit IDs.
        for steps, minimum in ((112, 129), (319, 257)):
            with self.subTest(steps=steps):
                obs = observe(0, steps, free=True)
                self.assertGreaterEqual(len(obs["nodes"]), minimum)
                run = self.sample(obs, count=1200)
                self.check_particles(obs, run)
                self.assertEqual(len(run["rounds"]), 2)
