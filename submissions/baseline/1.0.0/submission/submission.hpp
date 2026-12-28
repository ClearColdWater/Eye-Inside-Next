#pragma once

#include<optional>

#include"../benchmark/contract.hpp"
#include"../sampler/assemble/MixinBundle.hpp"
#include"../sampler/SMC/ParticleFilter.hpp"
#include"../sampler/SMC/SystematicResampler.hpp"
#include"../sampler/proposal/ParticleOmega.hpp"
#include"../sampler/proposal/UnconditionalMeanIndependentNodeDebtAuxiliary.hpp"
#include"../sampler/proposal/DeterminedType.hpp"
#include"../sampler/proposal/InstanceLimitHardProposal.hpp"
#include"../sampler/proposal/ReservedBoxesHardProposal.hpp"
#include"../sampler/proposal/PlackettLuceNextExpandIndexProposal.hpp"
#include"../sampler/proposal/LastPlacedHardProposal.hpp"
#include"../sampler/proposal/ConstantMultiStep.hpp"
#include"parameters.hpp"

namespace EyeBelief::submission
{
    struct Submission
    {
        using MixinBundles = IS::stronghold::mixinAssembly::TypeList<
            IS::stronghold::mixinBundles::OmegaMixins,
            IS::stronghold::mixinBundles::UnconditionalNodeDebtMixins,
            IS::stronghold::mixinBundles::DeterminedTypeMixins,
            IS::stronghold::mixinBundles::InstanceLimitMixins,
            IS::stronghold::mixinBundles::ObservedBoxesMixins,
            IS::stronghold::mixinBundles::PlackettLuceMixins<false>,
            IS::stronghold::mixinBundles::LastPlacedMixins,
            IS::stronghold::mixinBundles::ConstantMultiStepMixins
        >;
        using Resampler = SMC::SystematicResampler<double>;

        Parameters parameters;

        explicit Submission(const benchmark::SubmissionEnvironment& environment,
            const observation::Observation<double>& observation)
            : parameters(Parameters::forObservation(environment.maxMeanSeconds,
                static_cast<uint32_t>(observation.nodes.size()))), observation_(observation) {}

        template<typename Context>
        std::optional<benchmark::BootstrapRound<SMC::ParticleFilterConfig<double>>>
        getRoundCfg(const Context*, uint32_t roundIdx)
        {
            if(roundIdx > parameters.pilotRounds)return std::nullopt;
            const bool isFinal = roundIdx == parameters.pilotRounds;
            return benchmark::BootstrapRound<SMC::ParticleFilterConfig<double>>{
                .cfg = {
                    .seed = 0, // Harness-owned.
                    .resampleThreshold = parameters.resampleThreshold,
                    .targetParticleCount = isFinal ? parameters.finalParticles : parameters.pilotParticles,
                    .threadCount = 0, // Harness-owned.
                    .printStepDebugInfo = false,
                    .finalResample = parameters.finalResample
                },
                .isFinal = isFinal
            };
        }

        template<typename Context>
        Context getNextProposalContext(const Context* lastContext, uint32_t)
        {
            Context next;
            next.setConstantMultiStepConfig({.multiSteps = parameters.multiSteps});
            next.setPlackettLuceConfig({
                .plackettLuceMMConfig = {
                    .minGamma = parameters.minGamma,
                    .maxGamma = parameters.maxGamma
                },
                .plackettLuceProposalExponent = parameters.proposalExponent
            });
            next.setObservation(EyeBelief::observation::Observation<double>{observation_});
            next.fromLastProposalContext(lastContext);
            return next;
        }

    private:
        const observation::Observation<double>& observation_;
    };
}
