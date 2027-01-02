"""The two bundled languages cover the same settings and argument slots."""
import json
from pathlib import Path
import re
import unittest

from eye_inside.environments import schema

ROOT = Path(__file__).resolve().parents[1]
LANG = ROOT / "StrongholdTrainer/src/main/resources/assets/stronghold-trainer/lang"
PREFIX = "strongholdtrainer.settings."


class SettingsLocalizationTests(unittest.TestCase):
    def test_bundled_settings_and_map_keys(self):
        en, zh = (json.loads((LANG / f"{name}.json").read_text(encoding="utf-8"))
                  for name in ("en_us", "zh_cn"))
        keys = {k for k in en if k.startswith((PREFIX, "strongholdtrainer.map."))}
        self.assertEqual(keys, {k for k in zh if k.startswith((PREFIX, "strongholdtrainer.map."))})
        for key in keys:
            self.assertEqual(en[key].count("%s"), zh[key].count("%s"), key)
        self.assertEqual(zh["strongholdtrainer.map.hover.unknown"], "房间类型未知")
        for env in ("short_sighted", "far_sighted"):
            for section in schema(env)["sections"]:
                self.assertIn(PREFIX + "env.section." + section["id"].lower(), keys)
                for field in section["fields"]:
                    key = PREFIX + "env." + field["id"].lower()
                    self.assertIn(key, keys)
                    self.assertIn(key + ".tip", keys)
                    self.assertEqual(field.get("advanced", False), field["id"] != "stop_at_portal")
        gui = ROOT / "StrongholdTrainer/src/main/java/io/github/mjtb49/strongholdtrainer/gui"
        for name in ("STOptionsScreen", "EyeInsideConfigScreen", "HintsSettingsScreen",
                     "ParticleSettingsScreen", "SettingsText"):
            for key in re.findall(r'\btr\("([a-z_.]+)"[,)]', (gui / f"{name}.java").read_text(encoding="utf-8")):
                self.assertIn(PREFIX + key, keys)
