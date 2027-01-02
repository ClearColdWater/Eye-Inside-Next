"""Door hints and map visibility share the same public observation."""

# PieceTypeOutcome.NONE follows all physical room outcomes.
NONE = 15


def door_indices(env, nodes):
    """Keep hidden attempts until the public evidence rules out every room type."""
    rooms = {h: i for h, i in env.get_observed_ancestry_hash().items()
             if any(nodes[i]["outcome_likelihood"][:NONE])}
    return rooms, set(rooms.values()).difference(env.get_visited())
