// Compile via tools/check_astra_far.py against exactly the staged game submission.
#include <cassert>
#include <cmath>
#include <iostream>
#include <span>
#include <variant>
#include "benchmark/runner.hpp"
#include "env/FarSightedEnvironment.hpp"

namespace {
using namespace EyeBelief::submission::guide;
using World = Stronghold<1536, 512, true, true>;
using Env = EyeInside::env::FarSightedEnvironment<World>;
using Guide = EyeBelief::benchmark::HarnessAssembly<EyeBelief::submission::Submission, false>::Context;

int outcomeOf(const StrongholdPiece& p) {
    return int(EyeInside::env::helpers::typeDataToOutcome(p.getPieceType(), p.getCustomData()));
}

bool contains(Box outer, Box inner) {
    return outer.minX <= inner.minX && outer.minY <= inner.minY && outer.minZ <= inner.minZ &&
           outer.maxX >= inner.maxX && outer.maxY >= inner.maxY && outer.maxZ >= inner.maxZ;
}

void checkPlace(const Place& at, const StrongholdPiece& p) {
    assert(at.depth == p.depth && at.dir == p.direction);
    auto actual = p.getBoundingBox(), predicted = at.actual(outcomeOf(p));
    assert(contains(predicted, actual) && contains(actual, predicted));
    if (outcomeOf(p) >= 3) assert(contains(actual, at.test(0)));
}

void checkConnectors() {
    int checked = 0;
    bool seen[12][4]{};
    for (int seed = 0; seed < 100; ++seed) {
        World world;
        world.generate(uint64_t(seed));
        const auto& pieces = world.getPieces();
        int edges = 0;
        for (const auto& p : pieces) {
            int k = Remote::outcome(p.getPieceType());
            if (k < 0) continue;
            Place at{0, 0, 0, p.direction, p.depth};
            eachConnector(at, k, p.getBoundingBox(), [&](int slot, Place child, double) {
                int id = world.getExtraInfo().ch[p.id][slot];
                if (id < 0) return;
                seen[k][int(p.direction)] = true;
                checkPlace(child, pieces.at(id));
                ++edges;
            });
        }
        assert(edges + 2 == int(pieces.size())); // exclude starter and forced five-way
        checked += edges;
    }
    for (int k = 3; k <= 11; ++k)
        for (bool hit : seen[k]) assert(hit);
    std::cout << checked << " generated child boxes checked in four orientations\n";
}

// Replay the generator's placement order as a single possible particle.
// Ground truth is used only by this test. The guide receives the public tree.
int checkLayout(int seed, int steps) {
    World world;
    world.generate(seed, -23, 15);
    auto pieces = world.getPieces();
    auto edges = world.getExtraInfo().ch;
    const auto root = pieces[0].getBoundingBox();
    for (auto& p : pieces)
        p.info.boundingBox.offset(2 - root.minX, 64 - root.minY, 2 - root.minZ);
    Env env(std::move(world), {}, false);
    for (int i = 0; i < steps; ++i) env.step(env.getActions().at(0));
    auto obs = env.getObservation();
    // Bench checks decision weights and replays otherwise extinct proposals.
    // A survivor after ignoring a total rejection indicates lost support.
    EyeBelief::benchmark::RunRequest request;
    request.observation.targetNodes = unsigned(obs.nodes.size());
    request.seed = 42;
    request.threads = 4;
    request.budget = .5;
    request.counterfactual = true;
    auto result = EyeBelief::benchmark::runOnce<EyeBelief::submission::Submission, true>(request, obs);
    assert(std::isfinite(result.logLikelihood));
    Guide ctx;
    ctx.setObservation(Obs(obs));
    const auto& l = ctx.layout;
    assert(l.enabled && l.slots.size() == obs.nodes.size());
    std::array<int, 16> quotas{};
    int required = 0, jobs = 0;
    std::vector<int> gt(obs.nodes.size(), -1), observed(pieces.size(), -1);
    gt[0] = 0;
    for (int i = 0; i < int(obs.nodes.size()); ++i) {
        const auto& node = obs.nodes[i];
        if (gt[i] >= 0) observed[gt[i]] = i;
        if (i > 1) {
            T t = ctx.getDeterminedType()[i];
            if (PieceTypeSelection::instanceLimit(t)) ++quotas[unsigned(t)];
            if (!node.outcomeLikelihood[none]) ++required;
        }
        int n = 0;
        for (int slot = 0; slot < 5; ++slot) {
            int c = node.ch[slot];
            if (c < 0) continue;
            gt[c] = edges.at(gt[i])[slot];
            assert(l.slots[c].parent == i && l.jobs[i].child[n] == c);
            ++n;
        }
        assert(l.jobs[i].n == n);
        jobs += i > 0 && n > 0;
    }
    assert(quotas == l.reserved && required == l.required && jobs == l.count);
    if (seed == 9) assert(!l.slots.at(8).located && quotas[unsigned(T::LIBRARY)] == 1);
    if (steps == 319) assert(l.slots.size() > 256);

    Deferred state;
    auto masks = l.initMask;
    int bindings = 0;
    for (const auto& p : pieces) {
        int i = observed[p.id];
        if (i > 0) {
            const auto& s = l.slots[i];
            if (s.located) checkPlace(s.place, p);
            else if (s.code != flat) {
                auto b = std::find_if(state.pending.begin(), state.pending.end(),
                                      [i](const auto& item) { return item.id == i; });
                assert(b != state.pending.end());
                const auto& shape = *b->geometry;
                assert(&state.view(l)[i] == &shape);
                checkPlace(shape.place, p);
                Mask expected = shape.initial;
                for (unsigned h = 0; h < p.id; ++h)
                    expected = combine(expected, shape.intersects(pieces[h].getBoundingBox()));
                assert(expected == masks[i]);
                if (s.requiresBox()) assert(contains(p.getBoundingBox(), shape.box));
                auto clone = state;
                clone.release(i);
                assert(clone.pending.size() + 1 == state.pending.size());
                assert(&clone.view(l)[i] == &s);
                ++bindings;
            }
            state.release(i);
        }
        state.mark(p.getBoundingBox(), masks);
        if (i >= 2 && l.slots[i].type == T::UNKNOWN && l.jobs[i].n) {
            Place at{0, 0, 0, p.direction, p.depth};
            state.bind(l, obs, i, at, outcomeOf(p), p.getBoundingBox(),
                       std::span(pieces).first(p.id + 1), masks);
        }
    }
    return bindings;
}
}

int main() {
    checkConnectors();
    checkLayout(1, 10);
    checkLayout(0, 319);
    int checked = 0;
    for (auto [seed, steps] : {std::pair{9, 2}, {2, 1}, {34, 2}, {172, 9}, {66, 11}}) {
        int n = checkLayout(seed, steps);
        assert(n > 0);
        checked += n;
    }
    std::cout << checked << " deferred placements and their collision histories checked. Bench decision checks passed\n";
}
