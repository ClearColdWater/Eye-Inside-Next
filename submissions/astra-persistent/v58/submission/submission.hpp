#pragma once
#include <optional>
#include "../benchmark/contract.hpp"
#include "../sampler/assemble/MixinBundle.hpp"
#include "../sampler/SMC/ParticleFilter.hpp"
#include "../sampler/SMC/SystematicResampler.hpp"
#include "../sampler/proposal/DeterminedType.hpp"
#include "parameters.hpp"
#include "guide.hpp"

namespace EyeBelief::submission {
struct Submission {
    using MixinBundles=IS::stronghold::mixinAssembly::TypeList<
        IS::stronghold::mixinBundles::DeterminedTypeMixins,guide::Forecast>;
    using Resampler=SMC::SystematicResampler<double>;
    Parameters parameters;
    const observation::Observation<double>& obs;
    Submission(const benchmark::SubmissionEnvironment& env,const observation::Observation<double>& o)
      :parameters(Parameters::forObservation(env.maxMeanSeconds,o.nodes.size())),obs(o){}
    template<typename Context>
    std::optional<benchmark::BootstrapRound<SMC::ParticleFilterConfig<double>>>
    getRoundCfg(const Context*,uint32_t round) {
        if(round>1)return std::nullopt;
        bool pilot=round==0 && obs.nodes.size()>=25;
        uint32_t n=pilot?std::clamp(parameters.particles/6,640u,1700u):parameters.particles;
        return benchmark::BootstrapRound<SMC::ParticleFilterConfig<double>>{
            .cfg={.seed=0,.resampleThreshold=parameters.threshold,.targetParticleCount=n,
                  .threadCount=0,.printStepDebugInfo=false,.finalResample=false},
            .isFinal=!pilot};
    }
    template<typename Context> Context getNextProposalContext(const Context* last,uint32_t round) {
        Context next;
        if(last) {
            // Both rounds have the same observation. Routes contain indices
            // and value objects only, independent of the pilot particles.
            next.remote=last->remote;
            next.routes=last->routes;
        }
        next.setObservation(observation::Observation<double>{obs});
        next.layout.training=round==0 && obs.nodes.size()>=25;
        if(last)next.fit(*last);
        return next;
    }
};
}
