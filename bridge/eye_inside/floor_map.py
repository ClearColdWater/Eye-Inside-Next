"""Map disclosure is derived from the environment, separately from sampler output."""

# PieceTypeOutcome in the public observation. Hidden attempts can still be NONE.
_SMALL_LIBRARY, _TALL_LIBRARY, _NONE = 12, 13, 15


def short_sighted_map(env):
    """Return only display permissions, never ground-truth geometry or child existence."""
    nodes = env.get_observation()["nodes"]
    by_hash = env.get_observed_ancestry_hash()
    doors = env._door_frontiers()  # includes failed hidden attempts
    by_hash.update(doors)
    rooms = {}
    for key, index in by_hash.items():
        if key not in doors:
            state = "visited"
        else:
            possible = {i for i, p in enumerate(nodes[index]["outcome_likelihood"]) if p > 0}
            if _NONE in possible:
                state = "hidden"
            elif len(possible) == 1:
                state = "known"
            elif possible == {_SMALL_LIBRARY, _TALL_LIBRARY}:
                state = "library"
            else:
                state = "obscured"
        rooms[str(key)] = state
    return rooms


# An environment may disclose different rooms without changing the wire format.
MAP_VIEWS = {"short_sighted": short_sighted_map}
