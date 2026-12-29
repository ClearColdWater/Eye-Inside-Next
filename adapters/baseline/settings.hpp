#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>

#include "config/settings.hpp"
#include "submission/submission.hpp"

namespace eye_inside {
inline void register_settings(Settings& settings,
                              const EyeBelief::benchmark::SubmissionEnvironment& env,
                              EyeBelief::submission::Submission* submission) {
    using P = EyeBelief::submission::Parameters;
    P defaults;
    auto& p = submission ? submission->parameters : defaults;

    // The game allows any positive budget. Keep both truncation points in
    // the published 0.5 s and 2 s profiles.
    const double scale = std::clamp(16.0 / std::max(1u, env.targetObservationNodeCount), 0.24, 1.0);
    const auto count = [&](double rate, uint32_t minimum) {
        const auto target = std::floor(rate * env.maxMeanSeconds) * scale;
        return static_cast<uint32_t>(std::clamp<double>(target, minimum, max_particle_count));
    };
    p.pilotParticles = count(625, 16);
    p.finalParticles = count(5000, 256);

    settings.group("General Settings", "Bootstrap");
    settings.add(p, &P::multiSteps, advanced({"multi_steps", "Max Steps per Batch",
        "Maximum generation steps per particle before checking for completion and resampling.",
        1, 2147483647}));

    settings.group("General Settings", "Particle Allocation & Resampling");
    settings.add(p, &P::pilotRounds, advanced({"pilot_rounds", "Pilot Rounds",
        "Adaptation rounds before the final round. Set to 0 to skip adaptation.", 0, 2147483647}));
    settings.add(p, &P::pilotParticles, advanced({"pilot_particles", "Pilot Round Particles",
        "Target particle count for each pilot round.", 16, max_particle_count, false,
        "Auto uses the time budget and observed node count, with a minimum of 16.", "pilot_rounds"}));
    settings.add(p, &P::finalParticles, advanced({"final_particles", "Final Round Particles",
        "Target particle count for the final round.", 256, max_particle_count, false,
        "Auto uses the time budget and observed node count, with a minimum of 256."}));
    settings.add(p, &P::resampleThreshold, advanced({"resample_threshold", "ESS Ratio Threshold",
        "Resample when ESS divided by the current particle count drops below this value. "
        "Set to 0 to disable intermediate resampling.", 0}));
    settings.add(p, &P::finalResample, advanced({"final_resample", "Resample at Round End",
        "Resample at the end of each round, including pilot rounds."}));

    settings.group("Plackett–Luce (PL)");
    settings.add(p, &P::minGamma, advanced({"min_gamma", "Min Gamma",
        "Lower bound on each fitted node preference. Must be greater than 0 and at most 1.",
        0, 1, true, nullptr, "pilot_rounds"}));
    settings.add(p, &P::maxGamma, advanced({"max_gamma", "Max Gamma",
        "Upper bound on each fitted node preference. Must be at least 1.",
        1, {}, false, nullptr, "pilot_rounds"}));
    settings.add(p, &P::proposalExponent, advanced({"gamma_exponent", "Gamma Exponent",
        "PL raises each fitted gamma to this power. 0 ignores the fit and 1 uses it in full.",
        0, 1, false, nullptr, "pilot_rounds"}));
}
} // namespace eye_inside
