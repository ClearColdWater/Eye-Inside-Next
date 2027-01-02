# Developing a particle filter core

## Build a submission

Initialize the shared benchmark sources with `git submodule update --init -- bench` from the project root. Use 64-bit CPython 3.11 and the [build dependencies](../requirements-build.txt). You can build the Python backend independently of the Java mod.

A core implements the [Submission interface](../bench/docs/submission.md). The builder copies the submission into a temporary directory alongside `benchmark/`, `sampler/`, and `env/`, then compiles it into a Python extension. Each core runs in its own process and working directory, so it can read packaged resources using paths such as `submission/file.dat`. A `Parameters` type is optional.

Register a reusable core in `adapters/<id>/core.toml`. Paths are relative to the TOML file. The example below registers [Astra Persistent v58](../adapters/astra-persistent-v58/core.toml). See [Adding or upgrading a core](adding-a-core.md) for the full workflow.

```toml
id = "astra-persistent-v58"
name = "Astra Persistent v58"
version = "v58"
submission = "../../submissions/astra-persistent/v58/submission"
settings = "settings.hpp"
overlay = "../astra-far"
```

```powershell
python tools/build.py --core baseline --core astra-persistent-v58
python tools/check_core.py baseline
python tools/check_core.py astra-persistent-v58
```

- The `id` selects the core's saved settings. Use 1–64 lowercase ASCII letters, digits, underscores, dots, or hyphens. Start with a letter or digit. The `version` string appears in the UI. Changing code or resources also triggers a rebuild.
- Archive each original under `submissions/<family>/<version>/submission/`. The builder checks registered archives, including [Baseline](../submissions/baseline/1.0.0/), against the `SHA256SUMS` file for that version. One-off `--submission` builds need no source inventory. Run `tools/check_core.py` with the same Python and compiler as the build to check the local installation in `build/.eye_inside_next/`.
- The optional `overlay` directory contains a unified diff named `port.patch` and any extra top-level headers. Building an overlay requires Git. The builder applies it to a temporary copy after archive verification. Overlay changes invalidate the build cache. The package contains the resulting sources and resources. See the [Astra migration guide](astra-far.md).
- Omit `settings` to use the submission without a game adapter. For a one-off build, pass `--submission` and `--id`. The `--bench-dir` option selects the shared `benchmark/`, `sampler/`, and `env/` sources, which default to the directories under `bench/`. Registered cores always use the submission specified in their own `core.toml`.
- The builder switches `manifest.json` only after compilation and schema extraction succeed. Existing workers can keep using the previous `bin-*/` directory. **Reload** starts a new worker. Windows can lock loaded DLLs, so the builder keeps older versions on disk. Before cleaning up, exit the game and keep the entire version directory containing the file named by `binary` in the manifest.
- Exit the game before rebuilding the shared environment extension or changing the Python ABI, protocol, or JAR. You can reload a replacement core in game if its interface stays compatible. Use `--force` if a custom dependency outside the submission and adapter header directories changes.

## Install and distribute cores

The `[cores]` section of [release.toml](../release.toml) sets `default` to `baseline` and lists `baseline` and `astra-persistent-v58` in `bundled`. The default must be a bundled ID. `python tools/build.py --bundled` builds that list. `--all` builds every registered adapter. Both write the release selection to `build/.eye_inside_next/runtime/backend/bundled.json`.

| Path relative to `.eye_inside_next/` | Purpose |
| --- | --- |
| `runtime/backend/` | Bridge, shared environment extension and bundled core list |
| `bundled-cores/<id>/` | Release-managed core. Only IDs in the bundled list are loaded from here. |
| `cores/<id>/` | User-installed core or local development build with a distinct ID |

Use `--minecraft-dir` only for a development instance. The builder refuses to overwrite a release with an embedded interpreter under `runtime/python/`. To ship a core independently, build a ZIP from one registered adapter or a standalone submission. Replace the example paths and ID with yours.

```powershell
python tools/build.py --core candidate --package-core
python tools/build.py --submission ./temp/candidate/submission --id candidate --name Candidate --version 1.0 --package-core
```

The ZIP in `dist/` contains `<id>/manifest.json` and the active revision with its native binary and complete `submission/` directory, including headers and data. Build for each target platform separately. The manifest records the platform, CPython major and minor version, core API version, ordered settings and SHA-256 hashes of the packaged files. Only build and run trusted cores. Build and preview both execute native code.

Extract the matching ZIP into the game's `.eye_inside_next/cores/` so that `cores/<id>/manifest.json` is directly accessible. Use **Reload** after extraction. A user core cannot replace a bundled ID, even when the bundled copy is missing. If a core fails validation, the bridge reports the problem under `core_errors` in [capabilities](runtime.md) and keeps the other cores available. A missing selection stays selected with its settings. Restore that ID and reload, or explicitly select another core to resume sampling.

## Register game settings

See the [Baseline adapter](../adapters/baseline/settings.hpp) and the [enum example](../tests/integration_cores.py). A single `register_settings` declaration defines the field order, previews automatic values, and applies settings during sampling. At build time and during preview, `submission == nullptr`. During sampling, the function receives a freshly constructed submission for the current observation. The core author can maintain the submission while the game developers maintain the adapter.

```cpp
#pragma once
#include "config/settings.hpp"
#include "submission/submission.hpp"

namespace eye_inside {
inline void register_settings(Settings& fields,
                              const EyeBelief::benchmark::SubmissionEnvironment& env,
                              EyeBelief::submission::Submission* submission) {
    using P = EyeBelief::submission::Parameters;
    P defaults;
    auto& p = submission ? submission->parameters : defaults;
    fields.group("General Settings", "Bootstrap");
    fields.add(p, &P::multiSteps, advanced({"multi_steps", "Max Steps per Batch",
        "Maximum generation steps before the next check.", 1, 2147483647}));
    fields.add(p, &P::finalResample, {"final_resample", "Resample at Round End",
        "Resample at the end of each round."});
}
}
```

`Settings::add` infers integer, floating-point, Boolean, and enum types from member pointers. Fixed defaults come from the C++ members at registration time. If there is no member to bind directly, register a local configuration struct and pass the resolved values to the submission's setter. Give enum choices stable string IDs, for example `{{"one", "Normal", Scale::One}, {"two", "Double", Scale::Two}}`.

Wrap a field in `advanced({...})` to set `"advanced": true` in the manifest. The game adds a gold `*` before its label and a warning at the top of its tooltip. The optional Boolean defaults to `false`. It only affects presentation. Both bundled cores mark all their fields as advanced.

For a numeric **Auto** field, compute its value from `env` and explain the rule in `Field.auto_description`. The core recomputes it for each run unless the user supplies an override. Preview uses the current node count, budget, threads, and fixed fields. Before the player enters a stronghold, preview assumes 16 nodes. Manual overrides for dynamic fields take effect during sampling. Switching back to Auto preserves the last manual input for later editing. Use `requires_positive` to enable a dependent field only when a specified numeric field is positive.

The game stores `common` and per-ID `cores` under `eyeInsideConfig` → `model:eye_belief` in `strongholdOptions.json`. For the same core ID, an explicit value survives an update if its key, type, and range remain compatible, even if it matched the old default. Unset fields follow the new defaults. Legacy flat settings have no reliable one-to-one mapping. The game reads the new structure and leaves legacy fields out of requests.

## Baseline budget in game

Let `m` be the node count in the public observation and `T` the budget in seconds. These formulas apply only to the in-game Baseline adapter.

```text
scale = clamp(16 / max(1, m), 0.24, 1)
pilot = max(16,  floor(floor(625  * T) * scale))
final = max(256, floor(floor(5000 * T) * scale))
```

Applying `floor` twice reproduces the original 0.5 s and 2 s budgets. At 32 nodes, 0.5 s gives 156 pilot and 1,250 final particles. At 0.51 s the counts are 159 and 1,275. The upper bound of `UINT32_MAX - 4 × 65536` leaves room for extra offspring during resampling. Manual values specify target counts directly. Other cores receive the original `maxMeanSeconds` and choose how to allocate it.

## Astra Persistent v58 in game

The original directory was `GPT-6.3-Astra-persistent-v58`. The [submission](../submissions/astra-persistent/v58/submission/) and its [SHA-256 inventory](../submissions/astra-persistent/v58/SHA256SUMS) are stored separately. The [game adapter](../adapters/astra-persistent-v58/settings.hpp) registers two fields.

| Game setting | Python key | Behavior |
| --- | --- | --- |
| Final Round Particles | `final_particles` | Auto uses the observation and budget. Manual values must be integers from 256 to 4294705151. |
| ESS Ratio Threshold | `resample_threshold` | Defaults to 0.66 for both rounds. Accepts finite nonnegative values. Zero disables intermediate resampling. |

Let `m` be the current observation's node count and `T` the budget in seconds. The original benchmark uses two budgets, 0.5 s and 2 s. The game preserves the particle counts at both budgets. It scales the unrounded 2 s target linearly with the budget before rounding down.

```text
base  = clamp(11000 * (28 / max(m, 28))^0.44, 5200, 11000)
final = clamp(floor(base * T / 2), 256, UINT32_MAX - 4 * 65536)
```

Below 25 nodes the core runs only the final round. At 25 nodes and above, it first runs a pilot with `clamp(floor(final / 6), 640, 1700)` particles. This formula uses the final target after any manual override. At low budgets the pilot can be larger than the final round. At 25 nodes, the targets are listed in pilot and final order. A budget of 0.1 s gives `[640, 550]`, 0.5 s gives `[640, 2750]`, and 0.51 s gives `[640, 2805]`. **Sampling Details** shows the actual round targets.

The core adjusts steps per batch during sampling and always disables end-of-round resampling. The [Astra far-sight port](astra-far.md) keeps the original observation IDs and builds a shared plan even above 112 nodes. When an ambiguous room has observed children, each particle resolves their coordinates after sampling that room. The original submission and its learned parameters remain archived unchanged.
