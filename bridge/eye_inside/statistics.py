"""Online ratio estimates. Storage is proportional to the number of statistics."""

from __future__ import annotations

from dataclasses import dataclass
from math import exp, inf, isfinite, log, sqrt
from sys import float_info
from typing import Hashable, Mapping


@dataclass(frozen=True)
class Estimate:
    mean: float | None = None
    standard_error: float | None = None
    ess_per_run: float | None = None


@dataclass
class _Ratio:
    shift: float = -inf
    weight: float = 0
    mean: float = 0
    second: float = 0
    squared_weight: float = 0
    squared_weight_mean: float = 0
    residual_m2: float = 0
    positive: int = 0

    def add(self, log_mass: float, moment: tuple[float, float, float]):
        d, a, q = moment
        if d == 0 or log_mass == -inf:
            return
        x, xx = a / d, q / d
        scale = log_mass + log(d)
        if scale > self.shift:
            factor = exp(self.shift - scale)
            self.weight *= factor
            self.squared_weight *= factor * factor
            self.residual_m2 *= factor * factor
            self.shift = scale
        w = exp(scale - self.shift)
        if w == 0:
            return
        self.positive += 1
        self.weight += w
        self.mean += (x - self.mean) * (w / self.weight)
        self.second += (xx - self.second) * (w / self.weight)
        # Weighted Welford with weights D_j^2. Recenter at the pooled mean
        # on read, avoiding cancellation in sum(A^2) - 2*p*sum(AD) + p^2*sum(D^2).
        self.squared_weight += w * w
        delta = x - self.squared_weight_mean
        self.squared_weight_mean += delta * (w * w / self.squared_weight)
        self.residual_m2 += w * w * delta * (x - self.squared_weight_mean)

    def estimate(self, runs: int) -> Estimate:
        if not self.weight:
            return Estimate()
        if runs < 2 or self.positive < 2:
            return Estimate(self.mean)
        ss = self.residual_m2 + self.squared_weight * (self.squared_weight_mean - self.mean)**2
        se = sqrt(runs / (runs - 1) * max(0, ss)) / self.weight
        variance = max(0, self.second - self.mean**2)
        if se <= 64 * float_info.epsilon * max(abs(self.mean), sqrt(variance)):
            return Estimate(self.mean, 0.0)
        ess = variance / (runs * se**2) if variance > 0 and se**2 > 0 else None
        return Estimate(self.mean, se, ess if ess is not None and isfinite(ess) else None)


class PosteriorStatistics:
    """Combine independent bootstraps with separate evidence and population mass.

    A moment is (denominator, numerator, square_numerator) relative to a run's
    population mass. Omitted entries contribute zero. A float denotes a Bernoulli
    probability. Keys are arbitrary, e.g. (feature_name, observation_index).
    """

    def __init__(self):
        self.runs = 0
        self.zero_evidence = 0
        self.zero_mass = 0
        self._shift = -inf
        self._mean = self._m2 = self._inverse_n = 0.0
        self._ratios: dict[Hashable, _Ratio] = {}

    def add(self, result: dict, values: Mapping | None = None):
        """Pass the output of Sampler.sample(include_moments=True) or custom values."""
        z, mass, particles = result["log_evidence"], result["log_mass"], result["particles"]
        if not (z < inf and mass < inf and particles > 0):
            raise ValueError("Invalid bootstrap mass or particle target")
        if values is None:
            values = {(name, index): moment for name, rows in result["moments"].items()
                      for index, moment in enumerate(rows)}
        moments = {}
        for key, value in values.items():
            if isinstance(value, (float, int)):
                if not 0 <= value <= 1:
                    raise ValueError(f"Invalid probability for {key}")
                value = (1, value, value)
            d, a, q = value
            if d < 0 or q < 0 or not all(map(isfinite, (d, a, q))):
                raise ValueError(f"Invalid posterior moment for {key}")
            moments[key] = (d, a, q)
        self.runs += 1
        self.zero_evidence += z == -inf
        self.zero_mass += mass == -inf
        self._inverse_n += (1 / particles - self._inverse_n) / self.runs
        if z > self._shift:
            factor = exp(self._shift - z)
            self._mean *= factor
            self._m2 *= factor * factor
            self._shift = z
        weight = exp(z - self._shift) if z != -inf else 0
        delta = weight - self._mean
        self._mean += delta / self.runs
        self._m2 += delta * (weight - self._mean)
        for key, moment in moments.items():
            self._ratios.setdefault(key, _Ratio()).add(mass, moment)

    def estimate(self, key: Hashable) -> Estimate:
        return self._ratios[key].estimate(self.runs)

    def estimates(self):
        return {key: ratio.estimate(self.runs) for key, ratio in self._ratios.items()}

    @property
    def log_mean_evidence(self):
        return self._shift + log(self._mean) if self._mean else -inf

    @property
    def evidence_relative_variance(self):
        if self.runs >= 2 and self._mean:
            return max(0, self._m2) / ((self.runs - 1) * self._mean**2)
        return None

    @property
    def evidence_ess(self):
        relative_variance = self.evidence_relative_variance
        return None if relative_variance is None else 1 / (self._inverse_n + relative_variance)
