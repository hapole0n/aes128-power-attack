"""Power analysis of an AES-128 core in Verilog: traces from the gate-level netlist, attacks, leakage tests, masking."""

from .attack import LastRoundAttack, best_key
from .device import CORES, KEY, MODELS, Device
from .traces import TraceSet, record

__version__ = "1.0.0"
__all__ = ["CORES", "KEY", "MODELS", "Device", "LastRoundAttack", "TraceSet", "best_key", "record"]
