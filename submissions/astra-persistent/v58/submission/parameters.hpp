#pragma once
#include <algorithm>
#include <cstdint>
namespace EyeBelief::submission {
struct Parameters {
    uint32_t particles;
    double threshold;
    static Parameters forObservation(double budget,unsigned m) {
        return {unsigned(std::clamp(11000.*std::pow(28./std::max(m,28u),.44),5200.,11000.)*(budget<=.5?.25:1)),.66};
    }
};
}
