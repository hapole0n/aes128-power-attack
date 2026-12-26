"""Attacks on the last round of AES-128.

In the last clock cycle the state register changes from ``s9`` to the ciphertext, and only one S-box and one key byte
stand between them: ``s9[j] = InvSbox(ct[p] ^ k10[p])``. For every one of 256 guesses of ``k10[p]`` the attacker can
compute what the register held and predict how many bits switched. The right guess follows the measured power, the
wrong ones do not. Each byte is attacked alone, so there are 16 * 256 guesses instead of 2^128.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .aes import HW, INV_SBOX, SHIFT_ROWS, expand_key, invert_key_schedule

BYTES = np.arange(256)
OLD_BYTE = INV_SBOX[BYTES[:, None] ^ BYTES[None, :]]  # [ct byte, guess] -> byte of s9
DISTANCE = HW[BYTES[:, None] ^ BYTES[None, :]].astype(np.float32)  # [byte of s9, new byte] -> switched bits


def single_bit(bit: int = 0) -> np.ndarray:
    """Prediction of classic DPA: did this one bit of the register switch?"""
    return ((BYTES[:, None] ^ BYTES[None, :]) >> bit & 1).astype(np.float32)


def by_value(profile: np.ndarray) -> np.ndarray:
    """Prediction from a measured table: average power for every value of the byte in s9."""
    return np.repeat(np.asarray(profile, np.float32)[:, None], 256, 1)


class LastRoundAttack:
    """Collects sums over the traces, batch by batch, for all 16 key bytes and 256 guesses.

    ``prediction[a, b]`` is the expected leakage when a register byte changes from ``a`` to ``b``. Memory does not grow
    with the number of traces, and intermediate results are available at any moment.
    """

    def __init__(self, prediction: np.ndarray, samples: int = 1):
        self.prediction = np.asarray(prediction, np.float32)
        self.n = 0
        self.y = np.zeros(samples)
        self.yy = np.zeros(samples)
        self.h = np.zeros((16, 256))
        self.hh = np.zeros((16, 256))
        self.hy = np.zeros((16, 256, samples))

    def update(self, ciphertext: np.ndarray, power: np.ndarray) -> LastRoundAttack:
        y = np.asarray(power, np.float32).reshape(len(ciphertext), -1)
        self.n += len(y)
        self.y += y.sum(0, dtype=np.float64)
        self.yy += np.einsum("nt,nt->t", y, y, dtype=np.float64)
        for p in range(16):
            old = OLD_BYTE[ciphertext[:, p]]
            new = ciphertext[:, SHIFT_ROWS[p]]  # the register byte that held s9[j] now holds this ciphertext byte
            h = self.prediction[old, new[:, None]]
            self.h[p] += h.sum(0, dtype=np.float64)
            self.hh[p] += np.einsum("ng,ng->g", h, h, dtype=np.float64)
            self.hy[p] += h.T @ y
        return self

    def correlation(self) -> np.ndarray:
        """CPA: Pearson correlation of prediction and power, [16 key bytes, 256 guesses, samples]."""
        cov = self.n * self.hy - self.h[..., None] * self.y
        var = (self.n * self.hh - self.h**2)[..., None] * (self.n * self.yy - self.y**2)
        return np.divide(cov, np.sqrt(np.maximum(var, 0)), out=np.zeros_like(cov), where=var > 0)

    def difference(self) -> np.ndarray:
        """DPA: mean power of the traces with prediction 1 minus those with prediction 0, same shape."""
        ones = self.h[..., None]
        zeros = self.n - ones
        return self.hy / np.maximum(ones, 1) - (self.y - self.hy) / np.maximum(zeros, 1)


@dataclass
class KeyGuess:
    """Best guess for every byte of the last round key, and how far the right one is from the top."""

    last_round_key: bytes
    ranks: np.ndarray | None  # [16] 0 means that the right value has the highest score

    @property
    def key(self) -> bytes:
        return invert_key_schedule(self.last_round_key)

    @property
    def found(self) -> int:
        return int((self.ranks == 0).sum()) if self.ranks is not None else 0


def ranks(scores: np.ndarray, key: bytes) -> np.ndarray:
    """Position of the right guess for every key byte, [16] for scores [16, 256]. Ties count against the attacker."""
    right = expand_key(key)[10]
    own = scores[np.arange(16), right][:, None]
    return (scores >= own).sum(1) - 1


def best_key(scores: np.ndarray, key: bytes | None = None) -> KeyGuess:
    """Turn scores [16, 256] into a key. With the true ``key`` the result also says which bytes are right."""
    return KeyGuess(scores.argmax(1).astype(np.uint8).tobytes(), None if key is None else ranks(scores, key))


def remaining_bits(mean_ranks: np.ndarray) -> np.ndarray:
    """Guessing entropy in bits: log2 of the average position of the right byte, summed over the 16 bytes.

    About 112 bits for a blind guess, 0 when every byte is on the first place.
    """
    return np.log2(np.asarray(mean_ranks) + 1).sum(-1)


def rank_curve(
    ciphertext: np.ndarray, power: np.ndarray, key: bytes, prediction: np.ndarray, grid: list[int], method: str = "cpa"
) -> np.ndarray:
    """Ranks of the 16 key bytes after every number of traces in ``grid``, [len(grid), samples, 16].

    Every column of ``power`` is attacked on its own, so one call can compare noise levels or moments in time.
    """
    power = power.reshape(len(power), -1)
    attack = LastRoundAttack(prediction, power.shape[1])
    out, start = [], 0
    for n in grid:
        attack.update(ciphertext[start:n], power[start:n])
        start = n
        scores = attack.correlation() if method == "cpa" else attack.difference()
        out.append([ranks(scores[:, :, s], key) for s in range(power.shape[1])])
    return np.array(out)


def traces_for(success: np.ndarray, grid: list[int], level: float = 0.9) -> int | None:
    """Smallest number of traces from which the success rate stays at or above ``level``."""
    good = np.asarray(success) >= level
    for i, n in enumerate(grid):
        if good[i:].all():
            return int(n)
    return None


class InputProfile:
    """Average power for every value of an S-box input in the last round, measured on a chip with a known key.

    The 16 S-boxes are identical, so their tables are added up. This is the only thing that the attack on the masked
    core without registers needs to know: how many wires switch, on average, for each of the 256 values.
    """

    def __init__(self, samples: int):
        self.count = np.zeros(256)
        self.sums = np.zeros((256, samples))
        self.y = np.zeros(samples)
        self.yy = np.zeros(samples)
        self.n = 0

    def update(self, ciphertext: np.ndarray, power: np.ndarray, key: bytes) -> InputProfile:
        y = np.asarray(power, np.float64)
        self.n += len(y)
        self.y += y.sum(0)
        self.yy += (y * y).sum(0)
        k10 = expand_key(key)[10]
        for p in range(16):
            value = INV_SBOX[ciphertext[:, p] ^ k10[p]]
            member = np.zeros((256, len(y)))
            member[value, np.arange(len(y))] = 1
            self.count += member.sum(1)
            self.sums += member @ y
        return self

    def table(self) -> np.ndarray:
        """[256, samples] average deviation from the mean power."""
        return self.sums / np.maximum(self.count, 1)[:, None] - self.y / self.n

    def correlation(self) -> np.ndarray:
        """Correlation of one S-box input with every sample. The variance caused by the finite profile is removed."""
        variance = self.yy / self.n - (self.y / self.n) ** 2
        signal = self.table().var(0) - variance / self.count.mean()
        return np.sqrt(np.divide(np.maximum(signal, 0), variance, out=np.zeros_like(signal), where=variance > 1e-9))
