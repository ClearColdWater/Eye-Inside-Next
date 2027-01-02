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
| `select_env`, `select_model` | Select `short_sighted` (default) or `far_sighted` with `environment`. Both support `eye_belief`. Select a core with `config.model.core`. |
| `begin` | Creates an environment from a signed 64-bit `worldSeed`, `chunkX`, `chunkZ`, and optional configuration. |
| `step` | Validates either a nonempty `events` array or a legacy `action_frontiers` array of decimal hash strings. Sampling starts on the last observation only after every step succeeds. On failure the bridge replays the confirmed history. |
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

When the world, observation, core, or sampling parameters change, the scheduler discards old statistics and terminates obsolete native work. Java also checks the session and sampling generation on each reply. Revisiting a room can reuse existing results. Sampling stops when the player leaves the stronghold, switches to Native, or exits the world. By default, entering the portal room also stops sampling. On reconnect, the mod restores the path with `begin` and a batch `step`.

## Environment events

`capabilities.environments` provides a separate form schema per environment. Pass the selected values as `config.environment`. Both environments accept `stop_at_portal`. Far Sighted also takes the [visibility settings](playing.md#use-far-sighted) in `FarSightedEnvironment.defaults()`. Selecting another environment or saving changed thresholds replays the run with the new settings.

```jsonl
{"cmd":"select_env","params":{"environment":"far_sighted"}}
{"cmd":"begin","params":{"worldSeed":1444,"chunkX":-23,"chunkZ":15,"config":{"environment":{"WIDTH":160,"stop_at_portal":false}}}}
{"cmd":"step","params":{"events":[{"kind":"ENTER","hash":"42000000294"},{"kind":"BREAK_HIDDEN_WALL","hash":"494826422153510926"}]}}
```

Each hash names the child slot, including failed generation attempts. Legacy actions translate to `ENTER`. Far Sighted accepts `ENTER` for a real child even if the door event was missed. It never invents an earlier peek. `OPEN` and `REMOVE` reveal a view through a solid door. `CLOSE` updates the door and preserves evidence. `BREAK_HIDDEN_WALL` exposes a hidden threshold, including a possible empty slot. Short Sighted consumes room entries only.

The integrated server checks changes to doors and the eye-height row of hidden walls. Java keeps the physical event history separately from the accepted events, which include inferred entries under **Allow Wormholes**. Local sight reports capture both histories and the map permissions at the last acknowledged update.

## Map visibility

Protocol 2 adds an optional `map_view` object to successful `begin` and `step` replies. It is the complete set of display permissions for this observation, keyed by unsigned decimal ancestry hash. The bridge creates it independently of the sampler. A pending or failed estimate leaves the floor plan available. Polls only update sampling state.

`map_frontiers` travels with `map_view` as an array of unsigned decimal ancestry hashes. Both environments compute it from unentered observation leaves whose public outcomes still permit a room. Determine leaves before dropping confirmed empty attempts or clipping the map. The client uses this set for both placed doors and schematic nodes. If an older server omits it, suppress frontier labels. Door totals remain available through the door layer.

For seed 0 at chunk (−23, 15), the entrance observation has nodes 0 → 1, 1 → 2 → 3 and 1 → 4. Only 0 has been entered. Node 1 is actionable. Nodes 3 and 4 are the observation frontiers. Nodes 1 and 2 remain unentered and retain their door estimates.

| Value | Display permission |
| --- | --- |
| `visited` | Entered in the environment, including inferred ancestors. The client tracks physical visits separately. |
| `known` | The observed room type determines its footprint. |
| `library` | The footprint is known. Hide the height variant and upper chest. |
| `short_corridor` | The corridor type is known. Hide the exact length. |
| `dead_end` | Only a solid wall and one or more short corridor lengths remain possible. Show a dashed node with a dead-end tooltip. Keep the leaf eligible until an empty placement is confirmed. |
| `unresolved` | A room and an empty placement are both possible. Show a dashed circle even if a clear opening was observed. |
| `unknown_door` | A room is certain but door type is unknown. Use a solid circle and mask the door width. |
| `obscured` | A room exists behind the observed opening. Draw a solid circle until its type is known. |
| `hidden` | Show a white threshold and a dashed circle at the original attempted child slot, even if placement failed. |

Both sight modes switch to schematic links at the first missing footprint, including short corridors with unknown length. Descendants stay schematic until every ancestor has a public footprint. Their positions depend on observed connections and the last public threshold. Only actual room bounds participate in overlap tests.

The Java projection applies these permissions before computing bounds, overlaps, hover targets and labels. In Exploration and Fog, each anchored room with a recognized type gets a floor derived from its entry Y. Subtract seven blocks for stairs, three for a Five Way and one for other types. Both possible library variants share the lower six blocks. Until the variant is known, only that span participates in slicing. Stair and Five Way markings use only the confirmed room’s local geometry and orientation. Door markers never compare floor heights. Native marks entered rooms only. Full mode uses the local generator layout. To add an environment, register its disclosure function in `bridge/eye_inside/floor_map.py` and define the events it accepts. Short Sighted accepts room entries only. No map data goes to sampling workers.

## Estimators

Each run is an independent Bootstrap run, including all pilot rounds and the final round scheduled by the core. The first run uses the configured sampling seed. Later runs draw their own seeds from a stream initialized with that seed. The bridge updates statistics online, so memory usage scales with the number of statistics it tracks.

For run `j`, let `Z_j` be the marginal likelihood estimate, `N_j` the final target count, and `K_j` the actual population after final resampling. The bridge follows the benchmark's `populationLogMass` convention. Without final resampling, the particles have normalized weights and total posterior mass `Z_j`. With final resampling, the particles have equal weights and total mass `Z_j K_j/N_j`. A run with `K_j = 0` may still have nonzero evidence.

For each run, the bridge computes door totals before estimating error across runs. An unentered observed room uses its own subtree probability, even when the sampler has also seen its children. For example, the 0.60 for a parent can already include 0.25 and 0.35 for its two children. The bridge stops adding descendants once it reaches such a parent. A parent can also include unseen side branches, so its probability can exceed the sum of its observed children. Leaf labels need not sum to one. The way back combines sibling branches along the parent chain. This preserves covariance between branches. The bridge does not renormalize door probabilities to sum to one.

A successful belief digest includes `side_branch_prob` for unentered internal observations. Each value is the unrounded `subtree_portal_prob` of that node minus the sum for its direct observed children. Confirmed empty children contribute zero. This calculation uses the complete observation before any map clipping. Positive remainders appear in amber. Together with leaf subtrees they account for the portal without counting descendants twice. Current exit totals, including backtracking, have a separate display. Missing data suppresses the corresponding breakdown.

A hidden Five Way exit keeps its label and contributes to both forward and backtrack estimates even if no room generated behind the wall. Its hash uses the original child slot. The game accepts only entries into generated rooms. The Python simulator can also check an empty slot by hash. Once the observation confirms `NONE`, the node keeps its index and hash but loses its map label and contributes no probability. Unattempted slots have no node.

Let `R` be the number of completed runs. For a given statistic, `D_j` and `A_j` are its conditional denominator and first-moment numerator, each multiplied by the run's posterior mass. For a door, the conditional denominator is one and the numerator is the conditional door probability. The calculation scales by the largest log mass and accumulates residuals with a weighted Welford update.

```text
mean = sum(A_j) / sum(D_j)
SE² = R / (R - 1) × sum((A_j - mean × D_j)²) / sum(D_j)²
statistic-equivalent ESS per run = posterior variance / (R × SE²)
evidence-equivalent ESS per run  = 1 / (mean(1/N_j) + sample_variance(Z_j) / mean(Z_j)²)
```

For a door, the posterior variance is `p(1-p)`. Other features use pooled second moments. With only one positive-mass contribution, both the standard error and door ESS are unavailable. Identical estimates can give an empirical standard error of zero, in which case the door ESS reads **N/A**. The evidence variance estimate includes runs with zero evidence. If every run has zero posterior mass, the display shows **N/A** and sampling can continue. In repeated modes, ancestor count, door ESS, and evidence ESS never suppress a valid estimate.
