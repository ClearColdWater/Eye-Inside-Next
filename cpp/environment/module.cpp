#include "codec.hpp"

#include <algorithm>
#include <cstdint>
#include <thread>
#include <variant>
#include <vector>

#include "env/ShortSightedEnvironment.hpp"
#include "env/FarSightedEnvironment.hpp"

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

namespace sight = EyeInside::env::sight;
using Far = EyeInside::env::FarSightedEnvironment<Stronghold>;
using Kind = EyeInside::env::SightActionType;
constexpr const char* action_names[]{"ENTER","PEEK","BREAK_HIDDEN_WALL"};

sight::Settings thresholds(py::dict config) {
    sight::Settings result;
    for (auto [name,value] : config) {
        auto key = name.cast<std::string>();
        auto it = std::find(sight::names.begin(), sight::names.end(), key);
        if (it == sight::names.end() || py::isinstance<py::bool_>(value) ||
            !(py::isinstance<py::float_>(value) || py::isinstance<py::int_>(value)))
            throw std::invalid_argument("Invalid sight setting: " + key);
        result.values[it - sight::names.begin()] = value.cast<double>();
    }
    result.validate();
    return result;
}

template<class Native>
class Wrapped : public Native {
    using Native::stronghold;
    using Native::observed;
    using Native::toObs;
    using Native::toGt;
    using Native::getActionFrontiersAncestryHash;
public:
    using Native::Native;

    py::dict observed_hashes() const {
        namespace helpers = EyeInside::env::helpers;
        const auto& hashes = stronghold.getExtraInfo().ancestryHash;
        py::dict result;
        for (int index : observed) {
            if (helpers::isSynthetic(index)) {
                // Keep the original slot hash even after the action reveals NONE.
                auto [parent_obs, slot] = helpers::decompose(index);
                auto hash = EyeBelief::utils::updateHash(hashes[toGt(parent_obs)], slot);
                result[py::int_(hash)] = toObs(index);
            } else {
                result[py::int_(hashes[index])] = toObs(index);
            }
        }
        return result;
    }

    py::dict frontiers() {
        // The benchmark assigns a hash to every attempt using its original slot.
        const auto indices = this->getActionFrontiers();
        const auto hashes = getActionFrontiersAncestryHash();
        py::dict result;
        for (size_t i = 0; i < indices.size(); ++i)
            result[py::int_(hashes[i])] = indices[i];
        return result;
    }

    double step_index(int index, const std::optional<std::string>& expected = {}) {
        if constexpr (std::is_same_v<Native, Far>) {
            for (auto action : this->getActions()) if (action.index == index) {
                if (expected && *expected != action_names[int(action.type)])
                    throw std::invalid_argument("Action kind does not match frontier");
                return this->step(action);
            }
            throw std::invalid_argument("Not an action frontier");
        } else return this->step(index);
    }

    double step_by_hash(std::uint64_t hash) {
        const auto hashes = getActionFrontiersAncestryHash();
        const auto match = std::find(hashes.begin(), hashes.end(), hash);
        if (match == hashes.end()) throw std::invalid_argument("Hash is not an action frontier");
        return step_index(this->getActionFrontiers()[match - hashes.begin()]);
    }
};

using Environment = Wrapped<NativeEnvironment>;
using FarEnvironment = Wrapped<Far>;

template<class T>
void common(py::class_<T>& binding) {
    binding.def("done", &T::done)
        .def("get_elapsed_time", &T::getElapsedTime)
        .def("get_visited", &T::getVisited)
        .def("get_observed_frontiers", &T::getObservedFrontiers,
             "Unentered leaves of the observation tree, excluding confirmed NONE.")
        .def("get_observed_count", &T::getObservedCount)
        .def("get_observed_ancestry_hash", &T::observed_hashes)
        .def("get_action_frontiers_ancestry_hash", &T::frontiers)
        .def("step", &T::step_by_hash, py::arg("ancestry_hash"))
        .def("get_actions", &T::getActionFrontiers)
        .def("get_action_costs", &T::getActionCosts)
        .def("get_observation", [](const T& env) { return eye_inside::encode_observation(env.getObservation()); });
}
} // namespace

PYBIND11_MODULE(_environment, m) {
    m.doc() = "Vanilla stronghold generation and short- and far-sighted observations.";
    m.def("hardware_threads", [] { return std::max(1u, std::thread::hardware_concurrency()); });
    py::class_<Stronghold>(m, "Stronghold")
        .def("__len__", [](const Stronghold& s) { return s.getPieces().size(); })
        .def("_has_room", [](const Stronghold& s, std::uint64_t hash) {
            const auto& hashes = s.getExtraInfo().ancestryHash;
            return std::find(hashes.begin(), hashes.end(), hash) != hashes.end();
        }, py::arg("ancestry_hash"), "Check a game room entry against the generated layout.")
        .def("get_piece", &get_piece, py::arg("index"),
             "Ground truth by generation index, with numeric benchmark enum values.");
    m.def("generate_stronghold", &generate_stronghold, py::arg("seed"),
          py::arg("chunk_x"), py::arg("chunk_z"), py::call_guard<py::gil_scoped_release>());
    py::class_<Environment> near(m, "ShortSightedEnvironment");
    common(near);
    near.def(py::init([](const Stronghold& world, bool stop) {
            return std::make_unique<Environment>(Stronghold(world),stop);
        }), py::arg("stronghold"), py::arg("stop_at_portal") = true)
        .def("step_index", [](Environment& env, int i) { return env.step_index(i); }, py::arg("index"));
    py::class_<FarEnvironment> far(m, "FarSightedEnvironment");
    common(far);
    far.def(py::init([](const Stronghold& world, py::dict config, bool stop) {
            return std::make_unique<FarEnvironment>(Stronghold(world),thresholds(config),stop);
        }), py::arg("stronghold"), py::arg("thresholds") = py::dict(), py::arg("stop_at_portal") = true)
        .def_static("defaults", [] {
            py::dict result;
            for (size_t i=0; i<sight::COUNT; ++i)
                result[py::str(sight::names[i])] = sight::Settings{}.values[i];
            return result;
        })
        .def("get_action_types", [](FarEnvironment& env) {
            py::list result;
            for (auto action : env.getActions()) result.append(action_names[int(action.type)]);
            return result;
        })
        .def("step_index", &FarEnvironment::step_index, py::arg("index"), py::arg("action") = py::none())
        .def("get_state", [](const FarEnvironment& env, int index) {
            const auto& n = env.state(index);
            py::dict result;
            constexpr const char* walls[]{"UNKNOWN","HIDDEN","OPEN"};
            result["wall"] = walls[int(n.wall)];
            result["entered"] = n.entered;
            result["door"] = !n.door ? py::none() : py::cast(
                *n.door==EyeBelief::gen::Door::IRON_DOOR ? "IRON_DOOR" :
                *n.door==EyeBelief::gen::Door::WOOD_DOOR ? "WOOD_DOOR" : "CLEAR");
            result["open"] = n.open;
            return result;
        }, py::arg("index"))
        .def("_enter", &FarEnvironment::recordEntry)
        .def("_door", &FarEnvironment::recordDoor);
}
