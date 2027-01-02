"""Public environment schemas and replay of validated game events."""
import math

from ._environment import FarSightedEnvironment, ShortSightedEnvironment

NAMES = {"short_sighted": "Short Sighted", "far_sighted": "Far Sighted"}
LABELS = dict(EXIT="Exit", COR_SIDE="Corridor side exit", DOOR="Door state",
              PENALTY="Closed door multiplier", WIDTH="Min. angle (1/n rad, 0 off)",
              COR="Branchable corridor", SQU="Room crossing", FIV="Five-way crossing",
              PRI="Prison", STA="Straight stairs", CHE="Chest corridor", SMA="Short corridor",
              LEF="Left turn", RIG="Right turn", SPI="Spiral stairs", LIB="Library",
              POR="Portal room", NONE="Solid wall", DEAD_END="Dead end")
DEFAULTS = FarSightedEnvironment.defaults()


def schema(key):
    sections = [dict(id="explore", title="Exploration", fields=[
        dict(id="stop_at_portal", type="boolean", label="Stop at portal room", default=True,
             tooltip="Disable to continue exploring after entering the portal room.")])]
    if key == "far_sighted":
        for group, keys in (("Visibility", list(LABELS)[:5]), ("Room types", list(LABELS)[5:])):
            fields = []
            for k in keys:
                tip = ("Minimum horizontal and vertical angle in 1/n radians. Zero disables the check."
                       if k == "WIDTH" else "Divide solid angle by this factor for each closed door."
                       if k == "PENALTY" else "Threshold in 1/n sr. Larger n makes recognition easier.")
                if k == "DEAD_END":
                    tip = ("Distinguish a wall or short corridor from other rooms. "
                           "Separate thresholds identify which of the two it is. Larger n makes recognition easier.")
                if k == "FIV":
                    tip += " The denominator is at least the exit denominator."
                fields.append(dict(id=k, label=LABELS[k] + ("" if k in ("WIDTH", "PENALTY") else " (1/n sr)"),
                                   type="float", advanced=True, default=DEFAULTS[k], min=0 if k == "WIDTH" else 1,
                                   max=1000 if k == "PENALTY" else 100000000, tooltip=tip))
            sections.append(dict(id=keys[0], title=group, fields=fields))
    return dict(schemaVersion=1, title=NAMES[key], sections=sections)


def validate(key, options):
    if not isinstance(options, dict) or type(options.get("stop_at_portal", True)) is not bool:
        raise ValueError("Invalid environment settings")
    for k, value in options.items():
        if k == "stop_at_portal":
            continue
        if (key != "far_sighted" or k not in DEFAULTS or type(value) not in (int, float)
                or not math.isfinite(value) or value > (1000 if k == "PENALTY" else 100000000)
                or value < 1 and not (k == "WIDTH" and value == 0)):
            raise ValueError(f"Invalid environment setting {k}")
    return dict(options)


def create(world, key, options):
    options = options.copy()
    stop = options.pop("stop_at_portal", True)
    if key == "far_sighted":
        return FarSightedEnvironment(world, options, stop)
    return ShortSightedEnvironment(world, stop)


def apply_event(env, world, kind, key):
    if env.done():
        raise ValueError("Run already finished")
    if kind == "ENTER" and not world._has_room(key):
        raise ValueError("Room not generated")
    if isinstance(env, ShortSightedEnvironment):
        if kind == "ENTER":
            env.step(key)
        return
    index = env.get_observed_ancestry_hash().get(key)
    if index is None:
        raise ValueError("Unobserved room")
    if kind == "ENTER":
        env._enter(index)
    elif kind == "BREAK_HIDDEN_WALL":
        env.step_index(index, kind)
    elif kind in ("OPEN", "CLOSE", "REMOVE"):
        env._door(index, kind != "CLOSE")
    else:
        raise ValueError("Unknown game event")
