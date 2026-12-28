# Python API

Use `eye_inside` to generate strongholds, explore them one room at a time and test navigation strategies against hidden layouts. You can also inspect individual sampled layouts to compute your own statistics.

[First example](#explore-a-stronghold) · [Interactive script](examples/toy_env_bootstrap.py) · [Custom statistics](#custom-statistics) · [Branch estimates](#estimate-branch-sizes) · [Sampling options](#sampling-options-and-results)

## Install

Use **64-bit CPython 3.11**. Download the `.whl` for your platform from the [latest release](https://github.com/ClearColdWater/Eye-Inside-Next/releases/latest) and replace the path below with the downloaded filename.

```sh
python -m pip install path/to/file.whl
```

The wheel includes the environment and both particle filters. It runs without Minecraft, Java or a compiler.

## Explore a stronghold

Which exit is most likely to lead to the portal room? Save this as `explore.py` and run `python explore.py`. Keep the entry-point guard because `Sampler` starts a worker process.

```python
from eye_inside import Sampler, ShortSightedEnvironment, generate_stronghold

if __name__ == "__main__":
    world = generate_stronghold(12345, 0, 0)  # World seed, chunk X, chunk Z
    env = ShortSightedEnvironment(world)
    env.step_index(1)  # Enter the first crossing.

    with Sampler() as sampler:
        run = sampler.sample(env.get_observation(), seed=42, include_particles=True)

    posterior = run["posterior"]
    if posterior:
        for i, cost in zip(env.get_actions(), env.get_action_costs()):
            print(f"Exit {i}: cost {cost:.2f}, portal probability {run['probabilities'][i]:.2%}")
        print("Mean portal depth", posterior.mean(lambda p: p.portal.depth))
    else:
        print("No particles survived this run.")
```

At this crossing, the table lists exits 2 through 6. Each row gives the estimated cost of visiting an exit and the probability that its subtree contains the portal room. The mean depth estimate uses all surviving layouts, weighted by their posterior probabilities.

The world seed determines the actual layout. The sampler sees only the public observation. Change the sampling seed to repeat the inference on the same layout.

**To explore interactively**, download [`toy_env_bootstrap.py`](examples/toy_env_bootstrap.py) and run `python toy_env_bootstrap.py`. Choose a node from the table at each step. The script updates the observation and reruns inference until you find the portal room or enter `q`.

### Choose an action

| What you want to explore | Available actions | Take a step |
| --- | --- | --- |
| All benchmark actions, including checks for rooms that may be absent | `env.get_actions()` returns observation indices. `env.get_action_costs()` uses the same order. | `env.step_index(i)` |
| Physical rooms only | `env.get_action_frontiers_ancestry_hash()` maps room hashes to observation indices. | `env.step(ancestry_hash)` |

Both step methods return the actual traversal cost. Use `env.get_elapsed_time()` for the total and `env.done()` to check whether you have reached the portal room. Call `env.get_observation()` again after each step. Each observation is a serializable snapshot with a `starter_direction` and a list of `nodes`. Each node records its child indices, outcome likelihoods and optional branch-attempt likelihoods. Later steps leave earlier snapshots unchanged.

**Keep observation indices and generation indices separate.** Use an observation index to look up `run["probabilities"][i]` or `particle.observed(i)`. For ground-truth checks, `world.get_piece(j)` takes a generation index from `0` to `len(world) - 1`.

## Custom statistics

With `include_particles=True`, `run["posterior"]` holds the final weighted layouts. Use `posterior.mean(fn)` for one run. A Boolean function gives an event probability, as in `posterior.mean(lambda p: p.portal.depth <= 8)`. Return `None` to exclude a layout from the denominator. The mean is `None` when no weight remains.

How often does the path to the portal room pass through a prison cell? The following script walks the parent links in each layout and combines four independent runs. Use `posterior.moment(fn)` with `PosteriorStatistics` to account for each run's posterior mass and estimate the standard error. **Only combine runs for the same observation.**

```python
from eye_inside import (
    PieceType, PosteriorStatistics, Sampler, ShortSightedEnvironment, generate_stronghold,
)


def via_prison(particle):
    room = particle.portal
    while room.parent != -1:
        room = particle.pieces[room.parent]
        if room.piece_type == PieceType.PRISON_CELL:
            return True
    return False


if __name__ == "__main__":
    env = ShortSightedEnvironment(generate_stronghold(12345, 0, 0))
    env.step_index(1)
    obs = env.get_observation()
    stats = PosteriorStatistics()
    with Sampler("baseline") as sampler:
        for seed in range(42, 46):
            run = sampler.sample(obs, seed=seed, include_particles=True)
            stats.add(run, {"via_prison": run["posterior"].moment(via_prison)})
    estimate = stats.estimate("via_prison")
    print(estimate.mean, estimate.standard_error)
```

### Inspect a particle

| Field or method | Meaning |
| --- | --- |
| `p.weight` | Normalized weight within the run. After final resampling, each offspring has weight `1 / run["population"]`. Both `mean()` and `moment()` apply the weights for you. |
| `p.index`, `p.ancestor_id` | Original final slot and its initial ancestor in the final round. |
| `p.portal`, `p.portal_index` | Portal room and its generation index in this layout. |
| `p.pieces[j]` | Room in generation order. Inspect `id`, `piece_type`, `depth`, `expand_order`, `parent`, `which_child`, `children` and `ancestry_hash`. Missing tree links are `-1`. |
| `p.observed(i)`, `p.observation_map[i]` | Room and generation index for observation node `i`. Both return `None` if the room is absent in this layout. |

Each piece also exposes `direction`, `door`, `custom_data`, four `attempted_sides` flags and a bounding `box` in the sampler's local coordinates. Snapshots remain readable after the worker closes. Each room uses 48 bytes of packed storage, plus metadata and the observation mapping for each particle. Leave particle export off when the built-in statistics suffice.

## Estimate branch sizes

How many rooms and libraries might lie beyond each unexplored exit? Set `include_moments=True` to estimate the built-in features without keeping entire layouts. This example uses physical room hashes to identify the exits and observation indices to look up the estimates.

```python
from eye_inside import (
    generate_stronghold, ShortSightedEnvironment, Sampler, PosteriorStatistics,
)

if __name__ == "__main__":
    world = generate_stronghold(-1, -23, 15)
    env = ShortSightedEnvironment(world)
    first_room = next(iter(env.get_action_frontiers_ancestry_hash()))
    env.step(first_room)
    observation = env.get_observation()
    exits = env.get_action_frontiers_ancestry_hash()
    stats = PosteriorStatistics()
    options = dict(seconds=0.12, threads=2, overrides={"pilot_rounds": 0})
    with Sampler("baseline") as sampler:
        print(sampler.preview(len(observation["nodes"]), **options))
        for seed in range(42, 46):
            run = sampler.sample(observation, seed=seed, include_moments=True, **options)
            stats.add(run)
    for exit_hash, index in exits.items():
        print("Exit", exit_hash)
        for feature in ("subtree_rooms", "subtree_libraries", "subtree_portals"):
            estimate = stats.estimate((feature, index))
            print(feature, estimate.mean, "standard error", estimate.standard_error)
    print("Evidence ESS", stats.evidence_ess)
```

Each subtree includes its first room. If three equally likely layouts have no library in a branch and a fourth has two, the expected count is 0.5. A branch contains at most one portal room, so the expected portal count is also the probability of finding it there.

## Sampling options and results

`Sampler()` selects Baseline. Use `Sampler("astra-persistent-v58")` for Astra Persistent v58. Reuse the same sampler for successive observations. Each call to `sample()` runs a complete, independent bootstrap. Leaving the `with` block releases the worker.

- `seconds` sets a mean time budget for the filter's particle allocation. It defaults to `0.5` and does not impose a hard timeout. `threads=0` uses `hardware_threads()`. Use distinct sampling seeds for independent repetitions.
- `sampler.preview(len(obs["nodes"]), seconds=0.5)` shows the effective settings for that observation size. Pass a dictionary of supported settings as `overrides` to `preview()` or `sample()`.
- `eye_inside.discover_cores()` returns the available filters keyed by ID. To inspect a trusted, extracted core separately, pass its parent directory and a diagnostics dictionary. For example, import `Path` from `pathlib`, set `errors = {}` and call `cores = eye_inside.discover_cores(Path("unpacked"), errors=errors)`. This scans only `unpacked/<id>/manifest.json`. Pass an entry such as `cores["candidate"]` to `Sampler`. Older third-party cores need a rebuild to export particles.

| Result key | Contents |
| --- | --- |
| `probabilities` | Portal probability for each observation subtree. Check that the run has posterior mass before interpreting zeros. |
| `rounds`, `round_seeds` | Target particle count and seed for each round, with the final round last. |
| `particles`, `population` | Final target count and actual final slot count. |
| `final_resampled`, `unique_ancestors` | Whether the final round ended with resampling and how many distinct ancestors survived. |
| `log_evidence`, `log_mass` | Log evidence and log posterior mass. A run with no usable posterior has `log_mass == -math.inf`, even if its evidence is finite. |
| `posterior` | With `include_particles=True`, one snapshot per positive-weight slot in order, including repeated offspring. Zero-weight slots may contain incomplete layouts. An extinct population yields an empty posterior. |
| `moments` | With `include_moments=True`, the denominator and first- and second-moment numerators per observation node for `log1p_id`, `log1p_expand_order`, `subtree_rooms`, `subtree_portals` and `subtree_libraries`. |
