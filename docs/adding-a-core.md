# Adding or upgrading a particle filter core

Run these steps from the project root to install a submission from `temp/` into the local `build/` directory. The examples use Astra Persistent v58. Substitute the appropriate ID and version for another core.

For Astra derivatives, follow the [far-sight migration guide](astra-far.md) as well. It covers the shared overlay, generation constraints, native checks and repeatable failure cases.

## 1. Review the submission

Locate the directory that directly contains `submission.hpp`. Check its header dependencies, runtime files, and read/write behavior against the [submission contract](../bench/docs/submission.md). The build loads native extensions and runs registration code, so confirm the source is trusted. Look for links outside the directory, missing data, and dependencies on external services.

Trace the `Submission` constructor, `getRoundCfg`, and `getNextProposalContext`. Record the budget formulas, observation-size thresholds, relationship between pilot and final rounds, resampling strategy, and adjustable members. Look for resources loaded on demand. For example, v58 skips part of its computation when `reach.dat` is missing, even though sampling may still succeed.

## 2. Choose an ID and archive the original

- Archive originals by family and version in `submissions/<family>/<version>/submission/`. For example, the archive for `astra-persistent-v58` is `submissions/astra-persistent/v58/submission/`. Keep the display name and version separate in `adapters/<id>/core.toml`.
- Use a distinct ID for each selectable version. For example, a future `astra-persistent-v59` could coexist with `astra-persistent-v58`. Reuse an ID only for an intentional in-place update where players should keep compatible settings.
- Check the absolute paths of the source and archive. If the version already exists, compare its inventory. Reuse it if the contents match. If they differ, give the new submission a distinct version and keep both.

Before moving any files, generate an inventory of every file, including nested files and binary resources. Store [SHA256SUMS](../submissions/astra-persistent/v58/SHA256SUMS) beside `submission/` in the version directory. Sort by relative path and use UTF-8 with LF endings. Each line contains a lowercase digest, two spaces, and a path starting with `submission/`, with `/` as the separator. After moving the submission, check both the file list and every digest. Keep the original inventory while investigating any discrepancy.

For a new version, replace the two paths below with the actual source and an unused destination. Run the example with Python from the project root. It refuses to overwrite an existing directory.

```python
from pathlib import Path
from tools.build import file_digests

source = Path("temp/GPT-6.3-Astra-persistent-v59")
release = Path("submissions/astra-persistent/v59")
if not (source / "submission.hpp").is_file():
    raise FileNotFoundError(source / "submission.hpp")
lines = [f"{digest.hex()}  submission/{path}\n" for path, digest in file_digests(source)]
release.mkdir(parents=True, exist_ok=False)
(release / "SHA256SUMS").write_text("".join(lines), encoding="utf-8", newline="\n")
```

After checking both paths, move the entire source directory into the version directory and name it `submission`. From the project root, run `from tools.build import verify_archive` and `verify_archive(release / "submission")` in Python to verify the archive. The builder repeats this check before compiling registered archives with `--all` or `--core`.

Keep archived submissions unchanged. For Baseline, copy `bench/submission/` into its [version directory](../submissions/baseline/1.0.0/) and leave the benchmark's original in place. Updating the benchmark leaves the archived Baseline version unchanged.

## 3. Register the game interface

Create or update [core.toml](../adapters/astra-persistent-v58/core.toml) in `adapters/<id>/`. Use a relative path to the selected version's `submission/`. For adjustable parameters, add [settings.hpp](../adapters/astra-persistent-v58/settings.hpp) alongside the TOML file. You can omit `settings` if the core has no adjustable parameters. See the [core development guide](cores.md) for field declarations.

For a new bundled core, add the ID to `[cores].bundled` in [release.toml](../release.toml). Keep `[cores].default` set to `baseline` for the current release. `--bundled` builds just the listed adapters. Independently distributed cores need an unused, unreserved ID and can leave `release.toml` unchanged.

1. **Choose which settings to expose.** Prefer parameters the author provides that users can set before a run. Leave trained weights, scheduling decisions made during sampling, and derived values to the core. Use the shared settings for the budget, repetition mode, Fixed count, Single ancestor threshold, threads, and seed.
2. **Keep preview and sampling consistent.** When generating field descriptions or previews, `submission == nullptr`. Compute valid defaults using the submission's initialization rules. Apply the same rules to the freshly constructed submission during sampling, then apply manual overrides. Check whether the constructor already used a parameter before the override could take effect.
3. **Distinguish Auto from fixed defaults.** Use `auto_description` only for values recomputed on each run. Fixed fields take their defaults from the adapter. The game appends the default to the tooltip. Use `requires_positive` to control whether a dependent field is editable. Java preview ignores manual values for all Auto-capable fields. If an automatic value depends on a manual override for another Auto field, keep the derived value internal or update the preview logic and add tests.
4. **Check budget scaling and compatibility.** The game accepts any positive finite budget in seconds. If the submission uses two budget tiers, scale the budget continuously according to the core's allocation rule. Check the 0.5 s and 2 s targets, rounding, minimum particle counts, and capacity limits. Preserve keys and types when the meaning stays the same. Change the key when the meaning changes. Keep compatible explicit values and let unset fields follow new defaults.

## 4. Verify and document the core

Add core-specific tests in `tests/test_<name>.py`. Cover budgets between the original tiers, both sides of observation-size thresholds, manual overrides, returning to Auto, and invalid input. Use real observations to check each round's target and final resampling behavior. For example, v58 runs a pilot starting at 25 observed nodes. A manual override of the final target also affects the pilot particle count.

```powershell
python tools/build.py --all
python tools/check_core.py astra-persistent-v58
python tools/test.py
python tools/test_java.py
python tests/integration_cores.py
```

The core check verifies the inventory, installed resources, preview, and a real sample. The development installation uses `build/.eye_inside_next/runtime/backend/` for the bridge, `build/.eye_inside_next/bundled-cores/<id>/` for bundled cores and `build/.eye_inside_next/cores/<id>/` for additional cores. The integration test uses a separate installation and a test core to exercise switching, resource updates, and replacement under the same ID. For configuration migrations, also test compatibility with old and new fields.

To distribute a separate core, run `python tools/build.py --core <id> --package-core` with the registered ID on each target platform. The [installation guide](cores.md#install-and-distribute-cores) explains how to install the ZIP from `dist/`. The development builder refuses to overwrite a release with an embedded interpreter.

Update the core documentation. Report the archive location, ID and version, exposed fields, decisions left to the core, differences from the benchmark, checks performed, results, and any untested behavior.
