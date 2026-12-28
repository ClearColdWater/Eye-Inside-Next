"""Optional packaging test. Run with python tests/integration_cores.py.

Build a submission twice while its first DLL is loaded. Each revision must have
its own working directory. The caller's game and benchmark are never edited.
"""

import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"

# No Parameters type and no settings.hpp. The resampler chooses either zero
# or twice the target population with equal probability, preserving E[K] = N.
SUBMISSION = r"""
#pragma once
#include "../benchmark/contract.hpp"
#include "../sampler/SMC/SystematicResampler.hpp"
#include "../sampler/proposal/ConstantMultiStep.hpp"
#include <fstream>

namespace EyeBelief::submission {
struct Submission {
    using MixinBundles = IS::stronghold::mixinAssembly::TypeList<
        IS::stronghold::mixinBundles::ConstantMultiStepMixins>;
    struct Resampler {
        uint32_t computeOffspringCounts(std::span<const double> weights, uint32_t n,
                                       utils::RNG& rng, std::span<uint32_t> out) {
            if (rng.nextDouble() < 0.5) {
                std::fill(out.begin(), out.end(), 0);
                return 0;
            }
            return SMC::SystematicResampler<double>{}.computeOffspringCounts(weights, 2*n, rng, out);
        }
    };
    const observation::Observation<double>& obs;
    uint32_t count;

    Submission(const benchmark::SubmissionEnvironment& env,
               const observation::Observation<double>& input) : obs(input) {
        std::ifstream data("submission/count.txt");
        if (!(data >> count)) throw std::runtime_error("Missing count.txt");
        count += static_cast<uint32_t>(env.maxMeanSeconds * 1000);
    }

    template<typename Context>
    std::optional<benchmark::BootstrapRound<SMC::ParticleFilterConfig<double>>>
    getRoundCfg(const Context*, uint32_t) {
        return benchmark::BootstrapRound<SMC::ParticleFilterConfig<double>>{
            {.resampleThreshold = 0., .targetParticleCount = count, .finalResample = true}, true};
    }

    template<typename Context>
    Context getNextProposalContext(const Context*, uint32_t) {
        Context context;
        context.setConstantMultiStepConfig({3u});
        context.setObservation(observation::Observation<double>{obs});
        return context;
    }
};
}
"""


ADAPTER = r"""
#pragma once
#include "config/settings.hpp"
#include "submission/submission.hpp"
namespace eye_inside {
inline void register_settings(Settings& settings, const EyeBelief::benchmark::SubmissionEnvironment&,
                              EyeBelief::submission::Submission* submission) {
    enum class Scale { One, Two };
    struct Options { Scale scale = Scale::One; } options;
    settings.group("Allocation");
    settings.add(options, &Options::scale, {"scale", "Scale", "Multiply the particle count."},
                 {{"one", "Normal", Scale::One}, {"two", "Double", Scale::Two}});
    if (submission && options.scale == Scale::Two) submission->count *= 2;
}
}
"""


def build(game, *args):
    subprocess.run([sys.executable, ROOT / "tools/build.py", "--minecraft-dir", game, *args],
                   check=True, cwd=ROOT)


def install_variant(game, count, adapter=False):
    source = game / "test sources/submission"
    source.mkdir(parents=True, exist_ok=True)
    (source / "submission.hpp").write_text(SUBMISSION, encoding="utf-8")
    (source / "count.txt").write_text(str(count), encoding="ascii")
    args = []
    if adapter:
        path = source.parent / "settings.hpp"
        path.write_text(ADAPTER, encoding="utf-8")
        args = ["--settings", path]
    build(game, "--submission", source, "--id", "variant", "--name", "Resource test",
          "--version", "2.0" if adapter else "1.0", *args)


def check_reload(game):
    from eye_inside import Sampler
    from eye_inside.session import Session
    session = Session()

    def completed():
        until = time.monotonic() + 10
        while time.monotonic() < until:
            result = session.command("poll", {})
            if not result["running"]:
                return result["belief_digest"]
            time.sleep(.01)
        raise TimeoutError("Filter did not finish")

    try:
        config = {"model": dict(core="variant", thread_count=2, max_mean_seconds=.051,
                                repetition_mode="fixed", runs_per_observation=3,
                                min_unique_ancestors=99999)}
        session.begin(dict(worldSeed=42, chunkX=-7, chunkZ=9, config=config))
        session.step({"action_frontiers": ["42000000294"]})
        assert completed()["rounds"] == [563]
        install_variant(game, 512, adapter=True)
        session.command("reload_cores", {})
        variant = session.cores["variant"]
        assert variant.version == "2.0" and session.history == [42000000294]
        spec, = variant.fields
        assert spec["type"] == "enum" and not spec["auto"] and spec["default"] == "one"
        assert [item["id"] for item in spec["options"]] == ["one", "two"]
        with Sampler(variant) as worker:
            assert worker.preview(32) == {"scale": "one"}
            try:
                worker.preview(32, overrides={"scale": "bogus"})
            except ValueError as exc:
                assert "scale" in str(exc)
            else:
                raise AssertionError("Invalid enumeration accepted")
        session.command("configure", {"config": {"model": {
            "cores": {"variant": {"scale": "two"}, "baseline": {"pilot_rounds": 0}}
        }}})
        assert completed()["rounds"] == [1126]
        for core in ["baseline", "variant"]:
            session.command("configure", {"config": {"model": {"core": core}}})
            digest = completed()
            assert session.settings.min_unique_ancestors == 99999
            assert digest["repetition_mode"] == "fixed" and digest["runs"] == 3
            assert digest["rounds"] == ([256] if core == "baseline" else [1126])
    finally:
        session.close()


def exercise(game):
    home = game / ".eye_inside_next"
    sys.path.insert(0, str(home / "runtime/backend"))
    from eye_inside import Sampler, ShortSightedEnvironment, discover_cores, generate_stronghold

    config = json.loads((home / "config.json").read_bytes())
    assert Path(config["pythonExecutable"]).samefile(sys.executable)
    cores = discover_cores()
    first = cores["variant"]
    assert set(cores) == {"baseline", "variant"}
    assert first.fields == [] and cores["baseline"].fields
    env = ShortSightedEnvironment(generate_stronghold(42, -7, 9))
    env.step(42000000294)
    observation = env.get_observation()

    with Sampler("baseline") as baseline, Sampler(first) as old:
        assert baseline.preview(32, seconds=0.51)["final_particles"] == 1275
        assert old.preview(32) == {}
        try:
            old.preview(32, overrides={"pilot_rounds": 0})
        except ValueError as exc:
            assert "pilot_rounds" in str(exc)
        else:
            raise AssertionError("A submission without settings accepted a Baseline override")

        populations = set()
        for seed in range(20):
            run = old.sample(observation, threads=2, seconds=0.051, seed=seed,
                             include_particles=True)
            assert len(run["posterior"]) == run["population"]
            assert all(p.weight == 1 / run["population"] for p in run["posterior"])
            assert run["rounds"] == [307] and math.isfinite(run["log_evidence"])
            populations.add(run["population"])
            if run["population"] == 0:
                assert run["log_mass"] == -math.inf and not any(run["probabilities"])
            else:
                assert math.isclose(run["log_mass"], run["log_evidence"] + math.log(2), abs_tol=1e-14)
            if len(populations) == 2:
                break
        assert populations == {0, 614}

        # Only the resource changes. Keeping the declared version the same
        # catches build caches that track the headers or version alone.
        install_variant(game, 512)
        updated = discover_cores()
        assert updated["baseline"] == cores["baseline"]
        assert updated["variant"].version == first.version
        assert updated["variant"].binary != first.binary
        with Sampler("variant") as new:
            assert new.sample(observation, threads=2, seconds=0.051)["particles"] == 563
            assert old.sample(observation, threads=2, seconds=0.051)["particles"] == 307
        assert baseline.sample(observation, threads=2, overrides={
            "pilot_rounds": 0, "final_particles": 256})["rounds"] == [256]
    check_reload(game)


def main():
    # Run the exercise in a child so Windows releases _environment.pyd before
    # the temporary directory is cleaned up.
    integration = BUILD / "integration"
    integration.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=integration) as tmp:
        game = Path(tmp)
        cached = BUILD / ".eye_inside_next/bundled-cores/baseline"
        if (cached / "manifest.json").is_file():
            shutil.copytree(cached, game / ".eye_inside_next/bundled-cores/baseline")
        else:
            build(game, "--core", "baseline")
        install_variant(game, 256)
        subprocess.run([sys.executable, Path(__file__).resolve(), "--exercise", game],
                       check=True, cwd=game)
    print("Multiple cores, runtime resources, enum adapter and live replacement passed.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--exercise"]:
        exercise(Path(sys.argv[2]))
    else:
        main()
