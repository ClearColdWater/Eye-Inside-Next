import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build
import build_wheel
import release_assets as assets


class WheelTests(unittest.TestCase):
    def test_payload_is_scoped_to_package_and_active_bundles(self):
        home = build.BUILD / ".eye_inside_next"
        files = dict(build_wheel.wheel_files(home))
        self.assertIn("eye_inside/_environment" + build.SUFFIX, files)
        self.assertIn("eye_inside/__init__.py", files)
        self.assertTrue(all(name.startswith("eye_inside/") for name in files))
        self.assertFalse(any("server.py" in name or "__pycache__" in name for name in files))
        self.assertEqual(files["eye_inside/_bundled/bundled.json"],
                         (home / "runtime/backend/bundled.json").read_bytes())
        import json
        expected = {"eye_inside/_bundled/bundled.json"}
        for core_id in build.BUNDLED:
            prefix = f"eye_inside/_bundled/{core_id}/"
            manifest = json.loads(files[prefix + "manifest.json"])
            expected.add(prefix + "manifest.json")
            for path, digest in manifest["files"].items():
                expected.add(prefix + path)
                self.assertEqual(hashlib.sha256(files[prefix + path]).hexdigest(), digest)
        self.assertEqual(expected, {name for name in files if name.startswith("eye_inside/_bundled/")})

    def test_build_dependencies_match_the_isolated_backend(self):
        import tomllib
        config = tomllib.loads((build.ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        lines = (build.ROOT / "requirements-build.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(config["build-system"]["requires"], lines)


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(temp)
        self.dist = self.root / "dist"
        self.dist.mkdir()

    def add(self, target, platform):
        (self.dist / f"eye-inside-next-1.0.0-{target}.jar").write_bytes(b"mod")
        wheel = self.dist / f"eye_inside_next-1.0.0-cp311-cp311-{platform}.whl"
        wheel.write_bytes(b"python")
        return wheel

    def test_primary_and_experimental_targets_must_be_paired(self):
        self.add("windows-x64", "win_amd64")
        self.assertEqual(len(assets.inventory(self.dist, "1.0.0", local=True).splitlines()), 2)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            assets.inventory(self.dist, "1.0.0")
        self.add("linux-x64", "manylinux_2_38_x86_64")
        self.assertEqual(len(assets.inventory(self.dist, "1.0.0").splitlines()), 4)
        self.add("macos-arm64", "macosx_15_0_arm64")
        extra = self.add("macos-x64", "macosx_15_0_x86_64")
        self.assertEqual(len(assets.inventory(self.dist, "1.0.0").splitlines()), 8)
        extra.unlink()
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            assets.inventory(self.dist, "1.0.0")

    def test_reject_wrong_project_version_tags_and_duplicate_wheels(self):
        wheel = self.add("windows-x64", "win_amd64")
        for old, new in [("next", "other"), ("1.0.0", "1.0.1"), ("cp311", "cp312"),
                         ("win_amd64", "linux_x86_64"), ("win_amd64", "any")]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                assets.wheel_target(wheel.name.replace(old, new), "1.0.0")
        self.add("linux-x64", "manylinux_2_38_x86_64")
        self.add("linux-x64", "manylinux_2_39_x86_64")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            assets.inventory(self.dist, "1.0.0")

    def test_prerelease_version_and_tampered_download(self):
        name = "eye_inside_next-1.0.0rc1-cp311-cp311-win_amd64.whl"
        self.assertEqual(assets.wheel_target(name, "1.0.0-rc.1"), "windows-x64")
        wheel = self.add("windows-x64", "win_amd64")
        self.add("linux-x64", "manylinux_2_38_x86_64")
        (self.dist / "SHA256SUMS").write_text(assets.inventory(self.dist, "1.0.0"))
        wheel.write_bytes(b"changed")
        with patch.object(assets, "ROOT", self.root), patch.object(assets, "VERSION", "1.0.0"), \
                patch("sys.argv", ["release_assets.py", "--tag", "v1.0.0", "--check"]):
            with self.assertRaisesRegex(SystemExit, "SHA256SUMS"):
                assets.main()
