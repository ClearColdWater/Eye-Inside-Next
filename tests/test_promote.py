"""Exercise first-release publication in disposable local Git repositories."""

import contextlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import promote


class PromotionTests(unittest.TestCase):
    def setUp(self):
        # Never inherit a hook's index, a user's signing settings, or network transports.
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="file",
                   GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid",
                   GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.invalid")
        self.enterContext(mock.patch.dict(os.environ, env, clear=True))
        build = promote.ROOT / "build"
        build.mkdir(exist_ok=True)
        temp = Path(self.enterContext(tempfile.TemporaryDirectory(dir=build)))
        self.work = temp / "output"
        self.work.mkdir()
        self.root = temp / "private source"
        self.java = self.root / "StrongholdTrainer"
        bench = self.root / "bench"
        for repo in (self.root, self.java, bench):
            repo.mkdir()
            promote.git(repo, "init", "--quiet", "--initial-branch=main")

        self.benchmark = self.commit_file(bench, "README.md", "Public benchmark")
        self.upstream = self.commit_file(self.java, "README.md", "Upstream")
        self.base = self.commit_file(self.java, "gradlew", "#!/bin/sh", executable=True)
        self.enterContext(mock.patch.object(promote, "HISTORY", self.base))
        self.commit_file(self.java, "src/Trainer.java", "Private draft")
        self.pin_java(self.commit_file(self.java, "src/Trainer.java", "Candidate"))

        promote.git(self.root, "update-index", "--add", "--cacheinfo", f"160000,{self.benchmark},bench")
        self.commit_file(self.root, ".gitmodules", "Private submodule locations")
        self.revision = self.commit_file(self.root, "tools/release.sh", "#!/bin/sh", executable=True)

    @staticmethod
    def commit_file(repo, name, content, executable=False):
        file = repo / name
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_bytes((content + "\n").encode())
        promote.git(repo, "add", "--", name)
        if executable:
            promote.git(repo, "update-index", "--chmod=+x", name)
        promote.git(repo, "commit", "--quiet", "-m", f"Test fixture for {name}")
        return promote.git(repo, "rev-parse", "HEAD")

    def pin_java(self, revision):
        self.java_revision = revision
        promote.git(self.root, "update-index", "--add", "--cacheinfo",
                    f"160000,{revision},StrongholdTrainer")

    def preview(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return promote.prepare(self.root, self.work, "1.2.3", offline=True)

    def test_first_release_preserves_trees_and_only_public_history(self):
        (java, trainer), (main, release) = self.preview()
        self.assertEqual(promote.git(main, "rev-list", release), release)
        self.assertEqual(promote.git(java, "rev-list", trainer).splitlines(),
                         [trainer, self.base, self.upstream])
        self.assertEqual(promote.git(java, "rev-parse", f"{trainer}^{{tree}}"),
                         promote.git(self.java, "rev-parse", f"{self.java_revision}^{{tree}}"))

        for repo, commit, path in ((main, release, "tools/release.sh"), (java, trainer, "gradlew")):
            self.assertTrue(promote.git(repo, "ls-tree", commit, path).startswith("100755 blob "))
        for name, sha, repository in (
                ("StrongholdTrainer", trainer, "Eye-Inside-StrongholdTrainer"),
                ("bench", self.benchmark, "Eye-Belief-Bench")):
            self.assertEqual(promote.git(main, "ls-tree", release, name), f"160000 commit {sha}\t{name}")
            key = f"submodule.{name}"
            config = ("config", "--blob", f"{release}:.gitmodules", "--get")
            self.assertEqual(promote.git(main, *config, f"{key}.path"), name)
            self.assertEqual(promote.git(main, *config, f"{key}.url"),
                             f"https://github.com/ClearColdWater/{repository}.git")
        self.assertEqual(promote.git(self.root, "rev-parse", "HEAD"), self.revision)
        self.assertEqual(promote.git(self.java, "rev-parse", "HEAD"), self.java_revision)

    def test_rejects_unreviewed_project_files(self):
        self.commit_file(self.root, "unreviewed.txt", "Unreviewed")
        with self.assertRaisesRegex(SystemExit, "unreviewed.txt"):
            self.preview()

    def test_rejects_unreviewed_trainer_files(self):
        self.pin_java(self.commit_file(self.java, "unreviewed.txt", "Unreviewed"))
        promote.git(self.root, "commit", "--quiet", "-m", "Pin unreviewed trainer")
        with self.assertRaisesRegex(SystemExit, "unreviewed.txt"):
            self.preview()

    def test_rejects_missing_benchmark_pin(self):
        promote.git(self.root, "update-index", "--force-remove", "bench")
        promote.git(self.root, "commit", "--quiet", "-m", "Missing benchmark pin")
        with self.assertRaisesRegex(SystemExit, "pinned bench submodule"):
            self.preview()
