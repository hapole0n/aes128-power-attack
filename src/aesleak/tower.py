"""Derivation of the tower field used by the masked S-box in ``rtl/gf_tower.vh``.

The inverse in GF(2^8) splits into a few multiplications in GF(2^4) and GF(2^2), and multiplications are what masking
can protect. The search below finds the constants and the change of basis with the fewest XOR gates.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def mul2(a: int, b: int) -> int:
    """GF(2^2) with w^2 = w + 1."""
    a1, a0, b1, b0 = a >> 1, a & 1, b >> 1, b & 1
    return ((a1 & b0 ^ a0 & b1 ^ a1 & b1) << 1) | (a0 & b0 ^ a1 & b1)


def mul4(a: int, b: int, phi: int) -> int:
    """GF(2^4) with x^2 = x + phi."""
    ah, al, bh, bl = a >> 2, a & 3, b >> 2, b & 3
    hh = mul2(ah, bh)
    return ((mul2(ah, bl) ^ mul2(al, bh) ^ hh) << 2) | (mul2(al, bl) ^ mul2(hh, phi))


def mul8(a: int, b: int, phi: int, lam: int) -> int:
    """GF(2^8) with y^2 = y + lam."""
    ah, al, bh, bl = a >> 4, a & 15, b >> 4, b & 15
    hh = mul4(ah, bh, phi)
    high = mul4(ah, bl, phi) ^ mul4(al, bh, phi) ^ hh
    return (high << 4) | (mul4(al, bl, phi) ^ mul4(hh, lam, phi))


def invert_matrix(m: np.ndarray) -> np.ndarray:
    """Inverse of a square matrix over GF(2)."""
    n = len(m)
    a = np.hstack([m % 2, np.eye(n, dtype=int)])
    for c in range(n):
        pivot = c + int(np.argmax(a[c:, c]))
        a[[c, pivot]] = a[[pivot, c]]
        rows = (a[:, c] == 1) & (np.arange(n) != c)
        a[rows] ^= a[c]
    return a[:, n:]


@dataclass(frozen=True)
class Tower:
    phi: int
    lam: int
    generator: int  # image of the AES element 02
    to_tower: np.ndarray  # row r gives bit r of the tower element
    from_tower: np.ndarray  # back to the AES field, affine map of the S-box included

    @property
    def xor_gates(self) -> int:
        return int(self.to_tower.sum() + self.from_tower.sum()) - 16


AFFINE = np.array([[1 if (c - r) % 8 in (0, 4, 5, 6, 7) else 0 for c in range(8)] for r in range(8)])


def search() -> Tower:
    """Try every constant and every image of 02, and keep the pair of matrices with the fewest XOR gates."""
    found = []
    for phi in (p for p in range(1, 4) if all(mul2(x, x) ^ x ^ p for x in range(4))):
        for lam in (v for v in range(1, 16) if all(mul4(x, x, phi) ^ x ^ v for x in range(16))):
            for g in range(2, 256):
                powers = [1]
                for _ in range(8):
                    powers.append(mul8(powers[-1], g, phi, lam))
                if powers[8] ^ powers[4] ^ powers[3] ^ powers[1] ^ powers[0]:
                    continue  # g does not behave like 02 in the AES field
                t = np.array([[(powers[c] >> r) & 1 for c in range(8)] for r in range(8)])
                found.append(Tower(phi, lam, g, t, AFFINE @ invert_matrix(t) % 2))
    return min(found, key=lambda f: (f.xor_gates, f.to_tower.sum(1).max(), f.from_tower.sum(1).max(), f.phi, f.lam))


def apply_matrix(m: np.ndarray, x: int) -> int:
    bits = np.array([(x >> c) & 1 for c in range(m.shape[1])])
    return sum(int(v) << r for r, v in enumerate(m @ bits % 2))


def sbox(x: int, tower: Tower) -> int:
    """AES S-box computed with the same steps as ``rtl/masked_sbox.v``, without masks."""
    phi, lam = tower.phi, tower.lam
    t = apply_matrix(tower.to_tower, x)
    h, low = t >> 4, t & 15
    d = mul4(low, h, phi) ^ mul4(low, low, phi) ^ mul4(lam, mul4(h, h, phi), phi)
    dh, dl = d >> 2, d & 3
    e = mul2(dl, dh) ^ mul2(dl, dl) ^ mul2(phi, mul2(dh, dh))
    e = mul2(e, e)
    i = (mul2(dh, e) << 2) | mul2(dh ^ dl, e)
    b = (mul4(h, i, phi) << 4) | mul4(h ^ low, i, phi)
    return apply_matrix(tower.from_tower, b) ^ 0x63
