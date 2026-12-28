"""Preview a tested source snapshot or push it to the two public repositories.

Source repositories and their working trees are read only. All Git writes other
than the explicit public pushes take place in temporary bare repositories.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
STAGING = "ClearColdWater/Eye-Inside-Next-Staging"
PUBLIC = "ClearColdWater/Eye-Inside-Next"
TRAINER = "ClearColdWater/Eye-Inside-StrongholdTrainer"
BENCH = "ClearColdWater/Eye-Belief-Bench"
HISTORY = "dec718110e4262f95ef654687c03daae91f800a4"
# Fail closed if a new top-level entry has not been considered for publication.
MAIN_FILES = set(""".gitattributes .github .gitignore .gitmodules AGENTS.md README.md LICENSE
    StrongholdTrainer adapters bench bridge cpp docs pyproject.toml release.toml requirements-build.txt
    submissions tests tools""".split())
JAVA_FILES = set(""".github .gitignore FORK.md LICENSE README.md build.gradle docs gradle
    gradle.properties gradlew gradlew.bat scripts settings.gradle src util""".split())


def url(repo):
    return f"https://github.com/{repo}.git"


def run(folder, *args, data=None):
    return subprocess.run(args, cwd=folder, input=data, stdout=subprocess.PIPE, check=True).stdout


def git(folder, *args, data=None):
    return run(folder, "git", *args, data=data).decode("utf-8").strip()


def checked_tree(folder, commit, allowed):
    entries = {}
    for row in run(folder, "git", "ls-tree", "-z", commit).split(b"\0"):
        if row:
            meta, name = row.split(b"\t", 1)
            entries[name.decode()] = meta
    unexpected = entries.keys() - allowed
    if unexpected:
        raise SystemExit(f"Review unexpected top-level paths before release: {sorted(unexpected)}")
    return entries


def commit_tree(folder, entries, parent, version):
    rows = b"".join(meta + b"\t" + name.encode() + b"\0" for name, meta in entries.items())
    tree = git(folder, "mktree", "-z", data=rows)
    if parent and tree == git(folder, "rev-parse", parent + "^{tree}"):
        print(f"Already up to date at {parent}")
        return parent
    args = ["commit-tree", tree, "-m", f"Eye Inside Next {version}"]
    if parent:
        args += ["-p", parent]
    commit = git(folder, *args)
    print(git(folder, "show", "--stat", "--format=short", commit))
    return commit


def snapshot(folder, source, revision, public, offline=False):
    # Import objects into a disposable bare repository. Only the new public
    # commit and its public parents will ever be reachable from a pushed ref.
    git(folder.parent, "init", "--bare", "--quiet", "--initial-branch=main", str(folder))
    git(folder, "fetch", "--quiet", "--no-tags", str(source), revision)
    if offline:
        return None
    refs = git(folder, "ls-remote", url(public), "refs/heads/main")
    if not refs:
        return None
    git(folder, "fetch", "--quiet", "--no-tags", url(public), "refs/heads/main")
    return git(folder, "rev-parse", "FETCH_HEAD")


def prepare(root, work, version, offline, *, first_trainer=False):
    revision = git(root, "rev-parse", "HEAD")
    entries = checked_tree(root, revision, MAIN_FILES)
    for path in ("StrongholdTrainer", "bench"):
        if not entries.get(path, b"").startswith(b"160000 commit "):
            raise SystemExit(f"Expected a pinned {path} submodule")
    java_sha = entries["StrongholdTrainer"].split()[2].decode()
    bench_sha = entries["bench"].split()[2].decode()
    java = work / "trainer.git"
    main = work / "main.git"
    print(f"Candidate {revision}\nStrongholdTrainer {java_sha}\nBenchmark {bench_sha}")
    previous = snapshot(java, root / "StrongholdTrainer", java_sha, TRAINER, offline or first_trainer) or HISTORY
    git(java, "merge-base", "--is-ancestor", HISTORY, java_sha)
    git(java, "merge-base", "--is-ancestor", HISTORY, previous)
    trainer_commit = commit_tree(java, checked_tree(java, java_sha, JAVA_FILES), previous, version)
    previous_main = snapshot(main, root, revision, PUBLIC, offline)
    modules = (f'[submodule "StrongholdTrainer"]\n\tpath = StrongholdTrainer\n\turl = {url(TRAINER)}\n'
               f'[submodule "bench"]\n\tpath = bench\n\turl = {url(BENCH)}\n')
    modules_id = git(main, "hash-object", "-w", "--stdin", data=modules.encode())
    entries[".gitmodules"] = f"100644 blob {modules_id}".encode()
    entries["StrongholdTrainer"] = f"160000 commit {trainer_commit}".encode()
    main_commit = commit_tree(main, entries, previous_main, version)
    print(f"{TRAINER} main -> {trainer_commit}\n{PUBLIC} main and v{version} -> {main_commit}")
    return (java, trainer_commit), (main, main_commit)


def approved_candidate(sha):
    runs = json.loads(run(ROOT, "gh", "run", "list", "--repo", STAGING, "--workflow", "build.yml",
                          "--event", "workflow_dispatch", "--commit", sha, "--status", "success",
                          "--json", "headSha,url"))
    if not any(row["headSha"] == sha for row in runs):
        raise SystemExit("No successful manual candidate build for this exact commit")
    print("Validated private candidate:", runs[0]["url"])


def trainer_missing():
    # Query the public owner listing so a missing repository can be previewed
    # without creating one or treating authentication errors as success.
    owner = TRAINER.split("/")[0]
    names = run(ROOT, "gh", "api", "--paginate", f"users/{owner}/repos?per_page=100",
                "--jq", ".[].full_name").decode().splitlines()
    if PUBLIC not in names:
        raise SystemExit(f"Expected the public project repository {PUBLIC}")
    return TRAINER not in names


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("version", help="the release.toml version, without a v prefix")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--publish", action="store_true")
    p.add_argument("--offline", action="store_true", help="preview the first release without contacting GitHub")
    args = p.parse_args()
    if args.offline and args.publish:
        p.error("Offline mode can only preview snapshots")
    version = args.version
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?", version):
        p.error("Expected a semantic version")
    if git(ROOT, "status", "--porcelain", "--ignore-submodules=none"):
        raise SystemExit("Commit the intended candidate and pin clean submodules first")
    sha = git(ROOT, "rev-parse", "HEAD")
    if tomllib.loads(git(ROOT, "show", f"{sha}:release.toml"))["product"]["version"] != version:
        raise SystemExit("Version does not match the candidate")
    if args.publish:
        approved_candidate(sha)
    first_trainer = False
    if not args.offline:
        first_trainer = trainer_missing()
        if first_trainer:
            print(f"First release will create {TRAINER} as a public repository")
        if git(ROOT, "ls-remote", url(PUBLIC), "refs/tags/v" + version):
            raise SystemExit("The public version tag already exists")
        # This fetch deliberately uses the public benchmark URL.
        with tempfile.TemporaryDirectory() as temp:
            git(temp, "init", "--quiet", "--bare")
            bench = git(ROOT, "rev-parse", f"{sha}:bench")
            git(temp, "fetch", "--quiet", "--no-tags", url(BENCH), bench)
    with tempfile.TemporaryDirectory() as temp:
        (java, trainer), (repo, release) = prepare(
            ROOT, Path(temp), version, args.offline, first_trainer=first_trainer)
        if not args.publish:
            print("Preview only. No remote changes.")
            return
        if sha != git(ROOT, "rev-parse", "HEAD"):
            raise SystemExit("Candidate changed during preparation")
        if first_trainer:
            run(ROOT, "gh", "repo", "create", TRAINER, "--public",
                "--description", "Fabric client for Eye Inside Next")
        git(java, "push", url(TRAINER), f"{trainer}:refs/heads/main")
        git(repo, "push", "--atomic", url(PUBLIC), f"{release}:refs/heads/main",
            f"{release}:refs/tags/v{version}")
        print("Public sources pushed. Check the resulting Actions run and draft before release.")


if __name__ == "__main__":
    main()
