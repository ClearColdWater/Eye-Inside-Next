#pragma once

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <array>
#include <cmath>
#include <optional>
#include <stdexcept>

#include "sampler/observation/Observation.hpp"

namespace eye_inside {
namespace py = pybind11;
using Observation = EyeBelief::observation::Observation<double>;

// Python owns all data crossing the worker boundary. Only the public observation
// goes to a filter, never ground-truth pieces, visited state or world seed.
inline py::dict encode_observation(const Observation& obs) {
    py::dict result;
    if (obs.starterDirection)
        result["starter_direction"] = static_cast<unsigned>(*obs.starterDirection);
    else
        result["starter_direction"] = py::none();
    py::list nodes;
    for (const auto& node : obs.nodes) {
        py::dict fields;
        fields["branch_attempt_likelihood"] = node.branchAttemptLikelihood;
        fields["children"] = node.ch;
        fields["outcome_likelihood"] = node.outcomeLikelihood;
        nodes.append(fields);
    }
    result["nodes"] = nodes;
    return result;
}

inline Observation decode_observation(py::object value) {
    Observation result;
    const auto direction = value["starter_direction"].cast<std::optional<unsigned>>();
    if (direction) {
        if (*direction >= EyeBelief::gen::DIRECTIONS_COUNT)
            throw std::invalid_argument("Invalid starter direction");
        result.starterDirection = static_cast<EyeBelief::gen::Direction>(*direction);
    }
    const auto nodes = value["nodes"].cast<py::list>();
    if (nodes.empty()) throw std::invalid_argument("Missing starter node");
    result.nodes.reserve(nodes.size());
    for (auto fields : nodes) {
        auto attempts = fields["branch_attempt_likelihood"].cast<std::optional<std::array<double, 5>>>();
        auto children = fields["children"].cast<std::array<int, 5>>();
        auto outcomes = fields["outcome_likelihood"].cast<std::array<double, 16>>();
        for (double p : outcomes)
            if (!std::isfinite(p) || p < 0)
                throw std::invalid_argument("Invalid outcome likelihood");
        if (attempts)
            for (double p : *attempts)
                if (!std::isfinite(p) || p < 0 || p > 1)
                    throw std::invalid_argument("Invalid branch attempt likelihood");
        result.nodes.emplace_back(attempts, children, outcomes);
    }
    if (!result.build()) throw std::invalid_argument("Invalid observation tree");
    return result;
}
} // namespace eye_inside
