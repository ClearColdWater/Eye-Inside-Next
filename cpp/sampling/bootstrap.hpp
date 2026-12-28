#pragma once

#include <array>
#include <cstdint>
#include <optional>
#include <stdexcept>
#include <vector>

#include "benchmark/posterior_runner.hpp"

namespace eye_inside {
namespace bench = EyeBelief::benchmark;
namespace posterior = bench::posterior;

struct Sample {
    posterior::Run run;
    uint32_t unique_ancestors = 0;
    std::vector<uint32_t> rounds;
    std::vector<uint64_t> round_seeds;
};

// Feature definitions, valid-particle checks and population weighting come
// from the same code as posterior.exe. Expose all five features for Python
// consumers, including the conditional denominator for ID and expand order.
template<class Filter, class Sink>
void extract(Sample& sample, Filter& filter, Sink* sink,
             const EyeBelief::observation::Observation<double>& observation) {
    auto& run = sample.run;
    run.logEvidence = filter.getLogMarginalLikelihood();
    bench::validateLogEvidence(run.logEvidence);
    run.succeeded = filter.succeeded;
    run.finalResampled = filter.finalResampled();
    run.population = filter.effectivePopulation();
    run.logPopulation = posterior::populationLogMass(run.logEvidence, run.succeeded,
        run.finalResampled, run.target, run.population);
    run.moments.resize(observation.nodes.size());
    // K=0 after final resampling can still carry finite evidence. The filter's
    // internal storage is stale on this path and contributes no posterior.
    if (run.population == 0) return;
    sample.unique_ancestors = filter.getUniqueAncestors();
    const auto particles = filter.getParticles();
    const auto weights = filter.finalWeights();
    const double scale = run.finalResampled ? 1.0 / run.population : 1.0;
    posterior::FeatureScratch scratch;
    std::vector<std::array<posterior::CompensatedMoment, posterior::featureCount>>
        sums(observation.nodes.size());
    for (size_t i = 0; i < particles.size(); ++i) {
        const auto& particle = particles[i];
        const double log_weight = particle.logWeight();
        bench::validateLogEvidence(log_weight);
        if (std::isfinite(log_weight) && !particle.isFinished())
            throw std::runtime_error("Live final particle has not finished generation");
        const double weight = run.finalResampled ? 1.0 : weights[i];
        posterior::addFeatures(particle, weight, observation, sums, scratch);
        // A zero-weight slot can hold an unfinished particle. addFeatures
        // skips it, leaving scratch.mapped from the previous live particle.
        if (sink && weight > 0)
            (*sink)(i, particle, weight * scale, scratch.mapped);
    }
    for (size_t i = 0; i < sums.size(); ++i)
        for (size_t f = 0; f < posterior::featureCount; ++f)
            run.moments[i][f] = sums[i][f].finish(scale);
}

// A complete independent bootstrap. Use the benchmark harness and scheduler
// with the caller's already configured Submission so a settings adapter can
// override individual fields and the UI can inspect every round's target.
template<class Submission, class Sink>
Sample bootstrap(Submission& submission,
                 const EyeBelief::observation::Observation<double>& observation,
                 uint32_t threads, uint64_t seed, Sink* sink) {
    using Harness = posterior::PosteriorHarness<Submission>;
    using Context = typename Harness::Context;
    using Config = EyeBelief::SMC::ParticleFilterConfig<double>;
    Sample sample;
    sample.run.seed = seed;
    EyeBelief::utils::Xoshiro256pp seeds(seed);
    bool final_scheduled = false;
    auto [filter, context] = EyeBelief::SMC::runBootstrap<typename Harness::Filter>(
        [&](const Context* last, uint32_t round) -> std::optional<Config> {
            if (final_scheduled) return std::nullopt;
            auto plan = submission.getRoundCfg(last, round);
            if (!plan) throw std::runtime_error("Bootstrap ended without a final round");
            auto cfg = plan->cfg;
            cfg.seed = seeds.nextu64();
            cfg.threadCount = threads;
            cfg.printStepDebugInfo = false;
            bench::validateConfig(cfg, plan->isFinal);
            if (EyeBelief::SMC::getExtraCapacity(cfg.targetParticleCount) < cfg.targetParticleCount)
                throw std::invalid_argument("Particle count overflows filter capacity");
            sample.rounds.push_back(cfg.targetParticleCount);
            sample.round_seeds.push_back(cfg.seed);
            if (plan->isFinal) {
                final_scheduled = true;
                sample.run.target = cfg.targetParticleCount;
                sample.run.finalSeed = cfg.seed;
                sample.run.pilots = round;
            }
            return cfg;
        },
        [&](const Context* last, uint32_t round) -> Context {
            auto next = submission.template getNextProposalContext<Context>(last, round);
            bench::validateObservation(next.getObservation(), observation);
            return next;
        });
    if (!final_scheduled || !context) throw std::runtime_error("Missing final round");
    bench::validateObservation(context->getObservation(), observation);
    extract(sample, *filter, sink, observation);
    return sample;
}
} // namespace eye_inside
