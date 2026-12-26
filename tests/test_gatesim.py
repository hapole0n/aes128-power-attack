"""The gate-level simulator against numpy, against the reference cipher and against Icarus Verilog."""

import numpy as np
import pytest

from aesleak import aes, hdl
from aesleak.device import KEY, Device
from aesleak.gatesim import ALL, GateSim, column_sums, pack, unpack
from aesleak.netlist import Netlist


@pytest.mark.parametrize("rows", [0, 1, 2, 3, 7, 64, 1001])
def test_column_sums(rows, rng):
    x = rng.integers(0, 2**64, (rows, 3), np.uint64)
    bits = np.unpackbits(x.view(np.uint8), axis=1, bitorder="little")
    assert np.array_equal(column_sums(x), bits.sum(0))


def test_pack_and_unpack(rng):
    blocks = rng.integers(0, 256, (128, 16), np.uint8)
    bits = pack(blocks)
    assert np.array_equal(unpack(bits), blocks)
    assert int(bits[127, 0]) & 1 == blocks[0, 0] >> 7  # byte 0 is the most significant one


def chain() -> Netlist:
    """q ^ (delayed q): one register that drives an XOR directly and through two buffers, a circuit made to glitch."""
    zero = np.zeros(1, np.int32)
    return Netlist(
        "chain", 7, {"d": np.array([2])}, {"y": np.array([6])},
        lut_in=np.array([[3, 0, 0, 0, 0, 0], [4, 0, 0, 0, 0, 0], [3, 5, 0, 0, 0, 0]], np.int32),
        lut_init=np.array([0b10, 0b10, 0b0110], np.uint64), lut_size=np.array([1, 1, 2], np.uint8),
        lut_out=np.array([4, 5, 6], np.int32), lut_mux=np.zeros(3, bool),
        ff_d=np.array([2], np.int32), ff_q=np.array([3], np.int32), ff_ce=zero + 1, ff_r=zero,
        ff_rval=np.zeros(1, bool), ff_name=np.array(["q"]), lut_path=np.array(["", "", ""]),
    )  # fmt: skip


def test_a_glitch_is_counted_twice_and_settles_to_nothing():
    sim = GateSim(chain(), words=1)
    sim.clock({"d": np.full((1, 1), ALL)})  # d = 1 waits at the register
    activity = sim.clock({"d": np.full((1, 1), ALL)})  # q rises, y goes up after 1 step and down after 3
    assert activity.steps[:, 0].tolist() == [1, 2, 1, 1]
    assert activity.settled[0] == 3  # q and the two buffers; y is back at 0
    assert sim.read("y")[0, 0] == 0


def test_register_activity_is_the_hamming_distance_of_state_and_key():
    """The power model of the first version, but measured on the netlist. Only control bits come on top."""
    device = Device("plain", words=8)
    recording = device.encrypt(device.random_blocks(), KEY)
    states = aes.round_states(recording.plaintext, KEY)
    state = aes.HW[states[:, 1:] ^ states[:, :-1]].sum(-1)
    round_keys = aes.expand_key(KEY)
    key = aes.HW[round_keys[1:] ^ round_keys[:-1]].sum(-1)
    control = recording.registers[:, 2:].astype(int) - state - key
    assert (control == control[0]).all()
    assert control.min() > 0
    assert control.max() < 10


class Tape:
    """Remembers what the simulator was given in lane 0, and what lane 0 did."""

    def __init__(self, sim: GateSim):
        self.sim, self.inputs, self.steps, self.now = sim, [], [], {}
        self.clock, sim.clock = sim.clock, self.record

    def record(self, inputs):
        self.now |= inputs
        self.inputs.append({k: (v[:, 0] & np.uint64(1)).astype(int) for k, v in self.now.items()})
        activity = self.clock(inputs)
        self.steps.append(activity.steps[:, 0].astype(int))
        return activity


@pytest.mark.slow
@pytest.mark.skipif(not hdl.available("iverilog"), reason="Icarus Verilog is not installed")
@pytest.mark.parametrize("random_delays", [False, True])
@pytest.mark.parametrize("core", ["plain", "dom"])
def test_same_glitches_as_icarus(core, random_delays):
    """Both simulators have to count the same transitions in every step of every clock cycle."""
    device = Device(core, seed=5, words=1, random_delays=random_delays)
    tape = Tape(device.sim)
    zero = np.zeros((1, 1), np.uint64)
    idle = device._inputs(np.zeros((64, 16), np.uint8), np.zeros((64, 16), np.uint8))
    device.sim.clock(idle | {"rst": ~zero, "start": zero})  # both start from reset
    device.sim.clock({"rst": zero, "start": zero})
    device.encrypt(device.random_blocks(), KEY)  # S-box registers have no reset, one block gives both the same content
    warm_up = len(tape.steps)
    device.encrypt(device.random_blocks(), KEY)
    own = np.array(tape.steps)[warm_up:]
    other = hdl.replay(device.net, tape.inputs, device.sim.delays)[warm_up:]
    assert own.sum() > 10_000
    assert np.array_equal(other[:, : own.shape[1]], own)
    assert other[:, own.shape[1] :].sum() == 0
