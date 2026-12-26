"""Leakage test (TVLA, ISO/IEC 17825): does the power depend on the data at all?

Half of the encryptions, chosen by a coin toss, use one fixed block, the others random blocks. Welch's t-test compares
both groups at every sample. |t| above 4.5 means that the chip leaks. The test does not say how to use the leak, and a
pass is a statement about the number of traces that were tested.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .device import FIXED_BLOCK, KEY, MODELS, Device

THRESHOLD = 4.5


class Moments:
    """Running sums for mean, variance and the fourth central moment of every sample."""

    def __init__(self, samples: int):
        self.n = 0
        self.power = np.zeros((4, samples))

    def update(self, x: np.ndarray) -> None:
        self.n += len(x)
        q = np.ones_like(x)
        for i in range(4):
            q = q * x
            self.power[i] += q.sum(0)

    def central(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        m1, m2, m3, m4 = self.power / max(self.n, 1)
        return m1, m2 - m1**2, m4 - 4 * m1 * m3 + 6 * m1**2 * m2 - 3 * m1**4


def welch(
    mean_a: np.ndarray, var_a: np.ndarray, n_a: int, mean_b: np.ndarray, var_b: np.ndarray, n_b: int
) -> np.ndarray:
    """Welch's t. Samples that never change in both groups give 0, a constant difference gives infinity."""
    spread = np.sqrt(np.maximum(var_a, 0) / n_a + np.maximum(var_b, 0) / n_b)
    gap = mean_a - mean_b
    flat = spread < 1e-9
    t = np.divide(gap, spread, out=np.zeros_like(gap), where=~flat)
    return np.where(flat & (np.abs(gap) > 1e-9), np.copysign(np.inf, gap), t)


class LeakageTest:
    """Welch's t-test between two groups of traces, first order (means) and second order (variances)."""

    def __init__(self, samples: int):
        self.groups = Moments(samples), Moments(samples)
        self.offset: np.ndarray | None = None

    def update(self, power: np.ndarray, fixed: np.ndarray) -> None:
        x = np.asarray(power, np.float64)
        if self.offset is None:
            self.offset = x.mean(0).round()  # keeps the fourth powers small, the statistics do not change
        x = x - self.offset
        self.groups[0].update(x[fixed])
        self.groups[1].update(x[~fixed])

    def t(self, order: int = 1) -> np.ndarray:
        a, b = self.groups
        (mean_a, var_a, m4_a), (mean_b, var_b, m4_b) = a.central(), b.central()
        if order == 1:
            return welch(mean_a, var_a, a.n, mean_b, var_b, b.n)
        if order == 2:
            return welch(var_a, m4_a - var_a**2, a.n, var_b, m4_b - var_b**2, b.n)
        raise ValueError("order must be 1 or 2")

    @property
    def traces(self) -> int:
        return self.groups[0].n + self.groups[1].n


@dataclass
class TvlaResult:
    core: str
    traces: int
    tests: dict[str, LeakageTest]  # one per power model

    def max_t(self, model: str, order: int = 1) -> float:
        return float(np.abs(self.tests[model].t(order)).max())

    def leaks(self, model: str, order: int = 1) -> bool:
        return self.max_t(model, order) > THRESHOLD


def run(
    device: Device,
    traces: int,
    target: str = "plaintext",
    models: tuple[str, ...] = MODELS,
    sigma: float = 0.0,
    progress=None,
) -> TvlaResult:
    """Fixed against random plaintext (key constant), or with ``target="key"`` fixed against random key."""
    if target not in ("plaintext", "key"):
        raise ValueError("target must be 'plaintext' or 'key'")
    tests: dict[str, LeakageTest] = {}
    fixed_value = np.frombuffer(FIXED_BLOCK if target == "plaintext" else KEY, np.uint8)
    key = np.frombuffer(KEY, np.uint8)
    done = 0
    while done < traces:
        fixed = device.rng.integers(0, 2, device.lanes).astype(bool)
        varied = np.where(fixed[:, None], fixed_value, device.random_blocks())
        rec = device.encrypt(varied, key) if target == "plaintext" else device.encrypt(device.random_blocks(), varied)
        for model in models:
            power = rec.power(model).astype(np.float64)
            if sigma:
                power += device.rng.normal(0, sigma, power.shape)
            tests.setdefault(model, LeakageTest(power.shape[1])).update(power, fixed)
        done += device.lanes
        if progress:
            progress(done, tests)
    return TvlaResult(device.core.name, done, tests)
