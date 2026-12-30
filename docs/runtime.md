# Runtime protocol and statistics

## Offline installation

At startup the mod checks the runtime in `.eye_inside_next/` on its control thread. File validation, installation, and failures never gate world entry. The installer verifies the platform, the ZIP digest, and all file digests before testing the staged backend over loopback. A successful protocol handshake and bundled core scan permit the switch. The installer restores the previous files if the switch is interrupted. It keeps the old `.eye_inside/` tree separate.

The mod manages `runtime/` and `bundled-cores/` together. Only the two launch paths in `config.json` belong to the installer. Game settings remain in `strongholdOptions.json`. Logs go under `.eye_inside_next/logs/`. Additional cores live under `.eye_inside_next/cores/` and are never replaced during repair.

## Connection lifecycle

StrongholdTrainer listens on an ephemeral port on `127.0.0.1` and starts the bridge with `python -E -s -B -u server.py --port <port>`. Each message is one line of UTF-8 JSON. The player can change cores manually. A missing selected ID keeps its saved overrides and pauses sampling. The client waits for a reply before sending the next request. Standard output and standard error go to separate logs.

The following lines show a request, a successful reply, and an example error reply.

```jsonl
{"cmd":"hello","params":{"protocol":2,"modVersion":"1.0.0"}}
{"ok":true,"result":{"protocol":2,"backendVersion":"1.0.0-rc.2"}}
{"ok":false,"error":{"code":"bad_request","message":"Invalid repetition mode"}}
```

| Command | Behavior |
| --- | --- |
| `capabilities` | Returns environments, models, core fields in registration order, the default core, the hardware thread count, and per-ID messages in `core_errors`. The core list can be empty. |
| `select_env`, `select_model` | Confirm `short_sighted` and `eye_belief`. Select a core with `config.model.core`. |
| `begin` | Creates an environment from a signed 64-bit `worldSeed`, `chunkX`, `chunkZ`, and optional configuration. |
| `step` | Validates a nonempty `action_frontiers` array of decimal hash strings in order. Sampling starts on the last observation only after every step succeeds. On failure the bridge replays the confirmed history. |
| `configure` | Applies `config` to the existing environment. If present, `model.cores` supplies a complete snapshot of overrides for all installed cores. |
| `preview` | Resolves the draft `core`, `thread_count`, `max_mean_seconds`, and `overrides` in a temporary worker. Active sampling continues unchanged. |
| `reload_cores` | Rereads manifests, migrates compatible settings, restarts sampling at the current position, and returns updated capabilities. |
| `poll` | Returns `running` and optionally `belief_digest`. Java schedules the next poll after the game receives the previous reply. |
| `stop`, `shutdown` | End the current stronghold session or close the connection, respectively. |

This configuration sets shared options and a manual pilot round count for the `baseline` core. A `thread_count` of zero selects Auto. Omit particle count fields set to Auto.

```json
{
  "environment": {},
  "model": {
    "core": "baseline",
    "max_mean_seconds": 0.51,
    "thread_count": 0,
    "seed": 42,
    "repetition_mode": "fixed",
    "runs_per_observation": 20,
    "min_unique_ancestors": 0,
    "paused": false,
    "cores": {"baseline": {"pilot_rounds": 3}}
  }
}
```

When the world, observation, core, or sampling parameters change, the scheduler discards old statistics and terminates obsolete native work. Java also checks the session and sampling generation on each reply. Revisiting a room can reuse existing results. Sampling stops when the player reaches the portal, leaves the stronghold, switches to Native, or exits the world. On reconnect, the mod restores the path with `begin` and a batch `step`.

## Map visibility

Protocol 2 adds an optional `map_view` object to successful `begin` and `step` replies. It is the complete set of display permissions for this observation, keyed by unsigned decimal ancestry hash. The bridge creates it independently of the sampler. A pending or failed estimate leaves the floor plan available. Polls only update sampling state.

| Value | Display permission |
| --- | --- |
| `visited` | Entered in the environment, including inferred ancestors. The client tracks physical visits separately. |
| `known` | The observed room type determines its footprint. |
| `library` | The footprint is known. Hide the height variant and upper chest. |
| `obscured` | Show a uniform 5 × 5 threshold behind a narrow door. |
| `hidden` | Show a white 5 × 5 threshold even if placement failed. Use the original attempted child slot. |

The Java projection applies these permissions before computing bounds, overlaps, hover targets and labels. In Exploration and Fog, only visited rooms supply elevations or stair markers. Frontier previews use a five-block vertical span anchored to the public threshold. Stair and Five Way markings use only the confirmed room’s local geometry and orientation. Door markers never compare floor heights. Native marks entered rooms only. Full mode uses the local generator layout. To add an environment, register its disclosure function in `bridge/eye_inside/floor_map.py` and define the events it accepts. Short Sighted accepts room entries only. No map data goes to sampling workers.

## Estimators

Each run is an independent Bootstrap run, including all pilot rounds and the final round scheduled by the core. The first run uses the configured sampling seed. Later runs draw their own seeds from a stream initialized with that seed. The bridge updates statistics online, so memory usage scales with the number of statistics it tracks.

For run `j`, let `Z_j` be the marginal likelihood estimate, `N_j` the final target count, and `K_j` the actual population after final resampling. The bridge follows the benchmark's `populationLogMass` convention. Without final resampling, the particles have normalized weights and total posterior mass `Z_j`. With final resampling, the particles have equal weights and total mass `Z_j K_j/N_j`. A run with `K_j = 0` may still have nonzero evidence.

For each run, the bridge combines frontier probabilities before estimating error across runs. A forward door includes the frontiers in its subtree. The way back combines sibling branches along the parent chain. This preserves covariance between branches. The bridge does not renormalize door probabilities to sum to one.

A hidden Five Way exit keeps its label and contributes to both forward and backtrack estimates even if no room generated behind the wall. Its hash uses the original child slot. Only real rooms can be visited by hash. Visibly absent exits and unattempted slots have no label and contribute no probability.

Let `R` be the number of completed runs. For a given statistic, `D_j` and `A_j` are its conditional denominator and first-moment numerator, each multiplied by the run's posterior mass. For a door, the conditional denominator is one and the numerator is the conditional door probability. The calculation scales by the largest log mass and accumulates residuals with a weighted Welford update.

```text
mean = sum(A_j) / sum(D_j)
SE² = R / (R - 1) × sum((A_j - mean × D_j)²) / sum(D_j)²
statistic-equivalent ESS per run = posterior variance / (R × SE²)
evidence-equivalent ESS per run  = 1 / (mean(1/N_j) + sample_variance(Z_j) / mean(Z_j)²)
```

For a door, the posterior variance is `p(1-p)`. Other features use pooled second moments. With only one positive-mass contribution, both the standard error and door ESS are unavailable. Identical estimates can give an empirical standard error of zero, in which case the door ESS reads **N/A**. The evidence variance estimate includes runs with zero evidence. If every run has zero posterior mass, the display shows **N/A** and sampling can continue. In repeated modes, ancestor count, door ESS, and evidence ESS never suppress a valid estimate.
