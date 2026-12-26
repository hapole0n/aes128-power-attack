"""The exact check has to pass the right S-box and to catch the wrong ones."""

from collections import Counter

import numpy as np
import pytest

from aesleak.probing import SboxProbe
from aesleak.report import load_sbox


def test_no_wire_of_the_dom_sbox_leaks():
    report = SboxProbe(load_sbox("sbox_dom")).check()
    assert report.wires > 200
    assert report.safe
    assert SboxProbe(load_sbox("sbox_dom")).first_leak() is None


def test_the_first_version_is_caught():
    """It passed the statistical test on the whole core. The fault is in the cross terms of two multipliers."""
    netlist = load_sbox("sbox_first")
    report = SboxProbe(netlist).check()
    path = dict(zip(netlist.lut_out.tolist(), netlist.lut_path.tolist(), strict=True))
    assert report.settled == []
    assert Counter(path[w] for w in report.glitch) == {"mul1.ab": 11, "mul1.ba": 11, "mul2.ab": 2, "mul2.ba": 2}


def test_without_registers_glitches_leak_and_settled_wires_do_not():
    report = SboxProbe(load_sbox("sbox_naive")).check()
    assert report.settled == []
    assert len(report.glitch) > 100


def test_an_unmasked_input_is_caught():
    """Observer of xa and xb together: it sees the secret."""
    netlist = load_sbox("sbox_dom")
    probe = SboxProbe(netlist)
    a, b = netlist.ports_in["xa"][3], netlist.ports_in["xb"][3]
    assert probe.independent(frozenset([int(a)]))
    assert probe.independent(frozenset([int(b)]))
    assert not probe.independent(frozenset([int(a), int(b)]))


@pytest.mark.parametrize("bit", [0, 4, 6, 10])
def test_a_missing_random_bit_is_caught(bit):
    """Tie one of the 18 random bits to 0 and the check must fail."""
    netlist = load_sbox("sbox_dom")
    dead = netlist.ports_in["z"][bit]
    netlist.lut_in = np.where(netlist.lut_in == dead, 0, netlist.lut_in)
    assert SboxProbe(netlist).first_leak() is not None
