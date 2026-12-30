# Practicing stronghold navigation

Open **Options → Eye Inside Next...**. The defaults are **Eye Inside** and **Baseline**. You can start playing while setup finishes. When the backend is ready, it catches up with the rooms you have already visited.

## Choose a stronghold

Use a separate single-player world for practice. StrongholdTrainer changes where strongholds generate so you can move quickly between runs.

- Type `/newStronghold` to start at another stronghold's entrance.
- To study a specific layout, choose **Review** on the world creation screen. Enter a seed, click **Load Seed**, pick a stronghold on the map, and click **Create World** to explore it in Spectator mode.
- While inside a stronghold, choose **Reset Run to Stronghold Entrance** to restart from its first staircase. Try a different turn and compare your time.
- Type `/stinfo help` for more in-game commands.

## Read the hints

With **Hints** on, the percentages at each exit show where Eye Belief thinks the portal room lies given what you have explored. The entrance can be the best choice if the portal is likely to be elsewhere in the stronghold. Estimates change as you visit more rooms.

Open **Hints Settings...** to choose what you see.

| Option | What it shows |
| --- | --- |
| **Player Trace** | The path you took through the stronghold. |
| **Door Labels** | Text identifying the prediction, the correct route and the way back. |
| **Predicted** | A green outline around the model's first choice. |
| **Ground Truth** | A blue outline around the exit on the actual route to the portal. When the model agrees, the same exit has both outlines. |

For a blind attempt, turn **Hints** off. To practice reading the estimates without seeing the answer, leave hints on and turn **Ground Truth** off.

## Read the floor map

Enable **Hints** and enter a stronghold. Change the keys under **Controls → Stronghold Map**.

| Control | Action |
| --- | --- |
| N | Toggle the minimap. By default, the minimap rotates with you, covers 48 × 48 blocks and takes up 35% of the screen height. |
| Hold K | Expand to 70% of screen height and 96 × 96 blocks at the same scale with the default layout. Release to restore the previous HUD. |
| M | Open or close the full-screen map, even if the minimap is hidden. The game and both timers keep running during a run. Esc also closes the map. |
| Drag / scroll | Pan / zoom around the pointer. Double-click empty space to center on the player. **Fit** frames the visible layout. |
| Shift + scroll or − / + | Change height. **Follow Y** tracks the current room's floor. **Slice** hides rooms outside the selected height. |
| Hover | Point at a control, arrow, number or room for details. Exit estimates include standard error and ESS when available. |

The top-left button cycles through **Exploration**, **Fog** and **Full** on both maps. Exploration remembers rooms and neighbors disclosed by the environment. Fog keeps only the current room and its immediate neighbors. **Full reveals the whole stronghold and portal even when Ground Truth is off.** Resetting or entering another stronghold clears the trail and returns to Exploration.

Open **Legend** on the large map to see examples of the symbols on both maps.

- The yellow arrow points where you face. The red arrow on the rotating minimap points north. The thin pink line traces your path.
- Stair marks widen uphill. Straight and spiral stairs both use straight bars, orange at the wide high end and cyan at the narrow low end. In a Five Way, the orange flight climbs from the entrance to the bridge. The cyan flight descends in front of the bridge, then dashed edges show the passage underneath. The markings follow the room when the map rotates.
- White numbers show values for exits here, including the way back. Cyan numbers show unexplored branches. In Eye Inside, 0.30 means 30%. Native shows local model weights. Numbers shrink or shift to fit, regardless of their value.
- A green underline marks the predicted exit. A blue line above the number marks the correct exit. Each also has a matching bar at the door.

Orange marks the start and purple marks the portal room. A white patch marks a possible hidden passage. Short Sighted learns from room entries, so opening a door or mining a wall alone leaves the map unchanged. A failed hidden exit can keep its probability for the entire run. Rooms inferred through **Allow Wormholes** have a lavender outline. Native uses your visit history and local model choices.

Use **Map Settings → Map Layers → Stair Markings** to show or hide the markings on both maps. Exploration and Fog mark confirmed rooms only. Door colors and probabilities are independent of elevation.

**Layers** controls both maps independently of the 3D hints. With only Frontier Probability enabled, all frontier numbers are cyan, including exits in the current room. When both probability layers are enabled, a shared exit appears once in white. Type and depth labels yield space to probabilities.

Open **Hints Settings → Map Settings → Edit Position & Size** to drag the map or resize it from the bottom-right corner. Esc saves the placement. **Reset Layout** restores the upper-right position, 15% down the screen, a side length of 35% of screen height and a 48-block span. You can also change rotation, opacity, text scale and visibility with F3.

## Compare predictions

With **ML Pipeline** set to **Eye Inside**, wait for setup to finish and open **Model Settings...**. Try **Baseline** and **Astra Persistent v58** at the same junction. Switching cores keeps the exploration path and starts a new estimate. The two cores have independent settings.

On supported x64 systems you can also switch to **StrongholdTrainer Native**. Apple Silicon runs Eye Inside with timing and route statistics. The Native models and their scoring and review features are unavailable there.

## Sampling settings

| Control | What it does |
| --- | --- |
| **Particle Filter Core** | Switches between installed cores. After installing or upgrading a core, click **Reload** to refresh the list and keep your exploration history. |
| **Baseline Settings...** | Opens settings for the selected core. The label changes with the core. A core can sample even if it registers no settings. |
| **Mean Time Budget (s)** | Sets the target mean duration of a complete run, including all pilot rounds. Positive fractions are allowed. Actual time depends on the observation, threads, and core. |
| **Repetition Mode** | **Single** runs once and exposes **Min. Unique Ancestors**. Set the threshold to zero to disable it. **Fixed** counts the first run toward the requested total. **Continuous** keeps sampling. All cores share the budget, mode, repeat count, and threshold. |
| **Sampling** | In **Fixed** and **Continuous** modes, switch between **Active** and **Paused**. Pausing lets the current run finish. Each new observation still gets one run. Resume to keep accumulating results. |
| **Threads** | **Auto** uses the runtime's hardware thread count. Choose **Manual** to set your own limit. |
| **Sampler Seed** | Sets the seed for the first run, independently of the Minecraft world seed. |

A gold `*` marks an advanced setting. Hover over it for details. **Do not change unless you know what you are doing.**

**Done** on the core page updates the draft. **Done** on the model page applies it. **Cancel** or **Esc** discards edits on the current page. **Reset to Defaults** on the model page resets all sampling controls, including Threads and Sampler Seed, and keeps the selected core and its settings. On the core page it resets only that core. Scroll with the mouse wheel or Page Up and Page Down.

Pausing carries over when you switch cores or worlds. Switching to **Single**, resetting the model settings, or restarting the game clears the pause.

Changing the core, its active parameters, the budget, the thread count, or the seed resets statistics for the current observation. Switching from Single to repeated sampling can reuse the first run. Switching back to Single starts a fresh independent run.

Under **Hints Settings... → Eye Belief Details...**, you can independently toggle standard errors, effective sample size (ESS) for each door, evidence-equivalent ESS, and **Sampling Details**. Repeated modes display the pooled estimate and uncertainty. Both ESS measures are informational. See [Runtime statistics](runtime.md#estimators) for the formulas. **Sampling Details** shows the particle target for each round of the last completed run, the final surviving population, the seeds used, and the thread count. Only Single displays ancestor counts.

## Install another core

Only install cores you trust. They run native code. Unpack a ZIP for your platform into `.eye_inside_next/cores/` in the game instance. The result should contain `cores/<id>/manifest.json`. Open **Model Settings...**, click **Reload**, and select the new core.

[Bundled IDs](../release.toml) are reserved. If a package is broken or conflicts with a bundled ID, other cores remain available. If your selected core is missing, restore it and reload or choose another one. The mod keeps your selection and settings until you change them.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| **Eye Inside Next...** is missing from Options | Verify that the instance you launched has Fabric Loader installed. In MultiMC, open **Edit Instance → Version** and look for **Fabric Loader**. Check that you put the JAR in that instance's `mods/` directory, then restart Minecraft. |
| The menu appears but there are no predictions | Check installation status, make sure **Hints** is on, and check the selected core. Use **Retry** after a temporary failure. |
| Installation failed or bundled files are missing | Click **Repair Installation** to restore the runtime and all bundled cores from your JAR. Use **Open Logs** for details. |

To update or return to an older release, close Minecraft and replace the JAR. Updates and repairs preserve your custom cores, game settings, logs, and any legacy `.eye_inside/` directory.

[Back to the README](../README.md)
