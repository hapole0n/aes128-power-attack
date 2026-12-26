"""Gate-level netlist of a core: LUTs and flip-flops as numpy arrays.

Yosys writes the mapped design as JSON. This module keeps only what the simulator needs and stores it in a small
``.npz`` file, so nobody needs Yosys to repeat the attack.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, fields
from pathlib import Path

import numpy as np

ZERO, ONE = 0, 1  # the first two nets are the constants
MUX_INIT = 0xCA  # MUXF7 and MUXF8 written as a 3-input LUT: O = S ? I1 : I0

CELLS = """\
module lut #(parameter K = 6, D = 1, parameter [63:0] INIT = 0) (input wire [K-1:0] i, output reg o);
  always @(i) o <= #D INIT[i];
  initial #1 o = INIT[i];
endmodule
module ff #(parameter V = 0) (input wire c, ce, r, d, output reg q);
  initial q = 0;  // the FPGA starts like this
  always @(posedge c) if (r) q <= V; else if (ce) q <= d;
endmodule
"""


@dataclass(eq=False)
class Netlist:
    """A flat netlist. Every net has a number; nets 0 and 1 are the constants 0 and 1."""

    name: str
    n_nets: int
    ports_in: dict[str, np.ndarray]  # port name -> net numbers, bit 0 first
    ports_out: dict[str, np.ndarray]
    lut_in: np.ndarray  # [luts, 6], unused inputs point to net 0
    lut_init: np.ndarray  # [luts] truth table, bit i is the output for input value i
    lut_size: np.ndarray  # [luts] number of used inputs, 1 to 6
    lut_out: np.ndarray  # [luts]
    lut_mux: np.ndarray  # [luts] True for MUXF7 and MUXF8, which are not LUTs on the chip
    ff_d: np.ndarray
    ff_q: np.ndarray
    ff_ce: np.ndarray  # clock enable
    ff_r: np.ndarray  # synchronous reset or set
    ff_rval: np.ndarray  # value taken when ff_r = 1
    ff_name: np.ndarray  # register and bit in the Verilog source, for example "state[127]"
    lut_path: np.ndarray  # instance the LUT belongs to, for example "sbox[3].box.mul1.ab"
    source: str = ""  # fingerprint of the Verilog sources

    def __eq__(self, other: object) -> bool:
        """The same cells, connections and names in the same order. The fingerprint of the sources does not count."""
        if not isinstance(other, Netlist):
            return NotImplemented
        mine, theirs = self._arrays(), other._arrays()
        mine.pop("source"), theirs.pop("source")
        return mine.keys() == theirs.keys() and all(np.array_equal(v, theirs[k]) for k, v in mine.items())

    __hash__ = None

    def save(self, path: str | Path) -> None:
        np.savez_compressed(path, **self._arrays())

    def _arrays(self) -> dict:
        data = {f.name: getattr(self, f.name) for f in fields(self) if not f.name.startswith("ports_")}
        for kind in ("in", "out"):
            for port, nets in getattr(self, f"ports_{kind}").items():
                data[f"port_{kind}/{port}"] = nets
        return data

    @classmethod
    def load(cls, path: str | Path) -> Netlist:
        with np.load(path, allow_pickle=False) as z:
            data = {k: z[k] for k in z.files}
        ports: dict[str, dict[str, np.ndarray]] = {"in": {}, "out": {}}
        for key in [k for k in data if k.startswith("port_")]:
            kind, port = key.removeprefix("port_").split("/")
            ports[kind][port] = data.pop(key)
        data["name"], data["source"], data["n_nets"] = str(data["name"]), str(data["source"]), int(data["n_nets"])
        return cls(ports_in=ports["in"], ports_out=ports["out"], **data)

    def ff_index(self, register: str) -> np.ndarray:
        """Flip-flops of one register, bit 0 first."""
        bits = {}
        for i, name in enumerate(self.ff_name):
            m = re.fullmatch(re.escape(register) + r"(?:\[(\d+)\])?", str(name))
            if m:
                bits[int(m.group(1) or 0)] = i
        if not bits:
            raise KeyError(register)
        return np.array([bits[b] for b in sorted(bits)])

    def arrival(self, delays: np.ndarray | int = 1) -> np.ndarray:
        """Latest time at which every net can still change. With unit delays this is the logic depth in cells."""
        time = np.zeros(self.n_nets, int)
        for _ in range(len(self.lut_out) + 1):
            new = time[self.lut_in].max(1) + delays
            if (new == time[self.lut_out]).all():
                return time
            time[self.lut_out] = new
        raise ValueError("combinational loop")

    def area(self) -> dict[str, int]:
        """Resources on the chip."""
        return {
            "lut": int((~self.lut_mux).sum()),
            "ff": len(self.ff_q),
            "muxf": int(self.lut_mux.sum()),
            "levels": int(self.arrival().max()),
        }

    def to_verilog(self, delays: np.ndarray | None = None) -> str:
        """The same netlist as a simulation model for Icarus Verilog, with the delay of every LUT in time units.

        Used to check the simulator of this package against an independent one.
        """
        delays = np.ones(len(self.lut_out), int) if delays is None else delays

        def nets(numbers: np.ndarray) -> str:
            return "{" + ", ".join(f"n{n}" for n in reversed(numbers)) + "}"

        ports = [f"input wire [{len(v) - 1}:0] {k}" for k, v in self.ports_in.items()]
        ports += [f"output wire [{len(v) - 1}:0] {k}" for k, v in self.ports_out.items()]
        out = [
            "`timescale 1ns / 1ns",
            f"module netlist ({', '.join(ports)});",
            f"  wire {', '.join(f'n{n}' for n in range(self.n_nets))};",
            "  assign n0 = 0, n1 = 1;",
        ]
        out += [f"  assign {nets(v)} = {k};" for k, v in self.ports_in.items()]
        out += [f"  assign {k} = {nets(v)};" for k, v in self.ports_out.items()]
        for i, (pins, size, init) in enumerate(zip(self.lut_in, self.lut_size, self.lut_init, strict=True)):
            out.append(
                f"  lut #({size}, {delays[i]}, 64'h{int(init):x}) l{i} ({nets(pins[:size])}, n{self.lut_out[i]});"
            )
        for i in range(len(self.ff_q)):
            d, q, ce, r, v = self.ff_d[i], self.ff_q[i], self.ff_ce[i], self.ff_r[i], int(self.ff_rval[i])
            out.append(f"  ff #({v}) f{i} (clk[0], n{ce}, n{r}, n{d}, n{q});")
        out.append("endmodule")
        return "\n".join(out) + "\n" + CELLS


def _const(bit: int | str) -> int:
    return {"0": ZERO, "1": ONE, "x": ZERO, "z": ZERO}[bit] if isinstance(bit, str) else bit


def from_yosys(path: str | Path, top: str, name: str) -> Netlist:
    """Read ``write_json`` output of a flat design mapped to LUT1-LUT6, MUXF7, MUXF8, FDRE and FDSE."""
    module = json.loads(Path(path).read_text())["modules"][top]
    number: dict[int, int] = {ZERO: ZERO, ONE: ONE}

    def net(bit: int | str) -> int:
        bit = _const(bit) if isinstance(bit, str) else bit + 2  # shift real nets away from the constants
        return number.setdefault(bit, len(number))

    ports: dict[str, dict[str, np.ndarray]] = {"input": {}, "output": {}}
    for port, info in module["ports"].items():
        ports[info["direction"]][port] = np.array([net(b) for b in info["bits"]], np.int32)
    names: dict[int, str] = {}
    for wire, info in module["netnames"].items():
        if info.get("hide_name"):
            continue
        for i, bit in enumerate(info["bits"]):
            if not isinstance(bit, str):
                label = f"{wire}[{i}]" if len(info["bits"]) > 1 else wire
                old = names.get(net(bit))
                if old is None or (len(label), label) < (len(old), old):
                    names[net(bit)] = label
    luts, ffs = [], []
    for cell_name, cell in module["cells"].items():
        kind, pin = cell["type"], {k: net(v[0]) for k, v in cell["connections"].items()}
        if m := re.fullmatch(r"LUT([1-6])", kind):
            size = int(m.group(1))
            inputs = [pin[f"I{i}"] for i in range(size)]
            path_name = cell_name.removeprefix("$flatten").lstrip("\\").split(".$abc")[0]
            luts.append((inputs, int(cell["parameters"]["INIT"], 2), pin["O"], False, path_name))
        elif kind in ("MUXF7", "MUXF8"):
            luts.append(([pin["I0"], pin["I1"], pin["S"]], MUX_INIT, pin["O"], True, ""))
        elif kind in ("FDRE", "FDSE"):
            if any(int(v, 2) for k, v in cell["parameters"].items() if k.endswith("INVERTED")):
                raise ValueError(f"{cell_name}: inverted pins are not supported")
            ffs.append(
                (
                    pin["D"],
                    pin["Q"],
                    pin["CE"],
                    pin["R" if kind == "FDRE" else "S"],
                    kind == "FDSE",
                    names.get(pin["Q"], ""),
                )
            )
        else:
            raise ValueError(f"{cell_name}: unknown cell type {kind}")
    lut_in = np.zeros((len(luts), 6), np.int32)
    for i, lut in enumerate(luts):
        lut_in[i, : len(lut[0])] = lut[0]
    paths = [p if p and not p.startswith("$") else "" for p in (lut[4] for lut in luts)]
    d, q, ce, r, rval, ff_name = zip(*ffs, strict=True) if ffs else [()] * 6
    return Netlist(
        name=name,
        n_nets=len(number),
        ports_in=ports["input"],
        ports_out=ports["output"],
        lut_in=lut_in,
        lut_init=np.array([lut[1] for lut in luts], np.uint64),
        lut_size=np.array([len(lut[0]) for lut in luts], np.uint8),
        lut_out=np.array([lut[2] for lut in luts], np.int32),
        lut_mux=np.array([lut[3] for lut in luts], bool),
        ff_d=np.array(d, np.int32),
        ff_q=np.array(q, np.int32),
        ff_ce=np.array(ce, np.int32),
        ff_r=np.array(r, np.int32),
        ff_rval=np.array(rval, bool),
        ff_name=np.array(ff_name, str),
        lut_path=np.array(paths),
    )
