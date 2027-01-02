"""Run inside the isolated wheel installation with no source checkout on sys.path."""
from importlib.metadata import distribution
import json
import math
from pathlib import Path
import sys

import eye_inside as api


def check(name, version, selection):
    dist = distribution(name)
    assert dist.version == version
    assert dist.metadata["Requires-Python"] == "==3.11.*"
    assert not dist.requires
    package = Path(api.__file__).resolve().parent
    assert package.is_relative_to(Path(sys.prefix).resolve())
    # An adjacent distribution must not interfere with the installed core catalog.
    (package.parent / "cores/foreign").mkdir(parents=True)
    errors = {}
    cores = api.discover_cores(errors=errors)
    assert not errors and list(cores) == selection["bundled"], (errors, cores)
    assert api.discover_cores(package.parent / "empty") == {}
    nested = api.FarSightedEnvironment(api.generate_stronghold(0, -23, 15))
    assert nested.get_actions() == [1] and nested.get_observed_frontiers() == [3, 4]
    far = api.FarSightedEnvironment(api.generate_stronghold(1444, -23, 15))
    far.step(42000000294)
    assert "BREAK_HIDDEN_WALL" in far.get_action_types()
    assert math.isclose(far.step(494826422153510926), 4.2)
    env = api.ShortSightedEnvironment(api.generate_stronghold(42, -7, 9))
    env.step(42000000294)
    obs = env.get_observation()
    for key, core in cores.items():
        assert core.binary.is_relative_to(package / "_bundled" / key)
        with api.Sampler(None if key == selection["default"] else key) as sampler:
            assert sampler.core.id == key
            sampler.preview(len(obs["nodes"]), threads=2)
            result = sampler.sample(obs, threads=2, seed=42, include_moments=True,
                                    include_particles=True)
        posterior = result["posterior"]
        assert math.isclose(math.fsum(p.weight for p in posterior), 1.0)
        assert posterior.mean(lambda p: p.portal.depth) > 0
        assert posterior[0].portal.piece_type == api.PieceType.PORTAL_ROOM
        assert posterior[0].observed(1).ancestry_hash == 42000000294
        assert math.isfinite(result["log_evidence"]) and result["population"] > 0
        stats = api.PosteriorStatistics()
        stats.add(result)
        assert math.isclose(stats.estimate(("subtree_portals", 0)).mean, 1)
        assert math.isclose(posterior.mean(lambda p: len(p.pieces)),
                            stats.estimate(("subtree_rooms", 0)).mean)
        print(f"{key}: {len(posterior)} weighted layouts, log evidence {result['log_evidence']:.6g}")


if __name__ == "__main__":
    check(sys.argv[1], sys.argv[2], json.loads(sys.argv[3]))
