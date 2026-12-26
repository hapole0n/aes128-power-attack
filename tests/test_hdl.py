"""The Verilog itself in Icarus Verilog, Verilator and Yosys. Skipped when a tool is missing."""

import hashlib

import numpy as np
import pytest

from aesleak import hdl, synth
from aesleak.device import CORES
from aesleak.report import load_sbox

icarus = pytest.mark.skipif(not hdl.available("iverilog"), reason="Icarus Verilog is not installed")
verilator = pytest.mark.skipif(not hdl.available("verilator"), reason="Verilator is not installed")
yosys = pytest.mark.skipif(not hdl.available("yosys"), reason="Yosys is not installed")

# header and first 200 blocks of raw.csv, the file that Vivado wrote on 2 December 2026
VIVADO_RAW = "072ad6088f008501e861097c6f16d8879a5a9e3a603454b26433b45c12a8e8fc"


@icarus
@pytest.mark.slow
@pytest.mark.parametrize(("core", "vectors"), [("plain", 286), ("naive", 12), ("dom", 60)])
def test_known_answers_in_icarus(core, vectors):
    assert f"{vectors} vectors, {CORES[core].cycles} cycles" in hdl.known_answers(core, "icarus", vectors)


@verilator
@pytest.mark.slow
@pytest.mark.parametrize("core", CORES)
def test_known_answers_in_verilator(core):
    assert f"286 vectors, {CORES[core].cycles} cycles" in hdl.known_answers(core, "verilator")


@icarus
def test_icarus_repeats_the_vivado_data(tmp_path):
    raw, _ = hdl.register_traces(tmp_path, 200, 1)
    assert hashlib.sha256(raw.read_bytes()).hexdigest() == VIVADO_RAW


@yosys
@pytest.mark.slow
def test_yosys_gives_the_stored_netlist():
    target = next(t for t in synth.TARGETS if t.name == "sbox_dom")
    new, stored = synth.synthesize(target), load_sbox("sbox_dom")
    assert new.area() == stored.area()
    assert np.array_equal(np.sort(new.lut_init), np.sort(stored.lut_init))
