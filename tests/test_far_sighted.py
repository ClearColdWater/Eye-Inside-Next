import math
import unittest

from eye_inside import FarSightedEnvironment, ShortSightedEnvironment, Sampler, generate_stronghold
from eye_inside.floor_map import far_sighted_map
from eye_inside.sampling import Batch
from eye_inside.settings import Settings

FIRST = 42000000294
FRONT = 494826422153510924


class FarTests(unittest.TestCase):
    def test_hidden_none_is_checked_once_and_costs_a_round_trip(self):
        e = FarSightedEnvironment(generate_stronghold(1444, -23, 15))
        e.step(FIRST)
        empty, real = FRONT + 2, FRONT + 4
        indices = e.get_action_frontiers_ancestry_hash()
        for key in (empty, real):
            i = indices[key]
            self.assertEqual(e.get_state(i)["wall"], "HIDDEN")
            self.assertIsNone(e.get_state(i)["door"])
            self.assertEqual(e.get_observation()["nodes"][i]["outcome_likelihood"], [1]*16)
            self.assertAlmostEqual(e.get_action_costs()[e.get_actions().index(i)], 2.7)
        before = e.get_elapsed_time()
        self.assertAlmostEqual(e.step(empty), 4.2)
        self.assertAlmostEqual(e.get_elapsed_time()-before, 4.2)
        self.assertNotIn(empty, e.get_action_frontiers_ancestry_hash())
        self.assertIn(empty, e.get_observed_ancestry_hash())
        self.assertNotIn(str(empty), far_sighted_map(e))
        self.assertNotIn(empty, Batch(e, None, Settings()).rooms)
        self.assertAlmostEqual(e.step(real), 2.7)
        self.assertEqual(e.get_state(indices[real])["wall"], "OPEN")

    def test_five_way_lower_right_wall_visibility(self):
        # Facing south, slot 1 leads west through a chest corridor and a branchless corridor.
        world = generate_stronghold(-874772857267191994, 18048, 0)
        for denominator in (25, 42, 43):
            env = FarSightedEnvironment(world, {"NONE": denominator})
            env.step_index(1)
            nodes = env.get_observation()["nodes"]
            chest = nodes[1]["children"][1]
            corridor = nodes[chest]["children"][0]
            end = nodes[corridor]["children"][0]
            self.assertEqual(nodes[corridor]["branch_attempt_likelihood"][:3], [1., 0., 0.])
            self.assertEqual(nodes[end]["outcome_likelihood"][15], 1)
            self.assertEqual(end in env.get_observed_frontiers(), denominator < 43)
            self.assertEqual(any(nodes[end]["outcome_likelihood"][:15]), denominator < 43)
            env.step_index(chest)
            self.assertEqual(sum(env.get_observation()["nodes"][end]["outcome_likelihood"][:15]), 0)
            self.assertNotIn(end, env.get_observed_frontiers())

    def test_dead_end_class_uses_shared_face_before_exact_wall(self):
        world = generate_stronghold(-874772857267191994, 18048, 0)
        self.assertEqual(FarSightedEnvironment.defaults()["DEAD_END"], 64)
        # Shared stone face is 1/42.50 sr, inner aperture is 1/46.95 sr.
        for denominator in (42, 43, 64):
            env = FarSightedEnvironment(world, {"DEAD_END": denominator})
            env.step_index(1)
            nodes = env.get_observation()["nodes"]
            chest = nodes[1]["children"][1]
            corridor = nodes[chest]["children"][0]
            end = nodes[corridor]["children"][0]
            key = next(str(h) for h, i in env.get_observed_ancestry_hash().items() if i == end)
            support = {i for i, p in enumerate(nodes[end]["outcome_likelihood"]) if p}
            recognized = denominator >= 43
            self.assertEqual(support, {0, 1, 2, 15} if recognized else {0, 1, 2, 3, 4, 7, 15})
            self.assertIn(end, env.get_observed_frontiers())
            self.assertEqual(far_sighted_map(env)[key], "dead_end" if recognized else "unresolved")
            env.step_index(chest)
            self.assertNotIn(key, far_sighted_map(env))

    def test_five_way_high_view_and_corridor_side_view(self):
        # The high view identifies a crossing through the first five-way's front door.
        env = FarSightedEnvironment(generate_stronghold(1, -23, 15))
        env.step(FIRST)
        nodes = env.get_observation()["nodes"]
        front = nodes[1]["children"][0]
        self.assertGreater(front, 1)
        self.assertFalse(env.get_state(front)["entered"])
        self.assertEqual([k for k, p in enumerate(nodes[front]["outcome_likelihood"]) if p], [9])
        self.assertTrue(all(i > front for i in nodes[front]["children"][:3]))

        # One block back in the corridor, the wall beyond a side turn becomes unambiguous.
        world = generate_stronghold(0, -23, 15)
        key = 1343170179742328031
        room = next(r for r in (world.get_piece(i) for i in range(len(world))) if r["ancestry_hash"] == key)
        self.assertEqual(room["piece_type"], 11)
        path = []
        while room["parent"] != -1:
            path.append(room["ancestry_hash"])
            room = world.get_piece(room["parent"])
        env = FarSightedEnvironment(world, stop_at_portal=False)
        for h in reversed(path):
            env._enter(env.get_observed_ancestry_hash()[h])
        nodes = env.get_observation()["nodes"]
        turn = nodes[env.get_observed_ancestry_hash()[key]]["children"][1]
        self.assertGreater(turn, 0)
        self.assertFalse(env.get_state(turn)["entered"])
        wall = nodes[turn]["children"][0]
        self.assertGreater(wall, turn)
        self.assertEqual(nodes[wall]["outcome_likelihood"], [0]*15 + [1])

    def test_turn_entry_adds_one_view_toward_exit_without_another_step(self):
        world = generate_stronghold(0, -23, 15)
        for index, turns, duration in ((98, (4, 3), 20.7), (175, (3, 4), 22.95)):
            room = world.get_piece(index)
            child = world.get_piece(room["children"][0])
            self.assertEqual((room["piece_type"], child["piece_type"]), turns)
            self.assertEqual(child["children"][0], -1)
            path = []
            while room["parent"] != -1:
                path.append(room["ancestry_hash"])
                room = world.get_piece(room["parent"])

            # The center sees 1/60.19 sr of the wall. One block toward the
            # exit gives 1/16.38 sr. Adding those areas would pass NONE=16.
            dead = {0, 1, 2, 15}
            unknown = set(range(16))
            for cfg, expected in (({}, {15}), ({"NONE": 16}, dead), ({"NONE": 17}, {15}),
                                  ({"NONE": 16, "DEAD_END": 16}, unknown),
                                  ({"WIDTH": 8}, unknown), ({"WIDTH": 9}, {15})):
                with self.subTest(index=index, settings=cfg):
                    env = FarSightedEnvironment(world, cfg, stop_at_portal=False)
                    for h in reversed(path):
                        env._enter(env.get_observed_ancestry_hash()[h])
                    self.assertAlmostEqual(env.get_elapsed_time(), duration)
                    self.assertEqual(len(env.get_visited()), len(path) + 1)
                    nodes = env.get_observation()["nodes"]
                    parent = env.get_observed_ancestry_hash()[child["ancestry_hash"]]
                    end = nodes[parent]["children"][0]
                    self.assertGreater(end, parent)
                    self.assertFalse(env.get_state(parent)["entered"])
                    mask = nodes[end]["outcome_likelihood"]
                    self.assertEqual({k for k, p in enumerate(mask) if p}, expected)

    def test_dead_end_class_is_symmetric_and_preserves_ambiguity(self):
        key = 606445064625944662
        # Same observed slot, respectively a left turn, right turn, spiral, wall and short corridor.
        for seed, piece in ((16, 3), (40, 4), (45, 9), (208, None), (3030, 1)):
            world = generate_stronghold(seed, -23, 15)
            rooms = (world.get_piece(i) for i in range(len(world)))
            self.assertEqual(next((r["piece_type"] for r in rooms if r["ancestry_hash"] == key), None), piece)
            dead = piece in (None, 1)
            for cfg in ({"DEAD_END": 1}, {}):
                with self.subTest(seed=seed, settings=cfg):
                    env = FarSightedEnvironment(world, cfg)
                    env.step_index(1)
                    i = env.get_observed_ancestry_hash()[key]
                    node = env.get_observation()["nodes"][i]
                    possible = {k for k, p in enumerate(node["outcome_likelihood"]) if p}
                    if cfg:
                        self.assertEqual(possible, {0, 1, 2, 3, 4, 7, 15})
                    else:
                        self.assertEqual(possible, {0, 1, 2, 15} if dead else {3, 4, 7})
                        self.assertEqual(far_sighted_map(env)[str(key)], "dead_end" if dead else "obscured")
                        self.assertEqual(i in env.get_observed_frontiers(), dead)

    def test_break_does_not_open_iron_door(self):
        e = FarSightedEnvironment(generate_stronghold(9, -23, 15))
        e.step(FIRST)
        target = FRONT + 3
        i = e.get_action_frontiers_ancestry_hash()[target]
        self.assertAlmostEqual(e.step_index(i, "BREAK_HIDDEN_WALL"), 2.7)
        self.assertEqual(e.get_state(i)["door"], "IRON_DOOR")
        self.assertFalse(e.get_state(i)["open"])
        with self.assertRaises(ValueError):
            e.step_index(i, "ENTER")
        mask = e.get_observation()["nodes"][i]["outcome_likelihood"]
        self.assertFalse(any(mask[k] for k in (0,1,2,14,15)))
        self.assertEqual(e.step_index(i, "PEEK"), 0)
        self.assertTrue(e.get_state(i)["open"])
        self.assertNotIn(i, e.get_visited())
        e.step_index(i, "ENTER")
        self.assertIn(i, e.get_visited())

    def test_mirrored_sibling_does_not_disclose_a_wall(self):
        e = FarSightedEnvironment(generate_stronghold(2, -23, 15))
        crossing = e.get_observation()["nodes"][1]
        self.assertEqual(crossing["branch_attempt_likelihood"][1], .5)
        i = crossing["children"][2]
        self.assertEqual(e.get_state(i)["wall"], "UNKNOWN")
        self.assertIsNone(e.get_state(i)["door"])
        e.step(FIRST)
        self.assertNotEqual(e.get_state(i)["wall"], "UNKNOWN")

    def test_mandatory_continuation_and_nested_probability(self):
        e = FarSightedEnvironment(generate_stronghold(0, -23, 15))
        nodes = e.get_observation()["nodes"]
        i = nodes[1]["children"][0]
        j = nodes[i]["children"][0]
        self.assertGreater(j, i)
        self.assertGreater(sum(nodes[i]["outcome_likelihood"]), 1)
        for k in (0,1,2,12,13,14,15):
            self.assertEqual(nodes[i]["outcome_likelihood"][k], 0)
        self.assertEqual(e.get_actions(), [1])
        batch = Batch(e, None, Settings())
        self.assertEqual(e.get_observed_frontiers(), [j, 4])
        self.assertEqual(batch.frontiers, {j, 4})
        self.assertEqual(batch.unentered, {1, i, j, 4})
        self.assertEqual(far_sighted_map(e)[str(FRONT)], "obscured")
        estimates = batch.door_probabilities([1.,1.,.6,.25,.4])
        self.assertEqual(estimates["forward",str(FRONT)], .6)
        deep = next(h for h, index in batch.rooms.items() if index == j)
        self.assertEqual(estimates["forward",str(deep)], .25)
        totals = {key: p for (direction, key), p in estimates.items() if direction == "forward"}
        sides = batch.side_branches(totals)
        self.assertEqual(sides[str(FRONT)], .35)
        self.assertEqual(sides[str(FIRST)], 0.)
        self.assertNotIn(str(deep), sides)
        totals[str(deep)] = .6 + 1e-15
        self.assertEqual(batch.side_branches(totals)[str(FRONT)], 0.)
        del totals[str(deep)]
        self.assertNotIn(str(FRONT), batch.side_branches(totals))
        with self.assertRaises(ValueError):
            e.step_index(j)

    def test_observation_frontiers_are_public_unentered_leaves(self):
        for kind in (ShortSightedEnvironment, FarSightedEnvironment):
            for seed in (0, 2, 13, 16, 871, 1444):
                e = kind(generate_stronghold(seed, -23, 15), stop_at_portal=False)
                for _ in range(18):
                    nodes = e.get_observation()["nodes"]
                    entered = set(e.get_visited())
                    leaves = [i for i, n in enumerate(nodes) if i not in entered
                              and max(n["children"]) < 0 and any(n["outcome_likelihood"][:15])]
                    self.assertEqual(e.get_observed_frontiers(), leaves)
                    self.assertEqual(Batch(e, None, Settings()).frontiers, set(leaves))
                    if not e.get_actions():
                        break
                    e.step_index(e.get_actions()[0])

    def test_one_hop_guarantee_and_validation(self):
        w = generate_stronghold(0, -23, 15)
        for key, bad in (("WIDTH", .1), ("EXIT", 0), ("DEAD_END", 0), ("PENALTY", math.nan),
                         ("DOOR", True), ("ZZ", 1)):
            with self.assertRaises(ValueError):
                FarSightedEnvironment(w, {key: bad})
        self.assertEqual(FarSightedEnvironment.defaults()["WIDTH"], 160)
        loose = FarSightedEnvironment(w, {"WIDTH": 0})
        strict = FarSightedEnvironment(w, {k: 1 for k in FarSightedEnvironment.defaults()})
        self.assertEqual(strict.get_observed_count(), 2)
        self.assertEqual(strict.get_observation()["nodes"][1]["children"], [-1]*5)
        self.assertGreater(loose.get_observed_count(), 2)
        loose.step(FIRST)
        strict.step(FIRST)
        def actions(e):
            return dict(zip(e.get_action_frontiers_ancestry_hash(), e.get_action_types()))
        self.assertEqual(actions(loose), actions(strict))

    def test_positive_weight_particles_respect_far_evidence(self):
        for core in ("baseline", "astra-persistent-v58"):
            with Sampler(core) as sampler:
                for seed in (0, 2, 9, 1444):
                    e = FarSightedEnvironment(generate_stronghold(seed, -23, 15))
                    if seed == 1444:
                        e.step(FIRST)
                        e.step(FRONT + 2)
                    obs = e.get_observation()
                    run = sampler.sample(obs, seconds=.08, seed=17, threads=2,
                                         include_particles=True, overrides={"final_particles": 300})
                    self.assertTrue(run["posterior"], (core, seed))
                    for particle in run["posterior"]:
                        for index, node in enumerate(obs["nodes"][1:], 1):
                            room = particle.observed(index)
                            if room is None:
                                outcome = 15
                            else:
                                outcome = (6, room.custom_data-1, 11, 3, 4, 9, 13-room.custom_data,
                                           14, 10, 7, 8, 5)[room.piece_type]
                            self.assertEqual(node["outcome_likelihood"][outcome], 1, (core, seed, index))
                            weights = node["branch_attempt_likelihood"]
                            if weights:
                                for slot, bit in enumerate(room.attempted_sides, 1):
                                    if weights[slot] != .5:
                                        self.assertEqual(weights[slot], bit, (core, seed, index, slot))

    def test_free_exploration_and_hash_identity(self):
        for cls in (FarSightedEnvironment, ShortSightedEnvironment):
            w = generate_stronghold(42, -7, 9)
            normal = cls(w)
            free = cls(w, stop_at_portal=False)
            piece = next(w.get_piece(i) for i in range(len(w)) if w.get_piece(i)["piece_type"] == 7)
            path = []
            while piece["parent"] != -1:
                path.append(piece["ancestry_hash"])
                piece = w.get_piece(piece["parent"])
            for h in reversed(path):
                while h in normal.get_action_frontiers_ancestry_hash():
                    i = free.get_action_frontiers_ancestry_hash()[h]
                    self.assertEqual(normal.step(h), free.step_index(i))
                    self.assertEqual(normal.get_observation(), free.get_observation())
            self.assertTrue(normal.done())
            self.assertEqual(normal.get_actions(), [])
            self.assertFalse(free.done())
            self.assertTrue(free.get_actions())
            free.step_index(free.get_actions()[0])
