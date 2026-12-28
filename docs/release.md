# Building and releasing Eye Inside Next

## Build the player JAR and Python wheel

Build on the target operating system and architecture with CPython 3.11, JDK 17, a C++23 compiler and both pinned submodules. Use the [Windows build and test instructions](build.md#windows-x64). Set `CXX` to the compiler executable. The workflow in [build.yml](../.github/workflows/build.yml) selects the following targets.

| Gradle target | Compiler | Release requirement |
| --- | --- | --- |
| `windows-x64` | MSYS2 UCRT64 GCC | Required, manual gameplay check |
| `linux-x64` | GCC 14 | Required, automated checks |
| `macos-arm64` | Homebrew GCC 15 | Experimental, Eye Inside only |
| `macos-x64` | Homebrew GCC 15 | Experimental, includes Native |

The product version and bundled IDs live in [release.toml](../release.toml). Use the version without a leading `v` for `mod_version`. The Fabric ID stays `stronghold-trainer`. The protocol and core API have separate compatibility numbers.

For example, use these commands for a Linux release build after installing the build dependencies. Start with a clean `dist/` directory.

```sh
export CXX=g++-14
python tools/build_wheel.py
python -m pip install 'auditwheel>=6.8,<7' patchelf twine
mkdir -p build/linux-wheel
mv dist/*.whl build/linux-wheel/
python -m auditwheel repair --plat auto -w dist build/linux-wheel/*.whl
python tools/test_wheel.py
python -m twine check --strict dist/*.whl
version=$(python -c 'import tomllib; print(tomllib.load(open("release.toml","rb"))["product"]["version"])')
bash StrongholdTrainer/gradlew -p StrongholdTrainer remapJar -PtargetPlatform=linux-x64 -Pmod_version="$version"
python tools/package.py
python tools/test_package.py
python tools/release_assets.py --local
```

Gradle produces an intermediate mod. The packaging tool validates the model libraries, builds the selected cores, checks their resource inventories and creates the player JAR in `dist/`. It downloads a specific [python-build-standalone release](https://github.com/astral-sh/python-build-standalone/releases/tag/20261215) and verifies the archive against the SHA-256 pinned in `tools/package.py`. The build cache is `build/downloads/`. The player installer reads the payload from the JAR and never downloads it.

Use a native runner for each platform. Building a Java archive on another platform can check resource selection but cannot validate the target's native extensions. The offline test runs the shipped Java classes and embedded Python in a temporary game directory with no development tools on the child process search path. It exercises fresh installation, repeated startup, interruption, repair, a simulated version change in both directions, preservation of player data and a real sampling session with both bundled cores. It does not launch Minecraft.

## Prepare a candidate

1. Commit changes to the trainer first. Pin the trainer and benchmark commits in the main repository. Keep the benchmark revision publicly accessible.
2. In the private project, set the Actions secret `TRAINER_READ_TOKEN` to a read-only checkout token covering the project and both submodules. The public workflow uses the automatic GitHub token and public sources. No public write token is required in the private project.
3. Push the trainer before the main project. A push to `main` or a pull request triggers the quick Linux checks. Manually run **Build and verify Eye Inside Next** on the exact candidate revision for the full matrix.
4. Review the required Windows and Linux jobs and the optional macOS results. Each successful target must provide both a JAR and a CPython 3.11 wheel. Linux wheels must pass the installation test after the manylinux audit. Keep the working tree and submodules clean.

## Preview and promote

Run the following in the private checkout with Git and an authenticated GitHub CLI. Use a Git identity suitable for public commits.

```sh
python tools/promote.py 1.0.0 --dry-run --offline
python tools/promote.py 1.0.0 --dry-run
```

The offline command previews the first release using local commits. The connected preview checks the public parents, benchmark revision and existing version tag. Inspect the file lists, public submodule URLs, version, and retained Java history. Both previews write Git objects only in temporary repositories. Review the contents of new files within allowed directories before releasing.

**The next command makes the source public immediately.** Run it after source approval and a successful manually dispatched build for the exact main commit.

```sh
python tools/promote.py 1.0.0 --publish
```

The first promotion creates the public trainer repository if needed and preserves the upstream history and all six existing fork commits through `dec7181`. Later changes are published as snapshots. The public main project starts with a single root snapshot and points at the public trainer and benchmark revisions. Subsequent releases extend the two public histories. The script pushes Java first, then the public main branch and version tag together. It never force-pushes or overwrites a version tag. A retry can reuse an identical Java snapshot.

## Approve the binaries

The tag triggers a new build using only public sources. The final job writes a GitHub Release **draft** with each verified JAR and wheel plus `SHA256SUMS`. It rejects missing Windows or Linux pairs, extra versions and duplicate platforms. GitHub marks tags such as `v1.0.0-rc.1` as prereleases through this workflow. Check the draft, confirm which experimental targets passed and record any platform limitations.

Download the Windows JAR from the draft and check its SHA-256. Test it once in a real Fabric 1.16.1 instance with Java 17. Verify world entry during installation, exploration replay, both filters, saved options, the Native pipeline, repair and restart. Publish the draft manually after these checks pass. If a source change is needed, create a new candidate version.

## Optional PyPI release

GitHub Releases work independently of PyPI. Enable [pypi.yml](../.github/workflows/pypi.yml) only when you want published releases, including prereleases, to go to PyPI.

1. Confirm the distribution name `eye-inside-next` and configure a [PyPI Trusted Publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) for `ClearColdWater/Eye-Inside-Next`, workflow `pypi.yml`, environment `pypi`. The Python import is `eye_inside`.
2. Create the `pypi` environment on the public repository, restrict it to release tags and configure review if desired. Set the repository variable `PUBLISH_TO_PYPI` to `true`.
3. Publishing the GitHub draft triggers verification of the tag, release files, checksums and metadata. A separate job uploads the exact wheels with a short-lived identity. To run it later, dispatch the workflow on the published tag.
4. After publication, use a fresh CPython 3.11 environment to install `eye-inside-next==1.0.0` (substitute the released Python version), then check `import eye_inside` and `eye_inside.discover_cores()`.
