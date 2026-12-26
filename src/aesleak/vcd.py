"""Toggle counter for VCD files, the waveform format of every Verilog simulator.

An independent way to the same power model: simulate with Icarus Verilog, dump the waves, count the changes.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from pathlib import Path


def toggles(path: str | Path, wanted: Callable[[str], bool] = lambda name: True) -> Counter[int]:
    """Switched bits at every time stamp. ``wanted`` gets the full name of a signal, for example ``tb.dut.state``.

    Only changes between 0 and 1 count, so the start from unknown values adds nothing.
    """
    scope: list[str] = []
    last: dict[str, str] = {}
    width: dict[str, int] = {}
    counts: Counter[int] = Counter()
    now = 0
    with open(path, encoding="ascii") as f:
        for line in f:
            word = line.split()
            if not word:
                continue
            if word[0] == "$scope":
                scope.append(word[2])
            elif word[0] == "$upscope":
                scope.pop()
            elif word[0] == "$var":
                if wanted(".".join([*scope, word[4]])):
                    width[word[3]] = int(word[2])
            elif word[0][0] == "#":
                now = int(word[0][1:])
            elif word[0][0] in "01xzbBXZ":
                vector = word[0][0] in "bB"
                code = word[1] if vector else word[0][1:]
                if code not in width:
                    continue
                bits = word[0][1:] if vector else word[0][0]
                bits = bits.lower().rjust(width[code], "0" if bits[0] in "01" else bits[0].lower())
                if code in last:
                    counts[now] += sum({a, b} == {"0", "1"} for a, b in zip(last[code], bits, strict=True))
                last[code] = bits
    return counts
