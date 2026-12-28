#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <stdexcept>
#include <utility>
#include <vector>

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "sampler/gen/PieceTypes.hpp"
#include "sampler/utils/Hash.hpp"

namespace eye_inside {
// The worker and its parent run on the same machine. Copy only the documented
// fields into pointer-free records. See _PIECE in eye_inside/particles.py.
class ParticleWriter {
    struct Row {
        std::array<int16_t, 20> fields;
        uint64_t ancestry_hash;
    };
    static_assert(offsetof(Row, ancestry_hash) == 40 && sizeof(Row) == 48);

    const pybind11::object& emit;
    std::vector<Row> rows;

    template<class T>
    static int16_t small(T value) {
        if (!std::in_range<int16_t>(value))
            throw std::overflow_error("Piece field outside the supported layout range");
        return static_cast<int16_t>(value);
    }

public:
    explicit ParticleWriter(const pybind11::object& callback) : emit(callback) {}

    template<class Particle>
    void operator()(size_t slot, const Particle& particle, double weight,
                    const std::vector<int>& mapped) {
        const auto& pieces = particle.getPieces();
        const auto& info = particle.getExtraInfo();
        rows.resize(pieces.size());
        size_t portal = 0;
        for (size_t i = 0; i < pieces.size(); ++i) {
            const auto& p = pieces[i];
            const auto& ch = info.ch[i];
            const auto box = p.getBoundingBox();
            if (p.getPieceType() == EyeBelief::gen::PieceType::PORTAL_ROOM) portal = i;
            int16_t attempts = 0;
            for (unsigned side = 1; side <= 4; ++side)
                if (p.getAttemptedChild(side)) attempts |= 1 << (side - 1);
            rows[i].fields = {
                static_cast<int16_t>(p.getPieceType()), small(p.depth),
                static_cast<int16_t>(p.direction), static_cast<int16_t>(p.getDoor()),
                static_cast<int16_t>(p.getCustomData()), small(info.expandOrder[i]),
                small(info.parent[i]), small(info.whichChild[i]),
                small(ch[0]), small(ch[1]), small(ch[2]), small(ch[3]), small(ch[4]),
                small(box.minX), small(box.minY), small(box.minZ),
                small(box.maxX), small(box.maxY), small(box.maxZ), attempts,
            };
            // addFeatures has already verified that parents precede children.
            rows[i].ancestry_hash = i == 0 ? 42 : EyeBelief::utils::updateHash(
                rows[info.parent[i]].ancestry_hash, info.whichChild[i]);
        }
        pybind11::gil_scoped_acquire acquire;
        emit(slot, weight, particle.ancestorId, portal, mapped,
             pybind11::bytes(reinterpret_cast<const char*>(rows.data()), rows.size() * sizeof(Row)));
    }
};
} // namespace eye_inside
