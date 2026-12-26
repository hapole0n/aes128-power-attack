"""The tower field behind the masked S-box, and the Verilog that was written from it."""

import re

import numpy as np
import pytest

from aesleak import aes, tower


@pytest.fixture(scope="module")
def found():
    return tower.search()


def verilog_function(text: str, name: str) -> list[set[int]]:
    """Input bits of every output bit of a linear function, output bit 0 first."""
    body = re.search(rf"{name} = \{{(.*?)\}};", text, re.S).group(1)
    return [{int(i) for i in re.findall(r"f\[(\d)\]", row)} for row in body.split(",")][::-1]


def linear(function, bits: int) -> list[set[int]]:
    images = [function(1 << c) for c in range(bits)]
    return [{c for c in range(bits) if images[c] >> r & 1} for r in range(bits)]


def test_sbox_through_the_tower_equals_the_table(found):
    assert [tower.sbox(x, found) for x in range(256)] == aes.SBOX.tolist()


def test_verilog_has_the_constants_of_the_search(found, root):
    text = (root / "rtl" / "gf_tower.vh").read_text()
    phi, lam = found.phi, found.lam
    assert (phi, lam) == (3, 10)
    rows = {
        name: [set(np.flatnonzero(r).tolist()) for r in m]
        for name, m in (("to_tower", found.to_tower), ("from_tower", found.from_tower))
    }
    assert verilog_function(text, "to_tower") == rows["to_tower"]
    assert verilog_function(text, "from_tower") == rows["from_tower"]
    assert verilog_function(text, "gf4_sq") == linear(lambda x: tower.mul2(x, x), 2)
    assert verilog_function(text, "gf4_sq3") == linear(lambda x: tower.mul2(phi, tower.mul2(x, x)), 2)
    assert verilog_function(text, "gf16_sq") == linear(lambda x: tower.mul4(x, x, phi), 4)
    assert verilog_function(text, "gf16_sq10") == linear(lambda x: tower.mul4(lam, tower.mul4(x, x, phi), phi), 4)
