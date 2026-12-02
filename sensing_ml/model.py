"""Gaia anomaly model (written by Chuqi).

Each node learns its own normal temperature (running mean and variance) and
scores how abnormal the current reading is, from 0 to 1. Neighbours share only
mu, sigma and n (federated learning). node.py uses the three functions at the bottom.
"""
import math
import time
from collections import deque

# Calibrated on real recordings: room temperature against a hair dryer at demo distance.
SIGMA_FLOOR = 0.5     # °C. Below this, sensor noise would cause false alarms
ZMAX = 4.0            # z-score that maps to score 1.0
RATE_WINDOW = 10      # seconds used for the rate-of-change score
RATE_MAX = 1.5        # °C rise within RATE_WINDOW that maps to score 1.0
LEARN_BELOW = 0.4     # only learn from readings that look normal
N_MAX = 300           # cap on the sample count, so the model keeps adapting after merges
WARMUP = 20           # readings before the node trusts its own level score


class NodeModel:
    def __init__(self):
        self.n, self.mu, self.var = 0, 0.0, 0.0
        self.recent = deque()           # (time, temp) for the rate of change

    @property
    def sigma(self):
        return math.sqrt(self.var) if self.n > 1 else 1.0

    def learn(self, x):
        """Running mean and variance: each reading weighs 1/n. n stops at N_MAX,
        so the oldest data slowly fades."""
        self.n = min(self.n + 1, N_MAX)
        a = 1.0 / self.n
        d = x - self.mu
        self.mu += a * d
        self.var = (1 - a) * (self.var + a * d * d)

    def level_score(self, x):
        """How far the reading is from the normal level."""
        if self.n < WARMUP:
            return 0.0                  # not enough data to judge the level yet
        z = abs(x - self.mu) / max(self.sigma, SIGMA_FLOOR)
        return min(1.0, z / ZMAX)

    def rate_score(self, t, x):
        """How fast the temperature rose in the last RATE_WINDOW seconds."""
        self.recent.append((t, x))
        while t - self.recent[0][0] > RATE_WINDOW:
            self.recent.popleft()
        rise = x - self.recent[0][1]    # only rises count: fire heats, it does not cool
        return max(0.0, min(1.0, rise / RATE_MAX))

    def score(self, values):
        x = float(values["temp"])
        s = max(self.level_score(x), self.rate_score(time.time(), x))
        if s < LEARN_BELOW:
            self.learn(x)               # never learn the hazard as the new normal
        return s

    def get_params(self):
        return {"mu": round(self.mu, 3), "sigma": round(self.sigma, 3), "n": self.n}

    def merge_params(self, others):
        """Pooled mean and variance of this node and its neighbours, weighted by n."""
        allp = [{"mu": self.mu, "sigma": self.sigma, "n": self.n}]
        allp += [p for p in others if p.get("n", 0) > 0]
        total = sum(p["n"] for p in allp)
        if total == 0:
            return
        mu = sum(p["mu"] * p["n"] for p in allp) / total
        var = sum(p["n"] * (p["sigma"] ** 2 + (p["mu"] - mu) ** 2) for p in allp) / total
        self.n = min(total, N_MAX)
        self.mu, self.var = mu, var


_model = NodeModel()


def anomaly_score(values):
    return _model.score(values)


def get_params():
    return _model.get_params()


def merge_params(others):
    _model.merge_params(others)
