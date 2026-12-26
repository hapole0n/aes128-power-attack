"""Exact check of a masked S-box: can any single wire tell something about the secret input?

The statistical test needs traces and can miss a small leak. For one S-box the question can be answered completely.
Two kinds of observer are tried on every wire:

* ``settled`` sees the final value of the wire,
* ``glitch`` sees every register and input in front of the wire, because a glitch can show any function of them for a
  moment (the glitch-extended probing model).

The wire is safe when the distribution of what the observer sees is the same for all 256 secret inputs. The check goes
through all masks and all random bits. It looks at one wire and one clock cycle at a time: first order, without
transitions between cycles.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .netlist import ONE, Netlist

FULL = ~np.uint64(0)
MAX_BITS = 26  # secret, mask and random bits that are enumerated for one observer


def _variable(k: int, size: int) -> np.ndarray:
    """Truth table of input number ``k`` over ``2**size`` cases, packed into words."""
    words = np.arange(1 << (size - 6), dtype=np.int64)
    if k < 6:
        return np.full(len(words), sum(1 << i for i in range(64) if i >> k & 1), np.uint64)
    return np.where(words >> (k - 6) & 1, FULL, np.uint64(0))


@dataclass
class ProbeReport:
    name: str
    wires: int
    settled: list[int]  # wires whose final value depends on the secret
    glitch: list[int]  # wires that a glitch-extended observer can use

    @property
    def safe(self) -> bool:
        return not self.settled and not self.glitch


class SboxProbe:
    """All wires of one masked S-box (``rtl/masked_sbox.v``)."""

    def __init__(self, netlist: Netlist):
        self.net = netlist
        self.wires = [int(n) for n in netlist.lut_out]
        self.random = {int(n) for n in netlist.ports_in["z"]}
        self.shares = {int(n): (port, bit) for port in ("xa", "xb") for bit, n in enumerate(netlist.ports_in[port])}
        self._lut = {int(out): i for i, out in enumerate(netlist.lut_out)}
        # after every stage was enabled once, a register holds the settled value of its input
        self._register = dict(zip(netlist.ff_q.tolist(), netlist.ff_d.tolist(), strict=True))

    def _parents(self, net: int) -> list[int]:
        if net in self._lut:
            i = self._lut[net]
            return [n for n in self.net.lut_in[i, : self.net.lut_size[i]].tolist() if n > ONE]
        return [self._register[net]] if net in self._register else []

    def _flips(self, net: int, parent: int) -> bool:
        """Does the net change whenever this parent changes, ``net = parent ^ rest``?"""
        if net in self._register:
            return True
        i = self._lut[net]
        table, pins = int(self.net.lut_init[i]), self.net.lut_in[i, : self.net.lut_size[i]].tolist()
        step = 1 << pins.index(parent)
        return pins.count(parent) == 1 and all((table >> v ^ table >> (v ^ step)) & 1 for v in range(1 << len(pins)))

    def sources(self, wire: int) -> frozenset[int]:
        """What a glitch-extended observer sees: the registers and inputs in front of a wire."""
        found, stack = set(), self._parents(wire)
        while stack:
            net = stack.pop()
            if net in self._lut:
                stack += self._parents(net)
            else:
                found.add(net)
        return frozenset(found)

    def _cone(self, seen: frozenset[int], cuts: set[int]) -> tuple[list[int], dict[int, set[int]]]:
        """Everything that the observed nets are computed from, parents first, and who uses what."""
        order, users, visited = [], {}, set()
        stack = [(n, False) for n in sorted(seen)]
        while stack:
            net, ready = stack.pop()
            if ready:
                order.append(net)
            elif net not in visited:
                visited.add(net)
                stack.append((net, True))
                for parent in self._parents(net) if net not in cuts else []:
                    users.setdefault(parent, set()).add(net)
                    stack.append((parent, False))
        return order, users

    def _simplify(self, seen: frozenset[int]) -> tuple[frozenset[int], set[int], list[int]]:
        """Replace masked values by fresh random bits where that is exact.

        If a random bit reaches the observer only through one net, and that net flips with it, then the net is uniform
        and independent of everything else. It becomes a random bit of its own, and the logic behind it is dropped.
        Observed nets of this kind that nothing else uses carry no information and are dropped as well.
        """
        cuts: set[int] = set()
        while True:
            order, users = self._cone(seen, cuts)
            for start in order:
                if start not in self.random:
                    continue
                net = start
                while net not in seen and len(users.get(net, ())) == 1:
                    (user,) = users[net]
                    if not self._flips(user, net):
                        break
                    net = user
                if net != start:
                    cuts.add(net)
                    break
            else:
                fresh = {n for n in seen if (n in cuts or n in self.random) and n not in users}
                if not fresh:
                    return seen, cuts, order
                seen = seen - fresh

    def independent(self, seen: frozenset[int]) -> bool:
        """Is the joint distribution of the observed nets the same for all 256 secret inputs?"""
        seen, cuts, order = self._simplify(seen)
        if not seen:
            return True
        free = [n for n in order if n in cuts or n in self.random]
        size = 16 + len(free)
        if size > MAX_BITS:
            raise ValueError(f"{size} bits are too many to enumerate")
        value = {0: np.zeros(1 << (size - 6), np.uint64), ONE: np.full(1 << (size - 6), FULL)}
        for net in order:  # inputs: random bits first, then the 8 mask bits, then the 8 bits of the secret
            if net in cuts or net in self.random:
                value[net] = _variable(free.index(net), size)
            elif net in self.shares:
                port, bit = self.shares[net]
                value[net] = _variable(len(free) + bit, size)
                if port == "xa":
                    value[net] = value[net] ^ _variable(len(free) + 8 + bit, size)
            elif net in self._register:
                value[net] = value[self._register[net]]
            elif net in self._lut:
                i = self._lut[net]
                pins, table = self.net.lut_in[i, : self.net.lut_size[i]].tolist(), int(self.net.lut_init[i])
                layer = [value[table >> v & 1] for v in range(1 << len(pins))]
                for pin in pins:
                    pairs = zip(layer[::2], layer[1::2], strict=True)
                    layer = [a if a is b else a ^ (value[pin] & (a ^ b)) for a, b in pairs]
                value[net] = layer[0]
            else:  # clock enables
                value[net] = value[0]
        cases = 1 << (size - 8)  # per secret
        reference = None
        for block in range(0, 256, 8):  # eight secrets at a time, so a leak shows up early
            part = slice(block * cases >> 6, (block + 8) * cases >> 6)
            index = np.repeat(np.arange(8, dtype=np.int32) << len(seen), cases)
            for i, net in enumerate(sorted(seen)):
                index |= np.unpackbits(value[net][part].view(np.uint8), bitorder="little").astype(np.int32) << i
            histogram = np.bincount(index, minlength=8 << len(seen)).reshape(8, -1)
            reference = histogram[0] if reference is None else reference
            if (histogram != reference).any():
                return False
        return True

    def first_leak(self) -> int | None:
        """One wire that shows the secret to either observer, or None. Stops as soon as it has one."""
        for wire in self.wires:
            if not self.independent(frozenset([wire])):
                return wire
        views = {self.sources(wire): wire for wire in self.wires}
        return next((wire for seen, wire in views.items() if not self.independent(seen)), None)

    def check(self) -> ProbeReport:
        """Try both observers on every wire."""
        known: dict[frozenset[int], bool] = {}
        settled, glitch = [], []
        for wire in self.wires:
            seen = self.sources(wire)
            if seen not in known:
                known[seen] = self.independent(seen)
            if not known[seen]:
                glitch.append(wire)
            if not self.independent(frozenset([wire])):
                settled.append(wire)
        return ProbeReport(self.net.name, len(self.wires), settled, glitch)
