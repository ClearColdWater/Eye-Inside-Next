# Build and test Eye Inside Next

These commands build the Windows x64 package. For other platforms and candidate builds, see [Building and releasing](release.md). Run PowerShell from the project root. Building the bundled Astra core from source requires Git on PATH to apply the [far-sight changes](astra-far.md) in a temporary directory. The backend uses the [Eye Belief benchmark](../bench/) submodule. The Java mod builds from the [StrongholdTrainer](../StrongholdTrainer/) submodule. Initialize both on a fresh clone and after pulling changes to their pinned revisions.

```powershell
git submodule update --init --recursive
```

For a backend-only build, `git submodule update --init -- bench` is sufficient. You can also point `tools/build.py --bench-dir` at a separate benchmark checkout. The in-game Baseline always uses its own archived submission.

## Standalone Python wheel

For installation and examples, see the [Python API guide](python-api.md). To build the wheel from source, use 64-bit CPython 3.11, the `bench/` submodule and a C++23 compiler for the target platform. You can build it without Java, Gradle or the trainer submodule.

```sh
python -m pip install -r requirements-build.txt
python tools/build_wheel.py
python tools/test_wheel.py
```

The wheel in `dist/` contains the `eye_inside` package, the native environment and the cores selected in `release.toml`. The test installs it offline in a fresh virtual environment, runs each core and removes the package. To build and install directly from the checkout, run `python -m pip install .`.

## Windows x64

The tested Windows toolchain uses 64-bit CPython 3.11, pybind11 3.0, MSYS2 UCRT64 GCC 16.2, JDK 17, and Gradle Wrapper 8.14. Put `python`, `g++`, `javac`, and `java` on `PATH`. The compiler must support C++23 explicit object member functions and linking with `-lstdc++exp`. Set `CXX` to use a specific `g++` executable.

```powershell
python -m pip install -r requirements-build.txt
python tools/build.py --all
python tools/check_core.py baseline
python tools/check_core.py astra-persistent-v58
python tools/test.py
python tools/build_wheel.py
python tools/test_wheel.py
.\StrongholdTrainer\gradlew.bat -p StrongholdTrainer remapJar -PtargetPlatform=windows-x64
python tools/test_java.py
python tests/integration_cores.py
python tools/package.py
python tools/test_package.py
python tools/release_assets.py --local
```

## What the checks cover

- Gradle produces an intermediate JAR. Use the platform JAR in `dist/` for installation. Packaging downloads a pinned portable Python archive on the build machine and verifies its SHA-256.
- `tools/test_package.py` launches the installer and both real filters from the finished JAR in a fresh game directory. The Java tests run without Minecraft.
- `tools/check_core.py <id>` checks local sources, build fingerprints, the installed binary, and all bundled files. It also validates the settings preview and samples a real observation.
- `tools/test.py` tests the installed Python code and native extensions, including a live loopback connection, room changes, replay, pausing, and statistics. After editing `bridge/`, run `tools/build.py` to refresh the runtime first.
- `tools/test_java.py` compiles the configuration, message, and session classes against the Java 17 API, then starts the real Python backend and core. It looks for Gson in the Gradle cache. To supply the JAR manually, pass `--gson path\to\gson-2.8.0.jar`.
- `tests/integration_cores.py` builds a second core with runtime assets and variable resampled population sizes in a temporary instance. It tests running without settings, enum registration, replacement under the same ID, and switching cores. It leaves the normal game directory untouched.

## Run a development client

For a development instance, install the backend with `python tools/build.py --minecraft-dir StrongholdTrainer/run`. Then run `.\scripts\dev.ps1 -Task runClient` from `StrongholdTrainer/`. The development JAR uses this staged backend. Keep it separate from a release installation.

## Add a submission

Follow [Adding or upgrading a core](adding-a-core.md) to archive, register, and verify a submission. Build a standalone ZIP from trusted sources with a distinct ID that the release does not reserve.

```powershell
python tools/build.py --submission 'D:\Filters\candidate\submission' --id candidate --name 'Candidate' --version 1.0 --package-core
```

Each submission must provide `submission.hpp` and may include other headers and read-only resources. To expose internal parameters, add `--settings 'D:\Filters\candidate\settings.hpp'`. Without an adapter, the submission controls its own policy.

**Build and run only trusted submissions.** Both operations execute native code. Separate worker processes allow version switching, cancellation of obsolete work, and isolation of symbols with the same name.

Register reusable cores in `adapters/<id>/core.toml`, following [Astra Persistent v58](../adapters/astra-persistent-v58/core.toml). Build them with `--all` or repeated `--core <id>` options. Different IDs can coexist. A new version with the same ID inherits compatible manual values, while unset fields follow the new defaults. You can recompile a core without rebuilding the mod JAR. See [Developing a particle filter core](cores.md).

## Shared environment headers

When developing across sibling checkouts, edit the shared headers in `Eye Belief Reforged/src/env/`. Run `python tools/sync_environment.py` to compare them with `Eye-Belief-Bench/env/` and the Next `bench/env/` submodule. Add `--write` to copy the four headers in that order. This leaves benchmark submissions and Git revisions untouched. The normal build only needs the pinned submodule.

## Repository layout

- [bench/](../bench/) pins the benchmark repository, including its original `submission/`. The backend uses its `benchmark/`, `sampler/`, and `env/` directories.
- [submissions/](../submissions/) stores original submissions and SHA-256 inventories by family and version. The in-game [Baseline](../adapters/baseline/core.toml) uses the [archived 1.0.0 copy](../submissions/baseline/1.0.0/submission/). [adapters/](../adapters/) defines the in-game budgets and menu fields. The installer maintains `.eye_inside_next/bundled-cores/` separately from user packages.
- `cpp/environment/` provides world generation, Short Sighted and Far Sighted environments, and public observations. `cpp/sampling/` reuses the benchmark's Bootstrap scheduler and posterior features. `cpp/config/` handles typed settings.
- `bridge/` handles the local protocol, live updates, scheduling, and online statistics. See [Runtime protocol and statistics](runtime.md).
- [StrongholdTrainer/](../StrongholdTrainer/) contains the Fabric mod and Java integration. For either submodule, commit changes in its own repository first, then stage the updated submodule path in this repository to record the new commit ID.
