"""The netlists inside the package: do they belong to the Verilog, and do they compute AES?"""

import numpy as np
import pytest

from aesleak import aes, domains
from aesleak.device import CORES, Device
from aesleak.netlist import Netlist
from aesleak.report import load_sbox
from aesleak.synth import TARGETS


@pytest.mark.parametrize("target", TARGETS, ids=lambda t: t.name)
def test_netlist_was_made_from_the_present_verilog(target):
    assert load_sbox(target.name).source == target.digest(), "run: aesleak synth --write"


@pytest.mark.parametrize("core", CORES)
def test_gate_level_known_answers(core, vectors):
    device = Device(core, words=5)
    keys, plaintexts, ciphertexts = (np.array([list(v[i]) for v in vectors], np.uint8) for i in range(3))
    fill = device.lanes - len(vectors)
    recording = device.encrypt(np.vstack([plaintexts, plaintexts[:fill]]), np.vstack([keys, keys[:fill]]))
    assert np.array_equal(recording.ciphertext[: len(vectors)], ciphertexts)


def test_register_count_of_the_unprotected_core():
    """128 state, 128 key, 4 round, 8 round constant, busy, done, trigger. More would mean copies."""
    assert CORES["plain"].netlist().area()["ff"] == 128 + 128 + 4 + 8 + 3


def test_save_and_load(tmp_path):
    first = load_sbox("sbox_dom")
    first.save(tmp_path / "copy.npz")
    second = Netlist.load(tmp_path / "copy.npz")
    assert second.name == first.name
    assert np.array_equal(second.lut_init, first.lut_init)
    assert {k: v.tolist() for k, v in second.ports_in.items()} == {k: v.tolist() for k, v in first.ports_in.items()}


def test_shares_meet_only_in_the_cross_terms():
    count = domains.summary(CORES["dom"].netlist())
    assert count["mixed_elsewhere"] == 0
    assert count["share_a"] > 1000
    assert count["share_b"] > 1000
    assert domains.summary(CORES["naive"].netlist())["mixed_elsewhere"] > 0


def test_masks_never_repeat_the_same_power():
    """The same block and key again and again: the masked core has to look different every time."""
    for core, constant in (("plain", True), ("dom", False)):
        device = Device(core, words=1)
        block = np.zeros((device.lanes, 16), np.uint8)
        device.encrypt(block, aes.SBOX[:16].tobytes())
        power = device.encrypt(block, aes.SBOX[:16].tobytes()).registers
        assert (np.ptp(power, axis=0) == 0).all() == constant


def test_equality_sees_one_wrong_bit_and_ignores_the_fingerprint():
    one, two = load_sbox("sbox_dom"), load_sbox("sbox_dom")
    two.source = "other"
    assert one == two
    two.lut_init[3] ^= np.uint64(1)
    assert one != two
