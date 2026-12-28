"""Explore a stronghold interactively with one Baseline bootstrap per observation.

Install the matching eye-inside-next wheel, then run this file as a script.
Enter an observation index from the table, or q to quit.
"""
from math import isfinite

from eye_inside import (
    PosteriorStatistics, Sampler, ShortSightedEnvironment, generate_stronghold,
)

# Reforged's toy_env_bootstrap uses a fixed schedule, even for large observations.
SETTINGS = dict(
    multi_steps=1, pilot_rounds=6, pilot_particles=1_250, final_particles=10_000,
    resample_threshold=0.5, final_resample=True,
    min_gamma=0.1, max_gamma=10.0, gamma_exponent=0.5,
)

# Order from bench/sampler/observation/PieceTypeOutcome.hpp.
OUTCOMES = (
    "short corridor 1", "short corridor 2", "short corridor 3", "left turn",
    "right turn", "branchable corridor", "chest corridor", "spiral stairs",
    "straight stairs", "room crossing", "prison cell", "five-way crossing",
    "small library", "large library", "portal room", "absent",
)


def show_observation(obs):
    def visit(index, indent=""):
        node = obs["nodes"][index]
        weights = node["outcome_likelihood"]
        label = "?" if len(set(weights)) == 1 else ", ".join(
            f"{name} ({w:g})" for name, w in zip(OUTCOMES, weights, strict=True) if w
        )
        print(f"{indent}[{index}] {label if index else 'start'}")
        for child in node["children"]:
            if child >= 0:
                visit(child, indent + "  ")

    direction = ("north", "east", "south", "west")[obs["starter_direction"]]
    print(f"\nFacing {direction} at start. Parentheses show likelihoods.")
    visit(0)


def choose(actions):
    while True:
        try:
            text = input(f"Visit {actions} or q to quit: ").strip()
        except EOFError:
            return None
        if text.lower() == "q":
            return None
        try:
            index = int(text)
            if index in actions:
                return index
        except ValueError:
            pass
        print("Enter one of the listed observation indices.")


def main():
    env = ShortSightedEnvironment(generate_stronghold(12345, 0, 0))
    with Sampler("baseline") as sampler:
        while not env.done():
            obs = env.get_observation()
            show_observation(obs)
            run = sampler.sample(obs, seed=42, overrides=SETTINGS,
                                 include_moments=True, include_particles=True)
            print(f"Round targets {run['rounds']}   log evidence {run['log_evidence']:.5f}")

            actions = env.get_actions()
            if isfinite(run["log_mass"]):
                # Only combine runs from the same observation.
                stats = PosteriorStatistics()
                stats.add(run)
                # Custom statistics use the full weighted layouts from this observation.
                posterior = run["posterior"]
                depth = posterior.mean(lambda p: p.portal.depth)
                near = posterior.mean(lambda p: p.portal.depth <= 8)
                print(f"Mean portal depth {depth:.2f}   P(depth <= 8) {near:.2%}")
                print("  index   est. cost   P(portal in subtree)   mean rooms in subtree")
                for i, cost in zip(actions, env.get_action_costs(), strict=True):
                    rooms = stats.estimate(("subtree_rooms", i)).mean
                    print(f"{i:7} {cost:11.2f} {run['probabilities'][i]:22.2%} {rooms:23.2f}")
            else:
                print("No posterior mass for this run. Estimates unavailable.")

            index = choose(actions)
            if index is None:
                return
            cost = env.step_index(index)
            print(f"Visited {index}. Actual cost {cost:g}, total {env.get_elapsed_time():g}.")

    print("Portal room reached.")


if __name__ == "__main__":
    main()
