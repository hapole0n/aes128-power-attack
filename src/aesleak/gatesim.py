"""Bit-parallel gate-level simulator that counts switching wires, glitches included.

One bit of a 64-bit word belongs to one encryption, so a single numpy operation computes a gate for thousands of
encryptions at once. Time inside a clock cycle runs in small steps: at step 0 the flip-flops change, and a LUT with
delay ``d`` answers ``d`` steps after its inputs changed. A wire that switches, switches back and switches again counts
three times. That is what a real circuit does, and it is the reason why masked logic can still leak.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .netlist import ONE, Netlist

ALL = np.uint64(0xFFFFFFFFFFFFFFFF)


def column_sums(rows: np.ndarray) -> np.ndarray:
    """Number of ones in every bit column of [n, words] uint64, by carry-save adders. Returns [64 * words] uint16."""
    if not len(rows):
        return np.zeros(rows.shape[1] * 64, np.uint16)
    planes = []
    while len(rows):
        carries = []
        while len(rows) > 1:
            if len(rows) == 2:
                carries.append(rows[:1] & rows[1:])
                rows = rows[:1] ^ rows[1:]
                continue
            k = len(rows) // 3
            a, b, c, rest = rows[:k], rows[k : 2 * k], rows[2 * k : 3 * k], rows[3 * k :]
            half = a ^ b
            carries.append((a & b) | (half & c))
            rows = np.concatenate([half ^ c, rest])
        planes.append(rows[0])
        rows = np.concatenate(carries) if carries else rows[:0]
    total = np.zeros(planes[0].size * 64, np.uint16)
    for i, plane in enumerate(planes):
        total += np.unpackbits(plane.view(np.uint8), bitorder="little").astype(np.uint16) << i
    return total


def pack(blocks: np.ndarray) -> np.ndarray:
    """[lanes, bytes] uint8, byte 0 most significant as in the Verilog, to port bits [8 * bytes, words]."""
    bits = np.unpackbits(np.asarray(blocks, np.uint8), axis=1)[:, ::-1]
    return np.packbits(bits.T, axis=1, bitorder="little").copy().view(np.uint64)


def unpack(bits: np.ndarray) -> np.ndarray:
    """Inverse of :func:`pack`."""
    lanes = np.unpackbits(np.ascontiguousarray(bits).view(np.uint8), axis=1, bitorder="little").T
    return np.packbits(lanes[:, ::-1], axis=1)


@dataclass
class Activity:
    """Switching wires in one clock cycle, for every lane."""

    registers: np.ndarray  # [lanes] flip-flops that changed
    settled: np.ndarray  # [lanes] flip-flops and LUT outputs whose final value differs from the previous cycle
    steps: np.ndarray  # [steps, lanes] all transitions at every step, step 0 holds the flip-flops


class GateSim:
    """Simulates ``64 * words`` independent copies of one netlist.

    ``delays`` gives the delay of every LUT in steps. By default all of them are 1.
    """

    def __init__(self, netlist: Netlist, words: int = 64, delays: np.ndarray | None = None):
        self.net, self.words, self.lanes = netlist, words, 64 * words
        self.delays = np.ones(len(netlist.lut_out), int) if delays is None else np.asarray(delays, int)
        self.value = np.zeros((netlist.n_nets, words), np.uint64)
        self.value[ONE] = ALL
        self.steps = int(netlist.arrival(self.delays).max()) + 1
        self._groups = []
        for size in range(1, 7):
            for delay in np.unique(self.delays):
                idx = np.flatnonzero((netlist.lut_size == size) & (self.delays == delay))
                if len(idx):
                    bits = (netlist.lut_init[idx, None] >> np.arange(2**size, dtype=np.uint64)) & np.uint64(1)
                    self._groups.append((int(delay), netlist.lut_in[idx, :size], bits * ALL, netlist.lut_out[idx]))
        self._run(np.ones(netlist.n_nets, bool))

    def _evaluate(self, changed: np.ndarray, now: int, wheel: list[list]) -> None:
        """Compute every LUT with a changed input and put the new output into the time wheel."""
        for delay, inputs, init, out in self._groups:
            sel = np.flatnonzero(changed[inputs].any(1))
            if not len(sel):
                continue
            layer = list(init[sel].T[:, :, None])  # the truth table, halved by every input
            for pin in range(inputs.shape[1]):
                x = self.value[inputs[sel, pin]]
                layer = [low ^ (x & (low ^ high)) for low, high in zip(layer[::2], layer[1::2], strict=True)]
            wheel[now + delay].append((out[sel], layer[0]))

    def _run(self, changed: np.ndarray) -> list[list[np.ndarray]]:
        """Let the logic settle after the marked nets have changed. Returns the switching wires of every step."""
        wheel: list[list] = [[] for _ in range(self.steps + int(self.delays.max()))]
        toggles: list[list[np.ndarray]] = [[] for _ in range(self.steps)]
        for now in range(self.steps):
            for out, new in wheel[now]:
                diff = new ^ self.value[out]
                active = diff.any(1)
                if active.any():
                    self.value[out[active]] = new[active]
                    changed[out[active]] = True
                    toggles[now].append(diff[active])
            if changed.any():
                self._evaluate(changed, now, wheel)
            changed = np.zeros_like(changed)
        return toggles

    def clock(self, inputs: dict[str, np.ndarray]) -> Activity:
        """A rising clock edge. The new inputs [bits, words] appear together with the new register values."""
        net, value = self.net, self.value
        before = value.copy()
        d, q, ce, r = value[net.ff_d], value[net.ff_q], value[net.ff_ce], value[net.ff_r]
        new = (np.where(net.ff_rval[:, None], ALL, np.uint64(0)) & r) | (~r & ((ce & d) | (~ce & q)))
        diff = new ^ q
        changed = np.zeros(net.n_nets, bool)
        changed[net.ff_q[diff.any(1)]] = True
        value[net.ff_q] = new
        for port, bits in inputs.items():
            nets = net.ports_in[port]
            changed[nets[(value[nets] != bits).any(1)]] = True
            value[nets] = bits
        steps = np.zeros((self.steps, self.lanes), np.uint16)
        for t, rows in enumerate(self._run(changed)):
            if rows:
                steps[t] = column_sums(np.concatenate(rows))
        steps[0] = column_sums(diff)
        settled = column_sums(np.concatenate([diff, (before ^ value)[net.lut_out]]))
        return Activity(steps[0].copy(), settled, steps)

    def read(self, port: str) -> np.ndarray:
        """Present value of an output port, [bits, words]."""
        return self.value[self.net.ports_out[port]]
