import json
import unittest

from eye_inside import ShortSightedEnvironment, generate_stronghold
from eye_inside.floor_map import short_sighted_map


class EnvironmentTests(unittest.TestCase):
    def setUp(self):
        # A west-facing five-way crossing with one attempted but absent child.
        self.world = generate_stronghold(-1, -23, 15)
        self.env = ShortSightedEnvironment(self.world)

    def test_java_layout_and_hashes(self):
        self.assertEqual(len(self.world), 215)
        self.assertEqual(self.world.get_piece(0)["box"], (-366, 30, 242, -362, 40, 246))
        self.assertEqual(self.env.get_observed_ancestry_hash(), {42: 0, 42000000294: 1})
        self.assertEqual(self.env.get_action_frontiers_ancestry_hash(), {42000000294: 1})
        self.assertEqual(self.env.step(42000000294), 1.5)
        empty = 494826422153510926
        frontiers = {494826422153510924: 2, 494826422153510925: 3, empty: 4, 494826422153510928: 5}
        # Even a visibly absent attempt is a benchmark action until checked.
        self.assertEqual(self.env.get_action_frontiers_ancestry_hash(), frontiers)
        observed = {42: 0, 42000000294: 1, **frontiers}
        self.assertEqual(self.env.get_observed_ancestry_hash(), observed)
        self.assertEqual(self.env.get_observed_count(), 6)
        self.assertEqual(self.env.get_actions(), [2, 3, 4, 5])
        self.assertNotIn(str(empty), short_sighted_map(self.env))
        self.env.step(empty)
        self.assertEqual(self.env.get_visited(), [0, 1, 4])
        self.assertEqual(self.env.get_observed_ancestry_hash(), observed)
        self.assertNotIn(str(empty), short_sighted_map(self.env))
        del frontiers[empty]
        self.assertEqual(self.env.get_action_frontiers_ancestry_hash(), frontiers)

    def test_hidden_attempts_keep_their_observation_hash_after_checking(self):
        world = generate_stronghold(1444, -23, 15)
        env = ShortSightedEnvironment(world)
        env.step_index(1)
        # Slots 2 and 4 look identical. Only slot 4 generated a room.
        straight, empty, room = 494826422153510924, 494826422153510926, 494826422153510928
        frontiers = env.get_action_frontiers_ancestry_hash()
        self.assertEqual(frontiers, {straight: 2, empty: 3, room: 4})
        self.assertEqual(list(frontiers.values()), env.get_actions())
        observed = {42: 0, 42000000294: 1, **frontiers}
        self.assertEqual(env.get_observed_ancestry_hash(), observed)
        by_index = ShortSightedEnvironment(world)
        by_index.step_index(1)
        self.assertEqual(env.step(empty), by_index.step_index(3))
        self.assertEqual(env.get_observation(), by_index.get_observation())
        self.assertEqual(env.get_visited(), [0, 1, 3])
        self.assertEqual(env.get_action_costs(), by_index.get_action_costs())
        self.assertEqual(env.get_observation()["nodes"][3]["outcome_likelihood"], [0] * 15 + [1])
        self.assertEqual(env.get_observed_ancestry_hash(), observed)
        self.assertEqual(env.get_action_frontiers_ancestry_hash(), {straight: 2, room: 4})
        self.assertNotIn(str(empty), short_sighted_map(env))
        self.assertEqual(short_sighted_map(env)[str(room)], "hidden")
        with self.assertRaises(ValueError):
            env.step(empty)
        self.assertEqual(env.step(room), by_index.step_index(4))
        self.assertEqual(env.get_observation(), by_index.get_observation())
        self.assertEqual(env.get_observed_ancestry_hash()[empty], 3)

    def test_public_observation_is_portable_and_detached(self):
        other = ShortSightedEnvironment(self.world)
        self.env.step(42000000294)
        snapshot = self.env.get_observation()
        self.assertEqual(json.loads(json.dumps(snapshot, allow_nan=False)), snapshot)
        self.assertEqual(snapshot["starter_direction"], 3)
        crossing = snapshot["nodes"][1]
        self.assertEqual(crossing["children"], [2, 3, 4, -1, 5])
        self.assertEqual(crossing["branch_attempt_likelihood"], [1, 1, 1, 0, 1])
        # No ground truth is sent for the hidden final branch until it is visited.
        self.assertEqual(snapshot["nodes"][5]["outcome_likelihood"], [1] * 16)
        self.env.step(494826422153510928)
        self.assertEqual(sum(self.env.get_observation()["nodes"][5]["outcome_likelihood"]), 1)
        self.assertEqual(snapshot["nodes"][5]["outcome_likelihood"], [1] * 16)
        self.assertEqual(other.get_observed_count(), 2)

    def test_nonfrontier_step_has_no_effect(self):
        original = self.env.get_observation()
        for key in (42, 0, 494826422153510924):
            with self.assertRaises(ValueError):
                self.env.step(key)
        self.assertEqual(self.env.get_observation(), original)

    def test_map_does_not_disclose_hidden_exit_placement(self):
        slot = "494826422153510928"
        for seed, real in ((16, False), (-1, True)):
            env = ShortSightedEnvironment(generate_stronghold(seed, -23, 15))
            self.assertEqual(short_sighted_map(env)["42"], "visited")
            self.assertNotIn(slot, short_sighted_map(env))
            env.step(42000000294)
            self.assertIn(int(slot), env.get_action_frontiers_ancestry_hash())
            self.assertEqual(short_sighted_map(env)[slot], "hidden")
            if real:
                env.step(int(slot))
                self.assertEqual(short_sighted_map(env)[slot], "visited")

    def test_map_limits_narrow_door_disclosure(self):
        seen = set()
        for seed in range(40):
            env = ShortSightedEnvironment(generate_stronghold(seed, -23, 15))
            for _ in range(20):
                frontier = env.get_action_frontiers_ancestry_hash()
                if not frontier or env.done():
                    break
                view = short_sighted_map(env)
                nodes = env.get_observation()["nodes"]
                for key, i in frontier.items():
                    mask = nodes[i]["outcome_likelihood"]
                    if sum(mask) in (2, 6):
                        expected = "library" if sum(mask) == 2 else "obscured"
                        self.assertEqual(view[str(key)], expected)
                        seen.add(expected)
                if len(seen) == 2:
                    return
                env.step_index(next(iter(frontier.values())))
        self.fail(f"Missing narrow door cases, found {seen}")
        self.assertEqual(self.env.get_elapsed_time(), 0)

    def test_full_signed_seed_range_and_path_to_portal(self):
        for seed in (-2**63, 2**63 - 1):
            world = generate_stronghold(seed, 18, -23)
            env = ShortSightedEnvironment(world)
            # Traverse the ground-truth parent links, checking the Java mixin's
            # unsigned remainder after wrapping long multiplication at each edge.
            pieces = [world.get_piece(i) for i in range(len(world))]
            target = next(piece for piece in pieces if piece["piece_type"] == 7)
            path = []
            while target["parent"] != -1:
                path.append(target["ancestry_hash"])
                parent = pieces[target["parent"]]
                value = parent["ancestry_hash"] * 1000000007 + target["which_child"]
                self.assertEqual((value % 2**64) % (2**61 - 1), target["ancestry_hash"])
                target = parent
            for key in reversed(path):
                self.assertFalse(env.done())
                env.step(key)
            self.assertTrue(env.done())
