"""Synthesis with Yosys for Xilinx 7 series. Makes the netlists in ``src/aesleak/netlists``."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .device import CORES, FIRST_TRY
from .netlist import Netlist, from_yosys

ROOT = Path(__file__).resolve().parents[2]
RTL = (
    "aes_sbox.v",
    "aes128.v",
    "share_reg.v",
    "gf_term.v",
    "dom_mul.v",
    "masked_sbox.v",
    "aes128_masked.v",
    "first_try/masked_sbox_first.v",
)
HEADERS = ("aes_func.vh", "gf_tower.vh")


@dataclass(frozen=True)
class Target:
    """One netlist to make."""

    name: str
    top: str
    parameters: str
    mapping: str
    extra: tuple[str, ...] = ()  # files that only this target needs

    @property
    def files(self) -> tuple[str, ...]:
        """Yosys gives a slightly different result when it reads other files as well, so the list is fixed."""
        return RTL + self.extra

    def digest(self, root: Path = ROOT) -> str:
        """Fingerprint of the Verilog behind this target. A test compares it with the one stored in the netlist."""
        h = hashlib.sha256()
        for name in self.files + HEADERS:
            h.update((root / "rtl" / name).read_text(encoding="utf-8").replace("\r\n", "\n").encode())
        return h.hexdigest()[:16]


TARGETS = [Target(c.name, c.top, c.parameters, c.mapping) for c in CORES.values()] + [
    Target("sbox_naive", "masked_sbox", "-chparam REG 0", "-nowidelut"),
    Target("sbox_dom", "masked_sbox", "-chparam REG 1", "-nowidelut"),
    Target("sbox_first", "masked_sbox_first", "", "-nowidelut"),
    Target(FIRST_TRY.name, FIRST_TRY.top, "", FIRST_TRY.mapping, ("first_try/aes128_masked_first.v",)),
]


def script(target: Target, out: Path) -> str:
    """Yosys commands for one target.

    ``proc -norom`` keeps the S-box table in LUTs: as a ROM it gets its own copy of the address registers, and copies
    of the state register would change the power. The multiplier terms are mapped one by one (``keep_hierarchy`` in the
    Verilog) and only the finished netlist is flattened.
    """
    return "; ".join(
        [
            "read_verilog -Irtl " + " ".join(f"rtl/{name}" for name in target.files),
            f"hierarchy -check -top {target.top} {target.parameters}",
            "proc -norom",
            "synth_xilinx -family xc7 -flatten -noiopad -noclkbuf -nobram -nolutram -nosrl -nodsp -nocarry "
            + target.mapping,
            "setattr -mod -unset keep_hierarchy *",
            "flatten",
            "opt_clean -purge",
            f"write_json {out}",
        ]
    )


def synthesize(target: Target, root: Path = ROOT) -> Netlist:
    """Run Yosys on the Verilog sources in ``root/rtl``."""
    if not shutil.which("yosys"):
        raise RuntimeError("yosys is not installed (Ubuntu: apt install yosys)")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "netlist.json"
        subprocess.run(["yosys", "-q", "-p", script(target, out)], cwd=root, check=True)
        netlist = from_yosys(out, target.top, target.name)
    netlist.source = target.digest(root)
    return netlist
