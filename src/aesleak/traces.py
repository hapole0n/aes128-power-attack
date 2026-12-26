"""Trace files: power traces of one core with everything that is needed to repeat them."""

from __future__ import annotations

from dataclasses import dataclass, fields
from pathlib import Path

import numpy as np

from .device import KEY, Device, add_noise


@dataclass
class TraceSet:
    core: str
    model: str
    key: bytes  # known here, because the chip is simulated; the attack uses it only to say whether it was right
    sigma: float
    seed: int
    steps: int  # samples per clock cycle
    plaintext: np.ndarray  # [n, 16]
    ciphertext: np.ndarray  # [n, 16]
    power: np.ndarray  # [n, samples]

    def __len__(self) -> int:
        return len(self.power)

    def save(self, path: str | Path) -> None:
        np.savez_compressed(path, **{f.name: getattr(self, f.name) for f in fields(self)})

    @classmethod
    def load(cls, path: str | Path) -> TraceSet:
        with np.load(path, allow_pickle=False) as z:
            data = {k: z[k] for k in z.files}
        return cls(
            str(data["core"]),
            str(data["model"]),
            data["key"].tobytes().ljust(16, b"\0"),
            float(data["sigma"]),
            int(data["seed"]),
            int(data["steps"]),
            data["plaintext"],
            data["ciphertext"],
            data["power"],
        )


def record(
    core: str, traces: int, model: str = "glitch", sigma: float = 0.0, seed: int = 1, key: bytes = KEY
) -> TraceSet:
    """Encrypt random blocks on a simulated chip and measure its power."""
    device = Device(core, seed=seed)
    recs = list(device.random_plaintexts(traces, key))
    power = np.concatenate([r.power(model) for r in recs])[:traces]
    if sigma:
        power = add_noise(power, sigma, np.random.default_rng([seed, 1]))
    return TraceSet(
        core,
        model,
        key,
        sigma,
        seed,
        device.steps if model == "glitch" else 1,
        np.concatenate([r.plaintext for r in recs])[:traces],
        np.concatenate([r.ciphertext for r in recs])[:traces],
        power,
    )
