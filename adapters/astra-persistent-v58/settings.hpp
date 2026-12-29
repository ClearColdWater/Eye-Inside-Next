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
    const auto nodes = env.targetObservationNodeCount;
    auto p = submission ? submission->parameters : P::forObservation(env.maxMeanSeconds, nodes);

    // Scale the unrounded v58 two-second target. The submitted scheduler
    // derives its pilot from the final count after any manual override.
    const double base = std::clamp(11000.0 * std::pow(28.0 / std::max(nodes, 28u), 0.44),
                                   5200.0, 11000.0);
    const double target = std::floor(base * env.maxMeanSeconds / 2.0);
    p.particles = static_cast<uint32_t>(std::clamp<double>(target, 256, max_particle_count));

    settings.group("General Settings", "Particle Allocation & Resampling");
    settings.add(p, &P::particles, advanced({"final_particles", "Final Round Particles",
        "Target for the final round. With 25 or more observed nodes, one pilot runs first "
        "with one sixth of this count, rounded down and limited to 640–1700 particles.",
        256, max_particle_count, false,
        "Auto scales with the time budget and observed node count, with a minimum of 256."}));
    settings.add(p, &P::threshold, advanced({"resample_threshold", "ESS Ratio Threshold",
        "Resample when ESS divided by the current particle count drops below this value. "
        "Set to 0 to disable intermediate resampling.", 0}));

    if (submission) submission->parameters = p;
}
} // namespace eye_inside
