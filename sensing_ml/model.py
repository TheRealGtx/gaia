"""Written by Chuqi Jiang, refactored by Giuliano Manzi.
Each node learns its own normal temperature and scores how abnormal the current reading is.
Neighbours share only mu, sigma and n."""

import math
import time
from collections import deque

SIGMA_FLOOR = 0.5   # minimum °C deviation
ZMAX = 4.0
RATE_WINDOW = 10    # s, oldest reading considered
RATE_MAX = 1.5
LEARN_BELOW = 0.4   # maximum score the node learns from
N_MAX = 300
WARMUP = 20         # number of readings before the node trusts its own level score

class NodeModel:
    def __init__(self):
        self.n, self.mu, self.var = 0, 0.0, 0.0     # mu = average, var = variance, sigma = standard deviation, n = number of readings
        self.recent = deque()

    def sigma(self):
        return math.sqrt(self.var) if self.n > 1 else 1.0   # computes sigma only with more than a reading

    def learn(self, x):
        self.n = min(self.n + 1, N_MAX) # tops the number of readings
        a = 1.0 / self.n    # weight of each reading
        d = x - self.mu     # difference between the temperatures and the current mean
        self.mu += a * d    # update the mean
        self.var = (1 - a) * (self.var + a * d * d)     # update the variance

    def level_score(self, x):
        if self.n < WARMUP:
            return 0.0      # not enough data

        z = abs(x - self.mu) / max(self.sigma(), SIGMA_FLOOR)   # difference of the reading from the normal level
        return min(1.0, z / ZMAX)

    def rate_score(self, t, x):
        self.recent.append((t, x))

        while t - self.recent[0][0] > RATE_WINDOW:      # discards the old readings
            self.recent.popleft()

        rise = x - self.recent[0][1]    # if positive the temperature is rising, else it is falling
        return max(0.0, min(1.0, rise / RATE_MAX))  # keeps the value between 0 and 1

    def score(self, values):
        x = float(values["temp"])
        s = max(self.level_score(x), self.rate_score(time.time(), x))

        if s < LEARN_BELOW:
            self.learn(x)   # avoids to learn the hazard as the normal

        return s

    def get_params(self):
        return {"mu": round(self.mu, 3), "sigma": round(self.sigma(), 3), "n": self.n}

    def merge_params(self, others):
        """Merges mean and variance of this node with its neighbours"""
        allp = [{"mu": self.mu, "sigma": self.sigma(), "n": self.n}]
        allp += [p for p in others if p.get("n", 0) > 0]
        total = sum(p["n"] for p in allp)

        if total == 0:
            return

        mu = sum(p["mu"] * p["n"] for p in allp) / total
        var = sum(p["n"] * (p["sigma"] ** 2 + (p["mu"] - mu) ** 2) for p in allp) / total
        self.n = min(total, N_MAX)
        self.mu, self.var = mu, var

model = NodeModel()

def anomaly_score(values):
    return model.score(values)

def get_params():
    return model.get_params()

def merge_params(others):
    model.merge_params(others)