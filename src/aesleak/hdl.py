"""Runs the Verilog in Icarus Verilog and Verilator."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from .device import CORES
from .gatesim import pack
from .netlist import Netlist
from .synth import ROOT, RTL
from .vcd import toggles

SOURCES = [f"rtl/{name}" for name in RTL if "/" not in name]
PERIOD = 100  # time units per clock cycle in the replay, longer than any path


def available(tool: str) -> bool:
    return shutil.which(tool) is not None


def _run(command: list[str], cwd: Path) -> str:
    done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)
    if done.returncode:
        raise RuntimeError(f"{command[0]} failed:\n{done.stdout[-2000:]}{done.stderr[-2000:]}")
    return done.stdout


def known_answers(core: str, tool: str, vectors: int = 286, root: Path = ROOT) -> str:
    """Known answer test of one core, ``tool`` is ``icarus`` or ``verilator``. Returns the verdict of the testbench."""
    files = [*SOURCES, "sim/aes_any.v", "sim/tb_kat.v"]
    parameters = {"CORE": list(CORES).index(core), "N": vectors}
    with tempfile.TemporaryDirectory() as tmp:
        if tool == "icarus":
            binary = [str(Path(tmp) / "kat.vvp")]
            options = [f"-Ptb_kat.{k}={v}" for k, v in parameters.items()]
            _run(["iverilog", "-g2009", "-Irtl", *options, "-s", "tb_kat", "-o", binary[0], *files], root)
            binary = ["vvp", "-n", *binary]
        else:
            options = [f"-G{k}={v}" for k, v in parameters.items()]
            _run(
                [
                    "verilator",
                    "--binary",
                    "--timing",
                    "-j",
                    "2",
                    "-Wno-fatal",
                    "-Wno-lint",
                    "-Wno-style",
                    "-CFLAGS",
                    "-O0",
                    "--timescale",
                    "1ns/1ps",
                    "-Irtl",
                    *options,
                    "--top-module",
                    "tb_kat",
                    "--Mdir",
                    tmp,
                    "-o",
                    "kat",
                    *files,
                ],
                root,
            )
            binary = [str(Path(tmp) / "kat")]
        lines = [line for line in _run(binary, root).splitlines() if "KAT" in line or "FAIL" in line]
    if not lines or not lines[-1].startswith("KAT OK"):
        raise RuntimeError("\n".join(lines) or "the testbench said nothing")
    return lines[-1]


def register_traces(
    directory: Path, random_blocks: int = 5000, fixed_blocks: int = 2000, root: Path = ROOT
) -> tuple[Path, Path]:
    """Record the state register of the unprotected core with Icarus, in the file format of the first version."""
    binary = directory / "traces.vvp"
    _run(
        [
            "iverilog",
            "-g2009",
            "-Irtl",
            f"-Ptb_traces.N_RAND={random_blocks}",
            f"-Ptb_traces.N_FIX={fixed_blocks}",
            "-s",
            "tb_traces",
            "-o",
            str(binary),
            "rtl/aes_sbox.v",
            "rtl/aes128.v",
            "sim/tb_traces.v",
        ],
        root,
    )
    _run(["vvp", "-n", str(binary)], directory)
    return directory / "raw.csv", directory / "fixed.csv"


def replay(netlist: Netlist, inputs: list[dict[str, np.ndarray]], delays: np.ndarray | None = None) -> np.ndarray:
    """Switching wires of a netlist in Icarus Verilog, [cycles, PERIOD]. ``inputs``: port bits of every cycle."""
    names = [p for p in netlist.ports_in if p != "clk"]
    widths = [len(netlist.ports_in[p]) for p in names]
    lines = ["".join(str(int(b)) for p in names for b in cycle[p][::-1]) for cycle in inputs]
    ports = ", ".join(f".{p}({p})" for p in [*netlist.ports_in, *netlist.ports_out])
    total = sum(widths)
    bench = f"""`timescale 1ns / 1ns
module bench;
  reg clk = 0;
  reg [{total - 1}:0] rom [0:{len(lines) - 1}];
  reg [{total - 1}:0] now = 0;
  integer c;
  {" ".join(f"wire [{w - 1}:0] {p};" for p, w in zip(names, widths, strict=True))}
  {" ".join(f"wire [{len(v) - 1}:0] {p};" for p, v in netlist.ports_out.items())}
  assign {{{", ".join(names)}}} = now;
  netlist dut ({ports});
  initial begin
    $readmemb("inputs.txt", rom);
    $dumpfile("waves.vcd");
    $dumpvars(0, dut);
    #{PERIOD};
    for (c = 0; c < {len(lines)}; c = c + 1) begin
      clk = 1;
      now <= rom[c];
      #{PERIOD // 2} clk = 0;
      #{PERIOD // 2};
    end
    $finish;
  end
endmodule
"""
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        (directory / "dut.v").write_text(netlist.to_verilog(delays) + bench)
        (directory / "inputs.txt").write_text("\n".join(lines) + "\n")
        _run(["iverilog", "-g2009", "-s", "bench", "-o", "bench.vvp", "dut.v"], directory)
        _run(["vvp", "-n", "bench.vvp"], directory)
        counts = toggles(directory / "waves.vcd", lambda name: name.endswith((".o", ".q")))
    result = np.zeros((len(lines), PERIOD), int)
    for time, n in counts.items():
        cycle, step = divmod(time - PERIOD, PERIOD)
        if cycle >= 0:
            result[cycle, step] += n
    return result


def block_bits(block: bytes) -> np.ndarray:
    """A 16-byte block as port bits 0 and 1 for :func:`replay`, bit 0 first."""
    return (pack(np.repeat(np.frombuffer(block, np.uint8)[None], 64, 0))[:, 0] & np.uint64(1)).astype(int)
