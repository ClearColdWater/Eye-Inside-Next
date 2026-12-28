#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "bootstrap.hpp"
#include "particles.hpp"
#include "config/settings.hpp"
#include "environment/codec.hpp"

#ifdef EYE_SETTINGS
#include EYE_SETTINGS
#else
namespace eye_inside {
inline void register_settings(Settings&, const bench::SubmissionEnvironment&,
                              EyeBelief::submission::Submission*) {}
}
#endif

namespace eye_inside {
using Submission = EyeBelief::submission::Submission;

bench::SubmissionEnvironment environment(uint32_t nodes, double seconds, uint32_t threads) {
    if (!std::isfinite(seconds) || seconds <= 0)
        throw std::invalid_argument("Mean time budget must be finite and positive");
    if (!threads) throw std::invalid_argument("Thread count must be positive");
    return {seconds, nodes, threads};
}

py::dict result_dict(const Sample& sample, bool include_moments) {
    const auto& run = sample.run;
    py::dict result;
    result["log_evidence"] = run.logEvidence;
    result["log_mass"] = run.logPopulation;
    result["particles"] = run.target;
    result["population"] = run.population;
    result["final_resampled"] = run.finalResampled;
    result["unique_ancestors"] = sample.unique_ancestors;
    result["rounds"] = sample.rounds;
    result["round_seeds"] = sample.round_seeds;
    py::list probabilities;
    for (const auto& row : run.moments) {
        const auto& portal = row[3]; // subtree_portals
        probabilities.append(portal.denominator ? portal.numerator / portal.denominator : 0.0);
    }
    result["probabilities"] = probabilities;
    if (include_moments) {
        py::dict features;
        for (size_t f = 0; f < posterior::featureCount; ++f) {
            py::list moments;
            for (const auto& row : run.moments) {
                const auto& m = row[f];
                moments.append(py::make_tuple(m.denominator, m.numerator, m.squareNumerator));
            }
            features[posterior::featureNames[f]] = moments;
        }
        result["moments"] = features;
    }
    return result;
}

py::dict sample(py::object value, double seconds, uint32_t threads, uint64_t seed,
                const py::dict& overrides, bool include_moments, const py::object& particle_sink) {
    const auto observation = decode_observation(value);
    const auto env = environment(static_cast<uint32_t>(observation.nodes.size()), seconds, threads);
    Submission submission(env, observation);
    Settings settings(overrides);
    register_settings(settings, env, &submission);
    settings.validate_keys();
    Sample result;
    ParticleWriter writer(particle_sink);
    auto* sink = particle_sink.is_none() ? nullptr : &writer;
    {
        py::gil_scoped_release release;
        result = bootstrap(submission, observation, threads, seed, sink);
    }
    return result_dict(result, include_moments);
}

py::list schema() {
    const py::dict empty;
    Settings settings(empty);
    register_settings(settings, environment(1, 0.5, 1), nullptr);
    return settings.schema;
}

py::dict preview(uint32_t nodes, double seconds, uint32_t threads, const py::dict& overrides) {
    Settings settings(overrides);
    register_settings(settings, environment(nodes, seconds, threads), nullptr);
    settings.validate_keys();
    return settings.effective;
}
} // namespace eye_inside

PYBIND11_MODULE(native, m) {
    namespace py = pybind11;
    m.attr("particle_format") = 1;
    m.def("schema", &eye_inside::schema, "Return the installed core's ordered settings.");
    m.def("preview", &eye_inside::preview, py::arg("nodes"), py::arg("seconds") = 0.5,
          py::arg("threads") = 1, py::arg("overrides") = py::dict());
    m.def("sample", &eye_inside::sample, py::arg("observation"), py::arg("seconds") = 0.5,
          py::arg("threads") = 1, py::arg("seed") = 42, py::arg("overrides") = py::dict(),
          py::arg("include_moments") = false, py::arg("particle_sink") = py::none(),
          "Run one independent bootstrap. Optional moments are (denominator, numerator, "
          "square numerator) per observation node for each benchmark feature.");
}
