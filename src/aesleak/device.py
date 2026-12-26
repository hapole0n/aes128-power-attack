"""The chip under test: thousands of simulated copies of one AES core, with a power meter on every one of them."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from importlib.resources import files

import numpy as np

from .gatesim import ALL, GateSim, pack, unpack
from .netlist import Netlist

KEY = bytes.fromhex("0f1571c947d9e8590cb7add6af7f6798")  # the key of the first version, so results can be compared
FIXED_BLOCK = bytes.fromhex("da39a3ee5e6b4b0d3255bfef95601890")
MODELS = ("registers", "settled", "glitch")


@dataclass(frozen=True)
class Core:
    """One of the three AES cores."""

    name: str
    title: str
    top: str
    parameters: str  # Verilog parameters of the top module
    cycles: int  # clock cycles from start to done
    random_bits: int  # fresh random bits per clock cycle
    mapping: str  # option of synth_xilinx that gives the smaller result for this core

    @property
    def masked(self) -> bool:
        return self.random_bits > 0

    @property
    def window(self) -> int:
        """Recorded clock cycles per encryption: the cycle that shows start, and everything up to done."""
        return self.cycles + 1

    def netlist(self) -> Netlist:
        with files("aesleak").joinpath("netlists", f"{self.name}.npz").open("rb") as f:
            return Netlist.load(f)


CORES = {
    c.name: c
    for c in (
        Core("plain", "unprotected", "aes128", "", 11, 0, ""),
        Core("naive", "masked, no registers in the S-box", "aes128_masked", "-chparam REG 0", 11, 360, "-nowidelut"),
        Core("dom", "masked, DOM", "aes128_masked", "-chparam REG 1", 91, 160, "-nowidelut"),
    )
}

# A DOM core that passes the statistical test although its S-box is wrong, see rtl/first_try
FIRST_TRY = Core("first_try", "masked, first DOM version", "aes128_masked_first", "", 81, 160, "-nowidelut")


@dataclass
class Recording:
    """What one batch of encryptions gives: ciphertexts and three kinds of power traces."""

    plaintext: np.ndarray  # [n, 16]
    ciphertext: np.ndarray  # [n, 16]
    registers: np.ndarray  # [n, cycles] only flip-flops, one sample per clock cycle
    settled: np.ndarray  # [n, cycles] all wires, final value of every cycle against the previous one
    glitch: np.ndarray  # [n, cycles * steps] all transitions, one sample per LUT delay

    def power(self, model: str) -> np.ndarray:
        if model not in MODELS:
            raise ValueError(f"unknown power model {model!r}, choose from {', '.join(MODELS)}")
        return getattr(self, model)


class Device:
    """``64 * words`` chips that encrypt side by side. Every call continues where the last one stopped.

    Masks and random bits come from ``seed``. With ``random_delays`` every LUT gets its own delay of 1 to 3 steps.
    """

    def __init__(
        self,
        core: str | Core,
        seed: int = 0,
        words: int = 64,
        random_delays: bool = False,
        netlist: Netlist | None = None,
    ):
        self.core = CORES[core] if isinstance(core, str) else core
        self.rng = np.random.default_rng(seed)
        self.net = netlist or self.core.netlist()
        delays = self.rng.integers(1, 4, len(self.net.lut_out)) if random_delays else None
        self.sim = GateSim(self.net, words, delays)
        self.lanes, self.steps = self.sim.lanes, self.sim.steps
        self._on, self._off = np.full((1, words), ALL), np.zeros((1, words), np.uint64)
        idle = self._inputs(np.zeros((self.lanes, 16), np.uint8), np.zeros((self.lanes, 16), np.uint8))
        for rst in (self._on, self._on, self._off):
            self.sim.clock(idle | {"rst": rst, "start": self._off})
        self.encrypt(self.random_blocks(), KEY)  # the first block meets empty registers, nobody records it

    def random_blocks(self, *shape: int) -> np.ndarray:
        shape = shape or (self.lanes,)
        return np.frombuffer(self.rng.bytes(16 * int(np.prod(shape))), np.uint8).reshape(*shape, 16)

    def _random_bits(self) -> dict[str, np.ndarray]:
        """New random bits for the masked multipliers. They change in every clock cycle."""
        if not self.core.masked:
            return {}
        shape = (self.core.random_bits, self.sim.words)
        return {"rnd": np.frombuffer(self.rng.bytes(8 * int(np.prod(shape))), np.uint64).reshape(shape)}

    def _inputs(self, plaintext: np.ndarray, key: np.ndarray) -> dict[str, np.ndarray]:
        if not self.core.masked:
            return {"data_in": pack(plaintext), "key": pack(key)}
        mask_d, mask_k = self.random_blocks(2, self.lanes)
        return {
            "data_in_a": pack(plaintext ^ mask_d),
            "data_in_b": pack(mask_d),
            "key_a": pack(key ^ mask_k),
            "key_b": pack(mask_k),
        } | self._random_bits()

    def encrypt(self, plaintext: np.ndarray, key: bytes | np.ndarray) -> Recording:
        """One block per lane. ``key`` is one key for all lanes or an array [lanes, 16]."""
        key = np.frombuffer(key, np.uint8) if isinstance(key, bytes) else np.asarray(key, np.uint8)
        key = np.broadcast_to(key, (self.lanes, 16))
        cycles = [self.sim.clock(self._inputs(plaintext, key) | {"rst": self._off, "start": self._on})]
        for _ in range(self.core.window - 1):
            cycles.append(self.sim.clock(self._random_bits() | {"start": self._off}))
        if not (self.sim.read("done") == ALL).all():
            raise RuntimeError(f"{self.core.name}: done is missing after {self.core.cycles} cycles")
        if self.core.masked:
            out = self.sim.read("data_out_a") ^ self.sim.read("data_out_b")
        else:
            out = self.sim.read("data_out")
        return Recording(
            np.asarray(plaintext),
            unpack(out),
            np.stack([c.registers for c in cycles], 1),
            np.stack([c.settled for c in cycles], 1),
            np.concatenate([c.steps for c in cycles]).T,
        )

    def random_plaintexts(self, traces: int, key: bytes = KEY) -> Iterator[Recording]:
        """Batches of encryptions of random blocks, at least ``traces`` in total."""
        for _ in range(-(-traces // self.lanes)):
            yield self.encrypt(self.random_blocks(), key)


def add_noise(power: np.ndarray, sigma: float, rng: np.random.Generator) -> np.ndarray:
    """Measurement noise: normal, with standard deviation ``sigma`` in switching wires."""
    power = power.astype(np.float32)
    if sigma:
        power += rng.normal(0, sigma, power.shape).astype(np.float32)
    return power
