"""Map disclosure is derived from the environment, separately from sampler output."""

from .doors import NONE, door_indices

_SMALL_LIBRARY, _TALL_LIBRARY = 12, 13


def short_sighted_map(env):
    """Return only display permissions, never ground-truth geometry or child existence."""
    nodes = env.get_observation()["nodes"]
    by_hash, unentered = door_indices(env, nodes)
    rooms = {}
    for key, index in by_hash.items():
        if index not in unentered:
            state = "visited"
        else:
            possible = {i for i, p in enumerate(nodes[index]["outcome_likelihood"]) if p > 0}
            if NONE in possible:
                state = "hidden"
            elif len(possible) == 1:
                state = "known"
            elif possible == {_SMALL_LIBRARY, _TALL_LIBRARY}:
                state = "library"
            else:
                state = "obscured"
        rooms[str(key)] = state
    return rooms


def far_sighted_map(env):
    nodes = env.get_observation()["nodes"]
    by_hash, unentered = door_indices(env, nodes)
    rooms = {}
    for key, index in by_hash.items():
        status = env.get_state(index)
        possible = {i for i, p in enumerate(nodes[index]["outcome_likelihood"]) if p > 0}
        if index not in unentered:
            state = "visited"
        elif status["wall"] == "HIDDEN":
            state = "hidden"
        elif NONE in possible and possible <= {0, 1, 2, NONE}:
            state = "dead_end"
        elif NONE in possible:
            # Even a clear line of sight can still end at a wall.
            state = "unresolved"
        elif status["door"] is None:
            state = "unknown_door"
        elif possible == {_SMALL_LIBRARY, _TALL_LIBRARY}:
            state = "library"
        elif len(possible) == 1:
            state = "known"
        elif possible <= {0, 1, 2}:
            state = "short_corridor"
        else:
            state = "obscured"
        rooms[str(key)] = state
    return rooms


# An environment may disclose different rooms without changing the wire format.
MAP_VIEWS = {"short_sighted": short_sighted_map, "far_sighted": far_sighted_map}
