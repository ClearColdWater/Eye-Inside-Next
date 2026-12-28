#pragma once

#include<algorithm>
#include<cstdint>

namespace EyeBelief::submission
{
    // Existing reference settings, not a claim of exhaustive parameter tuning.
    struct Parameters
    {
        uint32_t pilotRounds = 6;
        uint32_t pilotParticles = 1250;
        uint32_t finalParticles = 10000;
        double resampleThreshold = 0.5;
        bool finalResample = true;
        double minGamma = 0.1;
        double maxGamma = 10;
        double proposalExponent = 0.5;
        uint32_t multiSteps = 3;

        static Parameters forBudget(double seconds)
        {
            Parameters parameters;
            if(seconds <= 0.5)
            {
                parameters.pilotParticles /= 4; // 1250 / 4 = 312, integer truncation.
                parameters.finalParticles /= 4;
            }
            return parameters;
        }

        static Parameters forObservation(double seconds, uint32_t nodeCount)
        {
            auto parameters = forBudget(seconds);
            const double scale = std::clamp(16.0 / std::max(1u, nodeCount), 0.24, 1.0);
            parameters.pilotParticles = std::max(16u,
                static_cast<uint32_t>(parameters.pilotParticles * scale));
            parameters.finalParticles = std::max(256u,
                static_cast<uint32_t>(parameters.finalParticles * scale));
            return parameters;
        }
    };
}
