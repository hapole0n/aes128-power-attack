"""Do the two shares ever meet outside the masked multipliers?

The exact check covers one S-box. Around the 20 S-boxes the core has only linear logic, and there the rule is simple:
a wire may depend on share a or on share b, never on both. This module lets the shares flow from the input ports
through every LUT and register of the netlist. Only the cross terms of ``dom_mul`` may mix them. Their registers hold
the product together with a fresh random bit, so behind them the value counts as one share again.
"""

from __future__ import annotations

import re
from collections import Counter

import numpy as np

from .netlist import Netlist

A, B = 1, 2
NAMES = {0: "", A: "a", B: "b", A | B: "ab"}
CROSS_REGISTER = re.compile(r"\.(ab|ba)\.hold\.")
CROSS_LUT = re.compile(r"\.(ab|ba)$")


def flow(netlist: Netlist) -> np.ndarray:
    """Shares that every net can carry, as bits ``A`` and ``B``."""
    carries = np.zeros(netlist.n_nets, int)
    for port, nets in netlist.ports_in.items():
        carries[nets] = {"_a": A, "_b": B, "xa": A, "xb": B}.get(port[-2:], 0)
    # after its register, a cross term belongs to the share of its first operand
    found = [CROSS_REGISTER.search(str(name)) for name in netlist.ff_name]
    fixed = np.array([{"ab": A, "ba": B}[m.group(1)] if m else 0 for m in found])
    order = np.argsort(netlist.arrival()[netlist.lut_out], kind="stable")
    levels = netlist.arrival()[netlist.lut_out][order]
    blocks = [order[levels == level] for level in np.unique(levels)]
    while True:
        for block in blocks:
            carries[netlist.lut_out[block]] = np.bitwise_or.reduce(carries[netlist.lut_in[block]], 1)
        new = carries[netlist.ff_q] | carries[netlist.ff_d] | carries[netlist.ff_ce] | carries[netlist.ff_r]
        new = np.where(fixed, fixed, new)
        if (new == carries[netlist.ff_q]).all():
            return carries
        carries[netlist.ff_q] = new


def summary(netlist: Netlist) -> dict[str, int]:
    """LUTs and registers by the shares they see. ``mixed_elsewhere`` counts violations of the rule."""
    carries = flow(netlist)
    count: Counter[str] = Counter()
    for net, path in zip(netlist.lut_out, netlist.lut_path, strict=True):
        share = NAMES[int(carries[net])]
        if share == "ab":
            share = "cross" if CROSS_LUT.search(str(path)) else "elsewhere"
        count[share] += 1
    mixed_registers = int((carries[netlist.ff_q] == (A | B)).sum())
    return {
        "share_a": count["a"],
        "share_b": count["b"],
        "control": count[""],
        "mixed_in_cross_terms": count["cross"],
        "mixed_elsewhere": count["elsewhere"] + mixed_registers,
    }
