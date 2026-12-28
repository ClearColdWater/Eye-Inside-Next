from dataclasses import replace
import unittest

from eye_inside import discover_cores
from eye_inside.settings import Settings


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.baseline = discover_cores()["baseline"]
        self.variant = replace(self.baseline, id="alternative", fields=[
            {"key": "mode", "type": "enum", "options": [{"id": "a"}, {"id": "b"}]}
        ])
        self.cores = {core.id: core for core in (self.baseline, self.variant)}

    def test_compatible_overrides_follow_id_and_shared_settings_survive_removal(self):
        settings = Settings("baseline").update({"model": dict(
            max_mean_seconds=.875, thread_count=3, seed=17, paused=True,
            repetition_mode="fixed", runs_per_observation=9, min_unique_ancestors=111,
            cores={"baseline": {"final_particles": 850, "pilot_rounds": 4, "multi_steps": 2,
                               "min_gamma": .01, "final_resample": False},
                   "alternative": {"mode": "a"}})}, self.cores)
        newer = replace(self.baseline, name="New name", version="2", fields=[
            {"key": "final_particles", "type": "int", "min": 1000},
            {"key": "pilot_rounds", "type": "float"},
            {"key": "multi_steps", "type": "int", "default": 2},
            {"key": "final_resample", "type": "bool", "default": True},
        ])
        alternative = replace(self.variant, fields=[
            {"key": "mode", "type": "enum", "options": [{"id": "b"}]}
        ])
        upgraded = settings.migrate(self.cores, {"baseline": newer, "alternative": alternative})
        self.assertEqual(upgraded.overrides, {"multi_steps": 2, "final_resample": False})
        self.assertEqual(upgraded.cores["alternative"], {})
        only = {"alternative": self.variant}
        self.assertEqual(Settings().core, "baseline")
        missing = settings.migrate(self.cores, only)
        self.assertEqual(missing, settings)
        self.assertEqual(missing.update({"model": {"cores": {"alternative": {"mode": "a"}}}}, only),
                         settings)
        self.assertEqual(missing.migrate(only, self.cores), settings)

    def test_running_settings_distinguish_sampling_from_display_and_repetition(self):
        current = Settings("baseline")
        changed = current.update({"model": dict(
            min_unique_ancestors=100, paused=True, runs_per_observation=4,
            repetition_mode="continuous", cores={"alternative": {"mode": "b"}})}, self.cores)
        self.assertEqual(changed.sampling_key, current.sampling_key)
        self.assertTrue(changed.next_run(0))
        self.assertFalse(changed.next_run(1))
        for option in (dict(core="alternative"), dict(max_mean_seconds=.51), dict(seed=0),
                       dict(thread_count=1), dict(cores={"baseline": {"multi_steps": 4}})):
            with self.subTest(option=option):
                self.assertNotEqual(current.update({"model": option}, self.cores).sampling_key,
                                    current.sampling_key)
        for invalid in ("unknown", 1, False, None):
            with self.assertRaises(ValueError):
                current.update({"model": {"cores": {"alternative": {"mode": invalid}}}}, self.cores)
