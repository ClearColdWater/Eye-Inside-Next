#include "codec.hpp"

#include <algorithm>
#include <cstdint>
#include <thread>
#include <variant>
#include <vector>

#include "env/ShortSightedEnvironment.hpp"

namespace {
namespace py = pybind11;
using Stronghold = EyeBelief::gen::Stronghold<1536, 512, true, true>;
using NativeEnvironment = EyeInside::env::ShortSightedEnvironment<Stronghold>;

Stronghold generate_stronghold(std::int64_t seed, int chunk_x, int chunk_z) {
    Stronghold stronghold;
    stronghold.generate(seed, chunk_x, chunk_z);
    return stronghold;
}

py::dict get_piece(const Stronghold& stronghold, size_t index) {
    const auto& piece = stronghold.getPieces().at(index);
    const auto& info = stronghold.getExtraInfo();
    const auto box = piece.getBoundingBox();
    py::dict result;
    result["ancestry_hash"] = info.ancestryHash[index];
    result["parent"] = info.parent[index];
    result["which_child"] = info.whichChild[index];
    result["children"] = info.ch[index];
    result["piece_type"] = static_cast<unsigned>(piece.getPieceType());
    result["direction"] = static_cast<unsigned>(piece.direction);
    result["door"] = static_cast<unsigned>(piece.getDoor());
    result["depth"] = piece.depth;
    result["custom_data"] = static_cast<unsigned>(piece.getCustomData());
    result["box"] = py::make_tuple(box.minX, box.minY, box.minZ, box.maxX, box.maxY, box.maxZ);
    return result;
}

class Environment : public NativeEnvironment {
    py::dict map_rooms(const std::vector<int>& indices, bool include_hidden = false) const {
        namespace helpers = EyeInside::env::helpers;
        const auto& hashes = stronghold.getExtraInfo().ancestryHash;
        py::dict result;
        for (int index : indices) {
            if (!helpers::isSynthetic(index)) {
                result[py::int_(hashes[index])] = toObs(index);
            } else if (include_hidden) {
                // An attempted Five Way side exit can be behind a wall even
                // when placement failed. Use its original generation slot.
                auto [parent_obs, slot] = helpers::decompose(index);
                int parent = toGt(parent_obs);
                if (helpers::isHidden(piece(parent), slot)) {
                    auto hash = EyeBelief::utils::updateHash(hashes[parent], slot);
                    result[py::int_(hash)] = toObs(index);
                }
            }
        }
        return result;
    }

public:
    explicit Environment(const Stronghold& source) : NativeEnvironment(Stronghold(source)) {}

    py::dict frontiers() const { return map_rooms(observedFrontiers); }
    py::dict rooms() const { return map_rooms(observed); }
    py::dict door_frontiers() const { return map_rooms(observedFrontiers, true); }

    double step_by_hash(std::uint64_t hash) {
        for (int index : observedFrontiers) {
            if (!EyeInside::env::helpers::isSynthetic(index) &&
                stronghold.getExtraInfo().ancestryHash[index] == hash)
                return step(toObs(index));
        }
        throw std::invalid_argument("Room is not an action frontier");
    }
};
} // namespace

PYBIND11_MODULE(_environment, m) {
    m.doc() = "Vanilla stronghold generation and short-sighted observations.";
    m.def("hardware_threads", [] { return std::max(1u, std::thread::hardware_concurrency()); });
    py::class_<Stronghold>(m, "Stronghold")
        .def("__len__", [](const Stronghold& s) { return s.getPieces().size(); })
        .def("get_piece", &get_piece, py::arg("index"),
             "Ground truth by generation index, with numeric benchmark enum values.");
    m.def("generate_stronghold", &generate_stronghold, py::arg("seed"),
          py::arg("chunk_x"), py::arg("chunk_z"), py::call_guard<py::gil_scoped_release>());
    py::class_<Environment>(m, "ShortSightedEnvironment")
        .def(py::init<const Stronghold&>(), py::arg("stronghold"))
        .def("done", &Environment::done)
        .def("get_elapsed_time", &Environment::getElapsedTime)
        .def("get_visited", &Environment::getVisited)
        .def("get_observed_count", &Environment::getObservedCount)
        .def("get_observed_ancestry_hash", &Environment::rooms,
             "Real observed rooms, including visited rooms, mapped to observation indices.")
        .def("get_action_frontiers_ancestry_hash", &Environment::frontiers,
             "Real unvisited rooms mapped to observation indices.")
        .def("_door_frontiers", &Environment::door_frontiers,
             "Frontiers for game hints, including unresolved hidden attempts without a room.")
        .def("step", &Environment::step_by_hash, py::arg("ancestry_hash"),
             "Visit a real frontier by hash and return the traversal cost.")
        .def("get_actions", &Environment::getActions,
             "Benchmark action indices, including attempted but absent rooms.")
        .def("get_action_costs", &Environment::getActionCosts)
        .def("step_index", &Environment::step, py::arg("index"))
        .def("get_observation", [](const Environment& env) {
            return eye_inside::encode_observation(env.getObservation());
        });
}
