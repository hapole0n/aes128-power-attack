"""The reference cipher against published vectors."""

import numpy as np

from aesleak import aes


def test_all_286_published_vectors(vectors):
    assert len(vectors) == 286
    keys, plaintexts, ciphertexts = (np.array([list(v[i]) for v in vectors], np.uint8) for i in range(3))
    assert np.array_equal(aes.encrypt(plaintexts, keys), ciphertexts)


def test_key_schedule_of_fips_197_appendix_a():
    round_keys = aes.expand_key(bytes.fromhex("2b7e151628aed2a6abf7158809cf4f3c"))
    assert round_keys[1].tobytes().hex() == "a0fafe1788542cb123a339392a6c7605"
    assert round_keys[10].tobytes().hex() == "d014f9a8c9ee2589e13f0cc8b6630ca6"


def test_key_schedule_runs_backwards(rng):
    for key in rng.integers(0, 256, (50, 16), np.uint8):
        assert aes.invert_key_schedule(aes.expand_key(key)[10]) == key.tobytes()


def test_sbox_known_values():
    assert [int(aes.SBOX[x]) for x in (0x00, 0x01, 0x53, 0xFF)] == [0x63, 0x7C, 0xED, 0x16]
    assert np.array_equal(aes.INV_SBOX[aes.SBOX], np.arange(256))
