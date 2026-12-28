import math
import random
import unittest

from eye_inside import PosteriorStatistics, generate_stronghold, ShortSightedEnvironment
from eye_inside.sampling import Batch
from eye_inside.settings import Settings


def run(z, mass, n=256):
    return {"log_evidence": z, "log_mass": mass, "particles": n}


class StatisticsTests(unittest.TestCase):
    def test_ratio_and_bootstrap_error(self):
        s = PosteriorStatistics()
        s.add(run(math.log(.1), math.log(.1)), {"door": .8})
        self.assertIsNone(s.estimate("door").standard_error)
        self.assertIsNone(s.evidence_ess)
        s.add(run(math.log(.3), math.log(.3)), {"door": .2})
        est = s.estimate("door")
        self.assertAlmostEqual(est.mean, .35)
        self.assertAlmostEqual(est.standard_error, .225)
        self.assertAlmostEqual(est.ess_per_run, .35 * .65 / (2 * .225**2))
        self.assertAlmostEqual(s.evidence_ess, 1 / (.5 + 1/256))

    def test_conditional_moments_and_zero_population(self):
        s = PosteriorStatistics()
        s.add(run(-math.inf, -math.inf), {"x": (0, 0, 0)})
        self.assertIsNone(s.estimate("x").mean)
        self.assertIsNone(s.evidence_ess)
        s.add(run(-1, -math.inf), {"x": (0, 0, 0)})
        self.assertEqual(s.zero_evidence, 1)
        self.assertEqual(s.zero_mass, 2)
        self.assertAlmostEqual(s.evidence_relative_variance, 2)
        s.add(run(-1, -1), {"x": (.5, 2, 8)})
        s.add(run(-1, -1 + math.log(2)), {"x": (.5, 5, 50)})
        self.assertAlmostEqual(s.estimate("x").mean, 8)
        self.assertAlmostEqual(s.estimate("x").standard_error, math.sqrt(4 / 3 * 8) / 1.5)
        self.assertAlmostEqual(s.evidence_ess, 1 / (1/256 + 4/9))

    def test_constant_estimates_never_have_infinite_ess(self):
        s = PosteriorStatistics()
        for n in (256, 512, 256):
            s.add(run(-12000, -12000, n), {"zero": 0., "one": 1., "half": .5})
        self.assertAlmostEqual(s.evidence_ess, 3 / (2/256 + 1/512))
        for estimate in s.estimates().values():
            self.assertIsNone(estimate.ess_per_run)
            self.assertEqual(estimate.standard_error, 0.)

    def test_shifted_online_statistics_match_two_pass_reference(self):
        rng = random.Random(135)
        s = PosteriorStatistics()
        samples = []
        for i in range(1500):
            z = -40000 + rng.uniform(-12, 12) if i % 5 else -math.inf
            mass = z + rng.uniform(-1, 1) if i % 7 else -math.inf
            p = rng.uniform(.84, .87)
            n = rng.randrange(256, 10000)
            s.add(run(z, mass, n), {"door": p})
            samples.append((math.exp(z + 40000), math.exp(mass + 40000), p, n))
        count = len(samples)
        total = math.fsum(d for _, d, _, _ in samples)
        mean = math.fsum(d*x for _, d, x, _ in samples) / total
        ss = math.fsum((d * (x - mean))**2 for _, d, x, _ in samples)
        mean_z = math.fsum(z for z, *_ in samples) / count
        rv = math.fsum((z - mean_z)**2 for z, *_ in samples) / (count - 1) / mean_z**2
        est = s.estimate("door")
        self.assertAlmostEqual(est.mean, mean, places=13)
        self.assertAlmostEqual(est.standard_error, math.sqrt(count/(count-1)*ss)/total, places=13)
        self.assertAlmostEqual(s.evidence_ess, 1 / (rv + math.fsum(1/n for *_, n in samples)/count))
        self.assertAlmostEqual(s.log_mean_evidence, math.log(mean_z) - 40000)

    def test_backtrack_aggregates_real_siblings_before_measuring_uncertainty(self):
        env = ShortSightedEnvironment(generate_stronghold(-1, -23, 15))
        env.step(42000000294)
        batch = Batch(env, None, Settings("baseline"))
        # Node 4 is an absent child. Its posterior mass must not be assigned
        # to any game door. Siblings 3 and 5 are perfectly anticorrelated.
        s = batch.stats
        for probs in ([1, 1, .2, .4, .1, .3], [1, 1, .2, .1, .1, .6]):
            s.add(run(0., 0.), batch.door_probabilities(probs))
        key = str(494826422153510924)
        self.assertAlmostEqual(s.estimate(("forward", "42")).mean, .9)
        self.assertAlmostEqual(s.estimate(("back", key)).mean, .7)
        self.assertEqual(s.estimate(("back", key)).standard_error, 0)
        self.assertIsNone(s.estimate(("back", key)).ess_per_run)
        self.assertGreater(s.estimate(("forward", str(int(key)+1))).standard_error, 0)
