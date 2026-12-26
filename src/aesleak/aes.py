"""Reference AES-128 in numpy (FIPS-197), used to check the hardware and to predict its leakage.

Blocks are uint8 arrays of 16 bytes. Byte ``i`` stands in column ``i // 4`` and row ``i % 4``; byte 0 is the most
significant one in the Verilog.
"""

from __future__ import annotations

import numpy as np


def gf_mul(a: int, b: int) -> int:
    """Product in GF(2^8) modulo x^8 + x^4 + x^3 + x + 1."""
    product = 0
    while b:
        if b & 1:
            product ^= a
        a = (a << 1) ^ 0x11B if a & 0x80 else a << 1
        b >>= 1
    return product


def _make_sbox() -> np.ndarray:
    inverse = [0] * 256
    power, inverse_power = 1, 1  # 3 generates the field and 0xF6 is its inverse
    for _ in range(255):
        inverse[power] = inverse_power
        power, inverse_power = gf_mul(power, 3), gf_mul(inverse_power, 0xF6)
    table = []
    for x in inverse:
        y = 0x63
        for shift in range(5):
            y ^= ((x << shift) | (x >> (8 - shift))) & 0xFF
        table.append(y)
    return np.array(table, np.uint8)


SBOX = _make_sbox()
INV_SBOX = np.argsort(SBOX).astype(np.uint8)
HW = np.array([x.bit_count() for x in range(256)], np.uint8)  # Hamming weight
XTIME = np.array([gf_mul(x, 2) for x in range(256)], np.uint8)
RCON = np.array([0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36], np.uint8)
# ShiftRows: byte i of the output is byte SHIFT_ROWS[i] of the input
SHIFT_ROWS = np.array([4 * ((c + r) % 4) + r for c in range(4) for r in range(4)])


def expand_key(key: bytes | np.ndarray) -> np.ndarray:
    """All 11 round keys, [..., 11, 16], for one key or for an array of keys [..., 16]."""
    key = np.frombuffer(key, np.uint8) if isinstance(key, bytes) else np.asarray(key, np.uint8)
    keys = [key]
    for rcon in RCON:
        old = keys[-1]
        word = SBOX[old[..., [13, 14, 15, 12]]]
        word[..., 0] ^= rcon
        new = np.empty_like(old)
        for c in range(0, 16, 4):
            word = word ^ old[..., c : c + 4]
            new[..., c : c + 4] = word
        keys.append(new)
    return np.stack(keys, -2)


def invert_key_schedule(last_round_key: bytes | np.ndarray) -> bytes:
    """Master key that leads to the given key of round 10. The key schedule runs backwards without any secret."""
    key = np.frombuffer(bytes(last_round_key), np.uint8).copy()
    for rcon in RCON[::-1]:
        old = key.copy()
        old[4:] ^= key[:-4]
        word = SBOX[old[[13, 14, 15, 12]]]
        word[0] ^= rcon
        old[:4] ^= word
        key = old
    return key.tobytes()


def round_states(blocks: np.ndarray, key: bytes | np.ndarray) -> np.ndarray:
    """State register after the load and after every round, [n, 11, 16]. The last one is the ciphertext."""
    round_keys = expand_key(key)
    round_keys = np.moveaxis(round_keys, -2, 0)
    state = np.asarray(blocks, np.uint8) ^ round_keys[0]
    states = [state]
    for r in range(1, 11):
        state = SBOX[state][..., SHIFT_ROWS]
        if r < 10:
            a = state.reshape(*state.shape[:-1], 4, 4)
            mixed = a ^ np.bitwise_xor.reduce(a, -1, keepdims=True) ^ XTIME[a ^ np.roll(a, -1, -1)]
            state = mixed.reshape(state.shape)
        state = state ^ round_keys[r]
        states.append(state)
    return np.stack(states, -2)


def encrypt(blocks: np.ndarray | bytes, key: bytes | np.ndarray) -> np.ndarray:
    """Ciphertexts of an array of blocks [n, 16], or of one block given as bytes."""
    if isinstance(blocks, bytes):
        blocks = np.frombuffer(blocks, np.uint8)
    return round_states(blocks, key)[..., -1, :]
