import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import package

import build
from check_core import verify_resources


class RegisteredCoreTests(unittest.TestCase):
    def test_display_version_appears_once(self):
        for core, expected in (("baseline", "Baseline 1.0.0"), ("astra-persistent-v58", "Astra Persistent v58")):
            spec = build.read_specification(build.ADAPTERS / core / "core.toml")
            self.assertEqual(build.versioned_name(spec["name"], spec["version"]), expected)

    def test_astra_patch_is_independent_of_git_line_endings(self):
        spec = build.read_specification(build.ADAPTERS / "astra-persistent-v58/core.toml")
        with tempfile.TemporaryDirectory(dir=build.BUILD) as tmp:
            for mode in ("false", "true"):
                dest = Path(tmp) / mode
                with patch.dict("os.environ", GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.autocrlf",
                                GIT_CONFIG_VALUE_0=mode):
                    build.stage_submission(spec, dest)
                self.assertNotIn(b"\r", (dest / "reach.hpp").read_bytes())
            verify_resources(Path(tmp) / "false", Path(tmp) / "true")
        build.verify_archive(spec["submission"])

    def test_baseline_uses_its_versioned_archive(self):
        spec = build.read_specification(build.ADAPTERS / "baseline/core.toml")
        archive = build.ROOT / "submissions/baseline" / spec["version"] / "submission"
        self.assertEqual(spec["submission"], archive)
        build.verify_archive(archive)


class CorePackagingTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(dir=build.BUILD)
        self.addCleanup(work.cleanup)
        self.source = Path(work.name) / "submission"
        self.runtime = Path(work.name) / "bin" / "submission"
        self.data = b"\x00\xff\r\n"
        for folder in (self.source, self.runtime):
            (folder / "data").mkdir(parents=True)
            (folder / "data/lookup table.dat").write_bytes(self.data)
        digest = hashlib.sha256(self.data).hexdigest()
        self.inventory = self.source.parent / "SHA256SUMS"
        self.inventory.write_text(f"{digest}  submission/data/lookup table.dat\n", encoding="utf-8")

    def test_inventory_detects_changes_even_if_the_installation_matches(self):
        build.verify_archive(self.source)
        self.assertEqual(verify_resources(self.source, self.runtime), 1)
        for folder in (self.source, self.runtime):
            (folder / "data/lookup table.dat").write_bytes(b"modified")
        with self.assertRaisesRegex(SystemExit, "lookup table"):
            build.verify_archive(self.source)

    def test_inventory_is_required_for_archived_submissions(self):
        self.inventory.unlink()
        with self.assertRaisesRegex(SystemExit, "Missing archive inventory"):
            build.verify_archive(self.source)

    def test_runtime_files_must_match_exactly(self):
        table = self.runtime / "data/lookup table.dat"
        table.write_bytes(self.data[:-1])
        with self.assertRaisesRegex(SystemExit, "changed.*lookup table"):
            verify_resources(self.source, self.runtime)
        table.unlink()
        with self.assertRaisesRegex(SystemExit, "missing.*lookup table"):
            verify_resources(self.source, self.runtime)
        table.write_bytes(self.data)
        (self.runtime / "other.dat").touch()
        with self.assertRaisesRegex(SystemExit, "unexpected.*other.dat"):
            verify_resources(self.source, self.runtime)

    def test_zip_includes_only_current_revision_and_its_manifest(self):
        import json
        base = self.source.parent / "example"
        (base / "bin-old").mkdir(parents=True)
        (base / "bin-old/unused.so").write_bytes(b"stale")
        (base / "bin-active").mkdir()
        (base / "bin-active/native.so").write_bytes(b"native")
        manifest = {"version": "0.1", "files": {"bin-active/native.so": "digest"}}
        (base / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        with patch.object(build, "ROOT", self.source.parent):
            with zipfile.ZipFile(build.package_core(base)) as archive:
                self.assertEqual(set(archive.namelist()),
                                 {"example/manifest.json", "example/bin-active/native.so"})

    def test_release_has_pinned_interpreters(self):
        self.assertEqual(set(package.RUNTIMES),
                         {"windows-x64", "linux-x64", "macos-x64", "macos-arm64"})
        for _, digest in package.RUNTIMES.values():
            self.assertRegex(digest, r"^[0-9a-f]{64}$")

    def test_reserved_ids_cannot_be_packaged_as_user_cores(self):
        for core in build.BUNDLED:
            with patch("sys.argv", ["build.py", "--core", core, "--package-core"]):
                with self.assertRaisesRegex(SystemExit, "reserved"):
                    build.main()
