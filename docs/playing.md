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
- Both sight modes draw known footprints to scale. Where a footprint is missing, follow the links from the last known doorway. A solid circle means a room exists. A dashed circle means the passage may end at a wall. Each link represents one observed connection. Link length and direction beyond the doorway are schematic.
- Cyan numbers mark observation leaves. An amber dot with a **Side** percentage accounts for all unobserved branches of that room together. The dot gives no left or right direction. White numbers in **Local exits** include the way back.
- Eye Inside displays probabilities to 0.1 percentage point on both maps and in 3D door hints. A very small positive value appears as <0.1%. Native shows its original model weights.
- A green underline marks the predicted exit. A blue line above the number marks the correct exit. Each also has a matching bar at the door.

Orange marks the start and purple marks the portal room. A white patch marks a possible hidden passage. Short Sighted learns from room entries, so opening a door or mining a wall alone leaves the map unchanged. A failed hidden exit can keep its probability for the entire run. Rooms inferred through **Allow Wormholes** have a lavender outline. Native uses your visit history and local model choices.

Use **Map Settings → Map Layers → Stair Markings** to show or hide the markings on both maps. Exploration and Fog show stairs as soon as the room type and entry position are known. Door colors and probabilities are independent of elevation.

Use **Frontiers** and **Local exits** on the large map to switch the numbers on both maps. On narrow screens, open **Layers**. Enable **Frontiers & branches** for the observation tree. Enable **Door Probability** and turn off **Frontiers & branches** to show all current exit totals. With both layers enabled, hover over a local door for its total. Hover over a circle to inspect its subtree. Type and depth labels yield space to probabilities. The 3D hints have their own switches.

Open **Hints Settings → Map Settings → Edit Position & Size** to drag the map or resize it from the bottom-right corner. Esc saves the placement. **Reset Layout** restores the upper-right position, 15% down the screen, a side length of 35% of screen height and a 48-block span. You can also change rotation, opacity, text scale and visibility with F3.

## Use Far Sighted

In **Options → Eye Inside Next...**, select **Eye Inside**, choose **Environment → Far Sighted**, and turn on **Hints**. Short Sighted remains the default. Try **Exploration** on the floor map. Open a wood or iron door without stepping through it. The map can now show rooms beyond it, and closing it preserves what you learned. Breaking the door has the same effect as opening it.

Far Sighted combines two views when you enter these rooms. Both count as one move. Opening a door alone still gives only the view from the threshold.

| Room | Second view relative to the first |
| --- | --- |
| Left or right turn | One block toward the exit from the room center |
| Five Way | Two blocks forward and one block higher |
| Branchable corridor | One block back toward the entrance from the center, looking only through the side openings |

For a hidden Five Way exit, break a block at eye height. Mining only the bottom block leaves it untested. A solid door behind that wall needs a separate opening action. If the wall leads nowhere, its probability label disappears. **Reset Run to Stronghold Entrance** clears the run and restores the captured blocks and block entities inside the stronghold. It does not rewind mobs, dropped items or the surrounding world.

**Reading probabilities.** In a sample from seed 13 at chunk (−23, 15), the wooden door led toward the portal in 21.1% of layouts. Four circles extended from that door. The first three had unseen side branches worth 5.8%, 3.0% and 3.0%. The last circle was the only frontier on that path and covered the remaining 9.3%. Adding the door total again would count those layouts twice. The footer sums unrounded probabilities for the full observation. Individually rounded labels can differ slightly from the total.

### Visibility settings

The gold asterisk marks advanced environment settings. **Stop at portal room** is the only ordinary environment option. The map uses the same room-type tooltip for solid and dashed unknown circles. The outline distinguishes a confirmed room from a possible empty placement.

Open **Environment Settings...**, scroll with the mouse wheel or Page Up and Page Down, edit values and press **Done**. An invalid number blocks saving even when its row is off screen. The game replays the current run with the new settings. Both environments offer **Stop at portal room**. Turn it off before entering the portal room to explore further.

| Control | Meaning |
| --- | --- |
| Exit, Corridor side exit, Door state, Room types | Enter the denominator of `1/n` steradians. Larger values make recognition easier. Corridor side exits have a separate threshold. |
| Dead end | At `1/64` sr by default, distinguish a solid wall or short corridor from all other room types. Both classes use the same surface as the solid wall check, including the minimum angle and any penalty from earlier closed doors. A dashed dead-end node still admits both possibilities and has zero portal probability. |
| Solid wall, Short corridor | Each defaults to `1/25` sr. Check the wall at its surface and the corridor at the inner opening. These settings work independently of the dead-end threshold. |
| Closed door multiplier | Each closed door divides the effective solid angle by this value. |
| Min. angle | Door state and room type recognition also require both horizontal and vertical spans to reach `1/n` radians. The default is 160. Use 0 to disable this check. |

Every direct exit in an entered room is actionable regardless of the thresholds. A hidden wall conceals what is behind it. For more distant rooms, a visible door proves that the opening exists. When all remaining room types have a given branch, the environment can infer the attempt even before it sees the door. Visibility approximates room geometry and can miss obstructions such as fountains, furniture or terrain damage.

### Record a discrepancy

Bind **Save sight report** in **Controls → Stronghold Map**. Press it once when the map disagrees with what you see. The report is appended to `config/stronghold-trainer/sight-reports.jsonl` in the game instance. It contains the seed, location, view, measurements, settings, event history and map state. No manual labels are required. **J** toggles the experimental sight preview and **]** opens the tuner.

From a built Next checkout, run `python tools/replay_sight_report.py "path/to/sight-reports.jsonl"`. It defaults to the last record. Use `--line 2` for the second record or `--set WIDTH=0` to compare the same events without the angle check. An empty `differences` object means the replay produced the saved map permissions.

## Compare predictions

With **ML Pipeline** set to **Eye Inside**, wait for setup to finish and open **Model Settings...**. Try **Baseline** and **Astra Persistent v58** at the same junction. Switching cores keeps the exploration path and starts a new estimate. The two cores have independent settings.

On supported x64 systems you can also switch to **StrongholdTrainer Native**. Windows normally extracts Native DLLs into the JavaCPP cache under your user profile. If that drive has less than 160 MiB free and the game drive has enough space, this build uses `.eye_inside_next/javacpp` inside the game directory. An explicit `-Dorg.bytedeco.javacpp.cachedir` takes priority. Check the game's `logs/latest.log` for loading errors.

Apple Silicon runs Eye Inside with timing and route statistics. The Native models and their scoring and review features are unavailable there.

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
