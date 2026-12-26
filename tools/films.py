"""Two films for the README, computed from the netlists: python tools/films.py [ripple] [race]

ripple  one masked S-box without registers and one with them, every switching wire, one LUT delay per frame
race    the same number of traces from all three cores, and what an attack makes of them
"""

from __future__ import annotations

import sys

import film
import numpy as np
from make_assets import BLACK, GOLD, K10, OUT, Box, Screen, cached, graph_layout, key_window
from okna import RED, WHITE

from aesleak import attack
from aesleak.device import KEY, Device
from aesleak.gatesim import ALL, GateSim, pack
from aesleak.report import load_sbox, measure_profile

SBOX = {"naive": "sbox_naive", "dom": "sbox_dom"}
PINK, SKY = (255, 120, 120), (120, 200, 255)
LIT = {1: (90, 150, 255), -1: GOLD, 0: (255, 70, 70)}
DARK = {1: (20, 56, 112), -1: (96, 74, 26), 0: (104, 26, 32)}


class SboxRun:
    """Computes one byte after the other on ``64 * words`` copies of a masked S-box, with new masks for every byte."""

    def __init__(self, name: str, seed: int, words: int):
        self.net, self.rng = load_sbox(name), np.random.default_rng(seed)
        self.sim = GateSim(self.net, words)
        self.cycles = 9 if len(self.net.ff_q) else 1
        self.snapshots: list[tuple[int, np.ndarray]] = []
        self.watch = False
        evaluate = self.sim._evaluate

        def spy(changed, now, wheel):
            if self.watch:
                self.snapshots.append((now, changed.copy()))
            evaluate(changed, now, wheel)

        self.sim._evaluate = spy
        self(self.rng.integers(0, 256, self.sim.lanes, np.uint8))

    def __call__(self, secret: np.ndarray) -> np.ndarray:
        """Switching wires of every copy, [steps, copies]."""
        mask = self.rng.integers(0, 256, (self.sim.lanes, 1), np.uint8)
        steps = []
        for cycle in range(self.cycles):
            enable = np.zeros((8, self.sim.words), np.uint64)
            enable[cycle : cycle + 1] = ALL
            inputs = {"en": enable, "z": self.rng.integers(0, 1 << 64, (18, self.sim.words), np.uint64)}
            if cycle == 0:
                inputs |= {"xa": pack(secret[:, None] ^ mask), "xb": pack(mask)}
            steps.append(self.sim.clock(inputs).steps)
        return np.concatenate(steps)


def averages(name: str) -> dict[str, np.ndarray]:
    """Mean number of switching wires per step for the two secret bytes that differ most."""
    run = SboxRun(name, 1, 256)
    total, count = 0, np.zeros(256)
    for _ in range(24):
        secret = run.rng.integers(0, 256, run.sim.lanes, np.uint8)
        member = np.eye(256)[secret]
        total, count = total + run(secret) @ member, count + member.sum(0)
    mean = total / count
    gap = np.abs(mean[:, :, None] - mean[:, None, :]).sum(0)
    pair = np.array(np.unravel_index(gap.argmax(), gap.shape))
    fresh = SboxRun(
        name, 2, 256
    )  # new masks for the picture, so the choice of the pair cannot make a difference look real
    lines = []
    for value in pair:
        rows = []
        for _ in range(8):
            fresh(fresh.rng.integers(0, 256, fresh.sim.lanes, np.uint8))  # any byte before it
            rows.append(fresh(np.full(fresh.sim.lanes, value, np.uint8)).mean(1))
        lines.append(np.mean(rows, 0))
    return {"pair": pair, "lines": np.array(lines), "copies": np.array(8 * fresh.sim.lanes)}


def switching(name: str, passes: int) -> list[list[np.ndarray]]:
    """Numbers of the nets that switch in every step of a few computations, read from copy 0."""
    run = SboxRun(name, 3, 1)
    out = []
    for _ in range(passes):
        secret = np.full(64, run.rng.integers(0, 256), np.uint8)
        mask, z = run.rng.integers(0, 256, (1, 1), np.uint8), run.rng.integers(0, 2, (run.cycles, 18, 1))
        for cycle in range(run.cycles):  # the same mask in all 64 copies, so a net switches in all of them or in none
            enable = np.zeros((8, 1), np.uint64)
            enable[cycle : cycle + 1] = ALL
            inputs = {"en": enable, "z": np.where(z[cycle], ALL, np.uint64(0))}
            if cycle == 0:
                inputs |= {"xa": pack(secret[:, None] ^ mask), "xb": pack(np.repeat(mask, 64, 0))}
            run.snapshots, run.watch = [], True
            run.sim.clock(inputs)
            run.watch = False
            found = dict(run.snapshots)
            out.append([np.flatnonzero(found.get(t, np.zeros(1, bool))) for t in range(run.sim.steps)])
    return out


def panel(
    s: Screen, b: Box, title: str, graph, glow: dict[int, float], data, upto: int, note: str, active: bool
) -> None:
    x, y, share, parents, _ = graph
    c = s.window(b.x, b.y, b.w, b.h, title, "glitch", active, status=[note])
    g = Box(c.x + 1, c.y + 1, c.w - 2, 196)
    s.rect(g, (6, 24, 32))
    xs = np.array(list(x.values()))
    lo, hi = xs.min(), xs.max()

    def at(n: int) -> tuple[int, int]:
        return g.x + 10 + round((x[n] - lo) / (hi - lo) * (g.w - 22)), g.y + g.h // 2 - round(y[n] * (g.h // 2 - 8))

    for lit in (False, True):
        for n, items in parents.items():
            for p in items:
                if p in x and n in x and (glow.get(p, 0) > 0.5) == lit:
                    s.d.line([at(p), at(n)], fill=tuple(v * 2 // 3 for v in LIT[share[p]]) if lit else (12, 40, 50))
    for n in x:
        (px, py), power = at(n), glow.get(n, 0)
        size = 2 if power > 0.5 else 1
        fill = WHITE if power > 0.9 else LIT[share[n]] if power > 0.2 else DARK[share[n]]
        s.d.rectangle([px - size, py - size, px + size, py + size], fill=fill)
    w = Box(c.x + 1, g.b + 3, c.w - 2, c.b - g.b - 4)
    s.scope_grid(w, 10, 4)
    top = max(float(d["lines"].max()) for d in data.values()) * 1.1
    lines = data["now"]["lines"]
    plot = Box(w.x + 6, w.y + 18, w.w - 12, w.h - 24)
    for line, colour in zip(lines, (PINK, SKY), strict=True):
        if upto > 0:
            part = Box(plot.x, plot.y, max(2, round(upto / (lines.shape[1] - 1) * (plot.w - 1)) + 1), plot.h)
            s.plot(part, line[: upto + 1], colour, 0, top, width=2 if colour is PINK else 1)
    a, second = data["now"]["pair"]
    at_x = w.x + 6
    for text, font, colour in (
        ("average over all masks, secret byte", "small", WHITE),
        (f"{a:02x}", "uib", PINK),
        ("and", "small", WHITE),
        (f"{second:02x}", "uib", SKY),
    ):
        s.text(at_x, w.y + 3, text, font, colour)
        at_x += s.width(text, font) + 6


def ripple() -> None:
    data = {k: cached(f"ripple_{k}", lambda k=k: averages(SBOX[k])) for k in SBOX}
    for k, d in data.items():
        print(
            k,
            "bytes",
            [f"{v:02x}" for v in d["pair"]],
            "largest gap",
            np.abs(np.diff(d["lines"], axis=0)).max().round(2),
        )
    graphs = {k: graph_layout(load_sbox(v)) for k, v in SBOX.items()}
    naive, dom = switching(SBOX["naive"], 2), switching(SBOX["dom"], 1)
    pause = [None] * 4
    left = [(t, nets) for one in naive for t, nets in [*enumerate(one), *[(len(one) - 1, None) for _ in pause]]]
    right = [nets for cycle in dom for nets in cycle]
    n = max(len(left), len(right)) + 4
    left += [left[-1]] * (n - len(left))
    right = [*enumerate(right), *[(len(right) - 1, None)] * (n - len(right))]
    glow: dict[str, dict[int, float]] = {"naive": {}, "dom": {}}
    count, frames = {"naive": 0, "dom": 0}, []
    for i in range(n):
        s = Screen(840, 400)
        for k, (t, nets), px in (("naive", left[i], 8), ("dom", right[i], 424)):
            glow[k] = {net: p * 0.45 for net, p in glow[k].items() if p > 0.1}
            if t == 0 and nets is not None:
                count[k] = 0
            for net in nets if nets is not None else []:
                if net in graphs[k][0]:
                    glow[k][int(net)] = 1.0
                    count[k] += 1
            steps = data[k]["lines"].shape[1]
            if k == "naive":
                title, note = (
                    "mask without registers",
                    f"1 clock cycle, LUT delay {t} of {steps - 1}, {count[k]} changes",
                )
                upto = t if i < len(naive[0]) else steps - 1
            else:
                title, upto = "mask with registers (DOM)", t
                note = f"clock cycle {t // (steps // 9) + 1} of 9, {count[k]} changes"
            panel(
                s, Box(px, 8, 408, 358), title, graphs[k], glow[k], {"now": data[k], **data}, upto, note, k == "naive"
            )
        s.taskbar([("glitch", "no registers"), ("glitch", "DOM")], "one S-box", active=0)
        frames.append(s)
    print("ripple", film.save_gif(frames, OUT / "ripple.gif", [170] * (n - 1) + [2200], lossy=20))


RACE = {"plain": "unprotected", "naive": "mask, no registers", "dom": "mask, DOM"}


def race_data(core: str) -> dict[str, np.ndarray]:
    """Best guess for all 16 bytes after more and more traces without noise, with the attack that fits the core."""
    grid = np.unique(np.geomspace(32, 65536, 56).round().astype(int))
    grid = grid[grid <= (4096 if core == "plain" else 65536)]
    device = Device(core, seed=601)
    if core == "plain":
        table, sample = attack.DISTANCE, None
    else:  # power of every value of an S-box input, learned on a chip with another key
        profile = measure_profile(Device(core, seed=602), 65536)
        sample = int(profile.correlation().argmax())
        table = attack.by_value(profile.table()[:, sample])
    run, best, bits, left = attack.LastRoundAttack(table), [], [], list(grid)
    for rec in device.random_plaintexts(int(grid[-1])):
        power, start = rec.registers[:, -1] if sample is None else rec.glitch[:, sample], 0
        while start < device.lanes:
            stop = min(device.lanes, start + (int(left[0]) - run.n if left else device.lanes))
            run.update(rec.ciphertext[start:stop], power[start:stop])
            start = stop
            if left and run.n == left[0]:
                scores = run.correlation()[:, :, 0]
                best.append(scores.argmax(1))
                bits.append(attack.remaining_bits(attack.ranks(scores, KEY)))
                left.pop(0)
    return {"grid": grid, "best": np.array(best), "bits": np.array(bits)}


def race() -> None:
    data = {k: cached(f"race_{k}", lambda k=k: race_data(k)) for k in RACE}
    grid = data["dom"]["grid"]
    colour = {"plain": RED, "naive": (196, 118, 34), "dom": (0, 128, 128)}
    done = {}
    for k, d in data.items():
        right = (d["best"] == K10).all(1)
        done[k] = next((i for i in range(len(right)) if right[i:].all()), None)
        print(k, "whole key from", d["grid"][done[k]] if done[k] is not None else None, "traces, at the end",
              int((d["best"][-1] == K10).sum()), "bytes")  # fmt: skip
    frames = []
    for i in range(len(grid)):
        s = Screen(840, 400)
        for col, (k, title) in enumerate(RACE.items()):
            d, px = data[k], 8 + col * 276
            j = min(i, len(d["grid"]) - 1 if done[k] is None else done[k])
            busy, icon = done[k] is None or i < done[k], "key" if k == "plain" else "mask"
            key_window(s, Box(px, 8, 270, 206), int(d["grid"][j]), d["best"][j], busy, title=title, icon=icon)
            c = s.window(px, 220, 270, 146, "bits left to guess", "chart", False)
            w = Box(c.x + 1, c.y + 1, c.w - 2, c.h - 2)
            s.sunken(w, WHITE)
            area = Box(w.x + 30, w.y + 10, w.w - 42, w.h - 30)
            for v in (0, 50, 100):
                y = area.b - 1 - int(v / 120 * (area.h - 1))
                s.d.line([(area.x, y), (area.r, y)], fill=(212, 212, 212))
                s.text(area.x - 4, y - 6, str(v), "small", BLACK, anchor="ra")
            span = np.log(grid[-1] / grid[0])
            for v, name in ((100, "100"), (1000, "1000"), (10000, "10 000")):
                s.text(area.x + int(np.log(v / grid[0]) / span * area.w), area.b + 4, name, "small", BLACK, anchor="ma")
            xs = area.x + (np.log(d["grid"][: j + 1] / grid[0]) / span * (area.w - 1)).astype(int)
            ys = area.b - 1 - (d["bits"][: j + 1] / 120 * (area.h - 1)).astype(int)
            if j:
                s.d.line(list(zip(xs.tolist(), ys.tolist(), strict=True)), fill=colour[k], width=2)
            s.d.rectangle([xs[-1] - 2, ys[-1] - 2, xs[-1] + 2, ys[-1] + 2], fill=colour[k], outline=BLACK)
        found = sum(v is not None and i >= v for v in done.values())
        clock = f"{int(grid[i]):,} traces".replace(",", " ")
        s.taskbar([("key", "unprotected"), ("mask", "no registers"), ("mask", "DOM")], clock, active=found)
        frames.append(s)
    print("race", film.save_gif(frames, OUT / "race.gif", [190] * (len(frames) - 1) + [2600], lossy=20))


FILMS = {"ripple": ripple, "race": race}

if __name__ == "__main__":
    for name in sys.argv[1:] or list(FILMS):
        FILMS[name]()
