"""Draws every picture of the README from real data: python tools/make_assets.py [name ...]

The curves of the long measurements come from docs/data/curves.npz (made by "aesleak report"). Everything else is
simulated here with fixed seeds and kept in build/, so a second run is fast.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools" / "style"), str(ROOT / "src")]

import film  # noqa: E402
import okna as o  # noqa: E402
from okna import BLACK, GOLD, GREEN, NAVY, SHADOW, WHITE, Box, Screen  # noqa: E402

from aesleak import attack, record  # noqa: E402
from aesleak.aes import expand_key  # noqa: E402
from aesleak.device import CORES, KEY, Device  # noqa: E402

OUT = ROOT / "docs" / "assets"
CACHE = ROOT / "build" / "assets"
K10 = expand_key(KEY)[10]
SIGMA = 2.0
SEED = 30
DIM = [(20, 92, 80), (24, 120, 92), (30, 150, 100)]


def cached(name: str, make: Callable[[], dict[str, np.ndarray]]) -> dict[str, np.ndarray]:
    path = CACHE / f"{name}.npz"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, **make())
    with np.load(path) as z:
        return {k: z[k] for k in z.files}


def attack_data() -> dict[str, np.ndarray]:
    """One attack on the unprotected core, stopped after more and more traces."""
    ts = record("plain", 1000, sigma=SIGMA, seed=SEED)
    grid = np.unique(
        np.r_[np.arange(20, 100, 8), np.arange(100, 300, 12), np.arange(300, 600, 20), 640, 700, 800, 1000]
    )
    run, start, corr, best, bits = attack.LastRoundAttack(attack.DISTANCE, ts.power.shape[1]), 0, [], [], []
    for n in grid:
        run.update(ts.ciphertext[start:n], ts.power[start:n])
        start = n
        c = run.correlation()
        score = c.max(-1)
        corr.append(c.astype(np.float32))
        best.append(score.argmax(1))
        bits.append(attack.remaining_bits(attack.ranks(score, KEY)))
    return {
        "grid": grid, "corr": np.array(corr), "best": np.array(best), "bits": np.array(bits),
        "power": ts.power[:200], "steps": np.array(ts.steps),
    }  # fmt: skip


def name_window(s: Screen, title: str, lines: list[str], facts: list[tuple[str, str]], status: list[str]) -> None:
    """The window with the name of the project, the same place and size in every repository."""
    c = s.window(8, 8, 286, 238, "aes128-power-attack", "key", menu=["File", "View", "Help"], status=status)
    s.text(c.x + 10, c.y + 4, title, "h1", NAVY)
    s.lines(c.x + 11, c.y + 50, lines, "lead", step=19)
    top = c.b - 20 * len(facts) - 2
    for i, (icon, text) in enumerate(facts):
        s.icon(icon, c.x + 11, top + i * 20, 16)
        s.text(c.x + 34, top + 2 + i * 20, text, "ui")


def scope_window(s: Screen, b: Box, power: np.ndarray, sweep: float, steps: int, active: bool, title: str) -> None:
    """Power traces on an oscilloscope. The beam writes the present trace, the older ones stay in dark green."""
    now, part = int(sweep), sweep % 1
    c = s.window(b.x, b.y, b.w, b.h, title, "scope", active, status=[f"trace {now + 1:03d}", "12 clock cycles"])
    g = Box(c.x + 1, c.y + 1, c.w - 2, c.h - 3)
    s.scope_grid(g, 12, 6)
    plot = Box(g.x + 3, g.y + 22, g.w - 6, g.h - 30)
    top = float(power.max())
    for j in range(max(0, now - 16), now):
        s.plot(plot, power[j], DIM[j % 3], 0, top)
    written = max(2, int(part * power.shape[1]))
    beam = Box(plot.x, plot.y, max(2, round((written - 1) / (power.shape[1] - 1) * (plot.w - 1)) + 1), plot.h)
    s.plot(beam, power[now, :written], GREEN, 0, top)
    y = plot.b - 1 - int(power[now, written - 1] / top * (plot.h - 1))
    s.d.rectangle([beam.r - 2, y - 1, beam.r, y + 1], fill=WHITE)
    x = plot.x + int(11 * steps / power.shape[1] * plot.w)
    for y in range(g.y + 16, g.b - 2, 4):
        s.d.line([(x, y), (x, y + 1)], fill=GOLD)
    s.text(g.r - 5, g.y + 4, "last round", "small", GOLD, anchor="ra")


def key_window(
    s: Screen,
    b: Box,
    n: int,
    best: np.ndarray,
    active: bool,
    columns: int = 4,
    title: str = "key.hex",
    icon: str = "key",
) -> None:
    """The 16 bytes of the last round key. A byte turns gold when the best guess is the right one."""
    right = best == K10
    c = s.window(b.x, b.y, b.w, b.h, title, icon, active)
    rows = 16 // columns
    cw, ch = (c.w - 4) / columns, (c.h - 48) // rows
    for q in range(16):
        left, end = c.x + 4 + round((q % columns) * cw), c.x + 4 + round((q % columns + 1) * cw)
        cell = Box(left, c.y + 4 + (q // columns) * ch, end - left - 4, ch - 4)
        s.sunken(cell, GOLD if right[q] else (232, 232, 232))
        font, ink = ("leadb", BLACK) if right[q] else ("lead", SHADOW)
        s.text(cell.x + cell.w // 2, cell.y + (cell.h - 15) // 2, f"{int(best[q]):02x}", font, ink, anchor="ma")
    s.text(c.x + 5, c.b - 40, f"{n:,} traces".replace(",", " "), "uib")
    s.text(c.r - 5, c.b - 40, f"{int(right.sum())} of 16 bytes", "ui", anchor="ra")
    s.progress(Box(c.x + 4, c.b - 23, c.w - 8, 20), right.sum() / 16)


def banner_data() -> dict[str, np.ndarray]:
    """The case of the first number in the README: no noise, only the last clock edge, 500 traces."""
    ts, grid = record("plain", 500, sigma=0, seed=SEED), np.arange(20, 501, 12)
    run, start, best = attack.LastRoundAttack(attack.DISTANCE), 0, []
    for n in grid:
        run.update(ts.ciphertext[start:n], ts.power[start:n, 11 * ts.steps])
        start = n
        best.append(run.correlation()[:, :, 0].argmax(1))
    return {"grid": grid, "best": np.array(best), "power": ts.power[:200], "steps": np.array(ts.steps)}


def banner() -> None:
    d = cached("banner", banner_data)
    base = Screen(840, 280)
    name_window(base, "AES key leak", ["A cipher chip gives away its", "key through its power use."],
                [("scope", "whole key from 500 simulated traces"), ("glitch", "a mask that glitches break"),
                 ("lock", "a mask with registers, every wire checked")], ["Verilog and Python", "2026"])  # fmt: skip
    frames, ms = [], []
    last = len(d["grid"]) - 1
    for i, k in enumerate([*range(last + 1), *[last] * 12]):
        s = base.copy()
        scope_window(s, Box(300, 8, 262, 238), d["power"], 16 + i * 0.55, int(d["steps"]), False, "power.scope")
        key_window(s, Box(568, 8, 264, 238), int(d["grid"][k]), d["best"][k], True)
        s.taskbar(
            [("key", "aes128-power-attack"), ("scope", "power.scope"), ("key", "key.hex")], "26.12.2026", active=2
        )
        frames.append(s)
        ms.append(125)
    print("banner", film.save_gif(frames, OUT / "banner.gif", ms, lossy=20))


def attack_gif() -> None:
    """Correlation of 256 guesses against time, the 16 key bytes and the key bits that are left."""
    d = cached("attack", attack_data)
    grid, corr, steps, p = d["grid"], d["corr"], int(d["steps"]), 0
    lo, hi = -0.3, 0.5
    base = Screen(840, 400)
    frames, ms = [], []
    for k in [*range(len(grid)), *[len(grid) - 1] * 14]:
        s, n, best = base.copy(), int(grid[k]), d["best"][k]
        verdict = "right" if best[p] == K10[p] else "wrong"
        if (best == K10).all():
            verdict = f"right. Master key: {KEY.hex()}"
        status = [f"{n} traces", f"best guess {int(best[p]):02x}", verdict]
        c = s.window(10, 10, 540, 354, f"byte {p}: 256 guesses, correlation with the power", "scope", status=status)
        g = Box(c.x + 1, c.y + 1, c.w - 2, c.h - 3)
        s.scope_grid(g, 12, 8)
        plot = Box(g.x + 30, g.y + 24, g.w - 40, g.h - 48)
        for v in (0.0, 0.2, 0.4):
            y = plot.b - 1 - int((v - lo) / (hi - lo) * (plot.h - 1))
            s.d.line([(plot.x, y), (plot.r, y)], fill=(38, 92, 100))
            s.text(plot.x - 4, y - 6, f"{v:.1f}", "small", (120, 170, 170), anchor="ra")
        for guess in range(256):
            if guess != K10[p]:
                s.plot(plot, corr[k, p, guess], DIM[guess % 3], lo, hi)
        s.plot(plot, corr[k, p, K10[p]], GOLD, lo, hi, width=2)
        for cycle in range(12):
            x = plot.x + int((cycle + 0.5) * steps / corr.shape[-1] * plot.w)
            s.text(
                x,
                g.b - 18,
                ["start", "load"][cycle] if cycle < 2 else str(cycle - 1),
                "small",
                (120, 170, 170),
                anchor="ma",
            )
        s.text(g.x + 34, g.y + 4, "gold: the right guess. Numbers below: AES rounds", "small", GOLD)
        key_window(s, Box(556, 10, 274, 190), n, best, False)
        c = s.window(556, 206, 274, 158, "bits_left.log", "chart", False)
        w = Box(c.x + 2, c.y + 2, c.w - 4, c.h - 4)
        s.sunken(w, WHITE)
        area = Box(w.x + 30, w.y + 8, w.w - 40, w.h - 28)
        for v in (0, 50, 100):
            y = area.b - 1 - int(v / 120 * (area.h - 1))
            s.d.line([(area.x, y), (area.r, y)], fill=(212, 212, 212))
            s.text(area.x - 4, y - 6, str(v), "small", BLACK, anchor="ra")
        xs = area.x + (np.log(grid / grid[0]) / np.log(grid[-1] / grid[0]) * (area.w - 1)).astype(int)
        ys = area.b - 1 - (d["bits"] / 120 * (area.h - 1)).astype(int)
        s.d.line(list(zip(xs[: k + 1].tolist(), ys[: k + 1].tolist(), strict=True)), fill=o.RED, width=2) if k else None
        s.d.rectangle([xs[k] - 2, ys[k] - 2, xs[k] + 2, ys[k] + 2], fill=o.RED, outline=BLACK)
        for v in (20, 100, 1000):
            x = area.x + int(np.log(v / grid[0]) / np.log(grid[-1] / grid[0]) * (area.w - 1))
            s.text(min(x, area.r - 8), area.b + 3, str(v), "small", BLACK, anchor="ma")
        s.text(area.r, area.y - 4, f"{d['bits'][k]:.0f} key bits left", "uib", BLACK, anchor="ra")
        s.taskbar([("scope", "correlation"), ("key", "key.hex"), ("chart", "bits_left.log")], "CPA", active=0)
        frames.append(s)
        ms.append(140)
    ms[-1] = 1500
    print("attack", film.save_gif(frames, OUT / "attack.gif", ms, lossy=30))


COLOUR = {"plain": "#d02020", "naive": "#c47622", "dom": "#008080"}  # one colour per core in every chart
TITLE = {"plain": "unprotected", "naive": "masked, no registers in the S-box", "dom": "masked, DOM"}


def curves() -> dict[str, np.ndarray]:
    with np.load(ROOT / "docs" / "data" / "curves.npz") as z:
        return {k: z[k] for k in z.files}


def tvla_chart() -> None:
    """Leakage test of the three cores side by side, glitches included."""
    from wykres import okno, plt

    d = curves()
    fig, axes = plt.subplots(1, 3, figsize=(9.6, 3.5), sharey=True)
    for ax, core in zip(axes, TITLE, strict=True):
        t = d[f"t_{core}_plaintext_glitch"]
        cycles = CORES[core].window
        x = np.arange(len(t)) / (len(t) / cycles) - 1
        ax.fill_between([x[0], x[-1]], -4.5, 4.5, color="#d9ead9", lw=0, zorder=0)
        ax.plot(x, t, color=COLOUR[core], lw=1.1)
        ax.set_yscale("symlog", linthresh=5, linscale=0.8)
        ax.set_yticks([-500, -50, -4.5, 0, 4.5, 50, 500], ["-500", "-50", "-4.5", "0", "4.5", "50", "500"])
        ax.set_ylim(-900, 20000)
        ax.set_xlim(x[0], x[-1])
        ax.set_title(TITLE[core])
        ax.set_xlabel("clock cycle")
        ax.text(
            0.98, 0.97, f"max |t| = {np.abs(t).max():.1f}", transform=ax.transAxes, ha="right", va="top", weight="bold"
        )
    axes[0].set_ylabel("Welch t, fixed against random")
    status = ["green band: no leak found, |t| below 4.5", "every step of every clock cycle, with glitches"]
    okno(fig, OUT / "tvla.png", "leakage test, 102 400 traces per core, no noise", "glitch", status=status)


def success_chart() -> None:
    """Success rate of CPA and DPA on the unprotected core for four noise levels."""
    from wykres import okno, plt

    d = curves()
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.4), sharey=True)
    shades = ["#f0a0a0", "#e06060", "#d02020", "#801010"]
    for ax, method, name in zip(axes, ("cpa", "dpa"), ("CPA, all 8 bits of a byte", "DPA, one bit"), strict=True):
        for i, sigma in enumerate((0, 2, 4, 8)):
            ax.plot(d["plain_grid"], 100 * d[f"plain_{method}_success"][:, i], "-o", ms=3.5, color=shades[i],
                    label=f"noise {sigma}")  # fmt: skip
        ax.axhline(90, color="#000000", lw=0.8)
        ax.set_xscale("log")
        ax.set_xlabel("traces")
        ax.set_title(name)
        ax.set_xlim(50, 20000)
        ax.set_xticks([100, 1000, 10000], ["100", "1000", "10 000"])
    axes[0].set_ylabel("whole key found, % of 100 sets")
    axes[0].text(55, 92, "90 %", fontsize=9)
    axes[0].legend(title="standard deviation", loc="center right")
    okno(fig, OUT / "success.png", "success rate on the unprotected core", "chart",
         status=["100 independent sets of traces per point", "all 16 key bytes have to be right"])  # fmt: skip


def profile_data() -> dict[str, np.ndarray]:
    """Average number of switching wires for every value of an S-box input, for both masked cores."""
    out = {}
    for core, seed in (("naive", 501), ("dom", 502)):
        device = Device(core, seed=seed)
        run = attack.InputProfile(device.core.window * device.steps)
        for rec in device.random_plaintexts(65536):
            run.update(rec.ciphertext, rec.glitch, KEY)
        best = int(run.correlation().argmax())
        out[core] = run.table()[:, best]
        out[f"{core}_error"] = np.sqrt((run.yy / run.n - (run.y / run.n) ** 2)[best] / run.count.mean())
    return out


def wire_data() -> dict[str, np.ndarray]:
    """Values of a few wires of one masked S-box during one clock cycle, step by step, for one encryption."""
    device = Device("naive", seed=77, words=1)
    sim, net = device.sim, device.net
    names = [str(p) for p in net.lut_path]
    wanted = [net.lut_out[i] for i, p in enumerate(names) if p.startswith("sbox[7].box.mul4")]
    history: list[np.ndarray] = []
    original = sim._evaluate

    def watch(changed, now, wheel):
        history.append((sim.value[wanted, 0] & np.uint64(1)).astype(np.uint8))
        original(changed, now, wheel)

    device.encrypt(device.random_blocks(), KEY)
    sim._evaluate = watch
    before = len(history)
    sim.clock(device._random_bits() | {"start": device._off})
    del before
    return {"wires": np.array(history).T}


def glitch_chart() -> None:
    """Left: what a glitch is. Right: why it matters, the average activity for every value of the secret byte."""
    from wykres import okno, plt

    d, w = cached("profile", profile_data), cached("wires", wire_data)["wires"]
    changes = np.abs(np.diff(w.astype(int), axis=1)).sum(1)
    pick = [int(np.flatnonzero(changes == n)[0]) for n in sorted(set(changes.tolist()), reverse=True)[:3]]
    pick.append(int(np.flatnonzero(changes == 1)[0]))
    fig, (left, right, last) = plt.subplots(1, 3, figsize=(9.6, 3.6), width_ratios=[1.15, 1, 1])
    for row, i in enumerate(pick):
        y = np.repeat(w[i], 2) * 0.62 + (len(pick) - 1 - row)
        x = np.repeat(np.arange(w.shape[1] + 1), 2)[1:-1]
        left.plot(x, y, color=COLOUR["naive"], lw=1.6, solid_joinstyle="miter")
        n = int(changes[i])
        left.text(w.shape[1] + 0.4, len(pick) - 1 - row + 0.3, f"{n} change" + "s" * (n != 1), va="center", fontsize=9)
    left.set_yticks([])
    left.grid(False)
    left.set_xlim(0, w.shape[1] + 5)
    left.set_xticks([0, 4, 8, 12])
    left.set_xlabel("LUT delays after the clock edge")
    left.set_title("four wires, one clock cycle")
    for ax, core, name in ((right, "naive", "no registers in the S-box"), (last, "dom", "DOM")):
        ax.plot(np.arange(256), d[core], ".", ms=4, color=COLOUR[core])
        ax.axhline(0, color="#000000", lw=0.8)
        ax.set_ylim(-14, 14)
        ax.set_xlabel("secret byte at the S-box input")
        ax.set_title(name)
        ax.set_xticks([0, 64, 128, 192, 255])
    right.set_ylabel("switching wires, average minus mean")
    last.tick_params(labelleft=False)
    okno(fig, OUT / "glitch.png", "why a correct mask leaks", "glitch",
         status=["65 536 encryptions per core", "a random mask, and still the average shows the byte"])  # fmt: skip


BLUE, RED_BOX, GRAY_BOX, PAPER = (22, 82, 206), (208, 32, 32), (200, 200, 200), (250, 250, 250)


def block(s: Screen, b: Box, fill, text: str, sub: str = "", ink=WHITE) -> None:
    """A labelled box of a diagram."""
    s.raised(b, fill)
    y = b.y + b.h // 2 - (14 if sub else 7)
    s.text(b.x + b.w // 2, y, text, "uib", ink, anchor="ma")
    if sub:
        s.text(b.x + b.w // 2, y + 15, sub, "small", ink, anchor="ma")


def arrow(s: Screen, points: list[tuple[int, int]], fill=BLACK) -> None:
    """A line with a head at its end. The last part has to be horizontal or vertical."""
    s.d.line(points, fill=fill, width=2)
    (x0, y0), (x, y) = points[-2:]
    dx, dy = int(np.sign(x - x0)), int(np.sign(y - y0))
    for k in range(6):
        if dx:
            s.d.line([(x - dx * k, y - k // 2 - 1), (x - dx * k, y + k // 2 + 1)], fill=fill)
        else:
            s.d.line([(x - k // 2 - 1, y - dy * k), (x + k // 2 + 1, y - dy * k)], fill=fill)


def xor(s: Screen, x: int, y: int) -> None:
    s.d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=WHITE, outline=BLACK, width=2)
    s.d.line([(x - 8, y), (x + 8, y)], fill=BLACK, width=2)
    s.d.line([(x, y - 8), (x, y + 8)], fill=BLACK, width=2)


def round_diagram() -> None:
    """One round of the masked core, and one DOM multiplier under a magnifying glass."""
    s = Screen(840, 520)
    status = ["blue: share a", "gold: share b", "state = a xor b, neither of them alone says anything"]
    c = s.window(10, 10, 820, 214, "aes128_masked.v: one round", "mask", status=status)
    s.rect(Box(c.x, c.y, c.w, c.h), PAPER)
    ya, yb = c.y + 52, c.y + 120
    for y, name, fill, ink in ((ya, "a", BLUE, WHITE), (yb, "b", GOLD, BLACK)):
        block(s, Box(c.x + 22, y - 20, 92, 40), fill, f"state {name}", "128-bit register", ink)
        arrow(s, [(c.x + 114, y), (c.x + 160, y)], fill)
        arrow(s, [(c.x + 330, y), (c.x + 376, y)], fill)
        block(s, Box(c.x + 378, y - 20, 150, 40), fill, "ShiftRows, MixColumns", f"share {name} alone", ink)
        arrow(s, [(c.x + 528, y), (c.x + 590, y)], fill)
        xor(s, c.x + 600, y)
        block(s, Box(c.x + 652, y - 20, 104, 40), fill, f"round key {name}", "masked as well", ink)
        arrow(s, [(c.x + 652, y), (c.x + 611, y)], fill)
    block(s, Box(c.x + 162, c.y + 28, 168, 116), RED_BOX, "16 masked S-boxes", "8 register stages")
    s.text(c.x + 246, c.y + 104, "the only place where", "small", WHITE, anchor="ma")
    s.text(c.x + 246, c.y + 117, "the shares meet", "small", WHITE, anchor="ma")
    arrow(s, [(c.x + 246, c.y + 6), (c.x + 246, c.y + 26)], SHADOW)
    s.text(c.x + 254, c.y + 4, "160 fresh random bits in every clock cycle, 32 of them for the key", "small", BLACK)
    s.d.line([(c.x + 600, ya - 10), (c.x + 600, c.y + 18), (c.x + 560, c.y + 18)], fill=BLUE, width=2)
    s.d.line([(c.x + 600, yb + 10), (c.x + 600, c.b - 8), (c.x + 68, c.b - 8)], fill=GOLD, width=2)
    arrow(s, [(c.x + 68, c.b - 8), (c.x + 68, yb + 21)], GOLD)
    s.d.line([(c.x + 560, c.y + 18), (c.x + 68, c.y + 18)], fill=BLUE, width=2)
    arrow(s, [(c.x + 68, c.y + 18), (c.x + 68, ya - 21)], BLUE)
    s.text(c.x + 616, c.b - 16, "back to the registers after 9 cycles", "small", BLACK)

    status = ["one of six in every S-box", "without the four registers the result is the same, but it leaks"]
    c = s.window(10, 230, 820, 252, "dom_mul.v: f * g in shares", "glitch", status=status)
    s.rect(Box(c.x, c.y, c.w, c.h), PAPER)
    for i, (text, fill, ink) in enumerate(
        (("fa * ga", BLUE, WHITE), ("fa * gb", RED_BOX, WHITE), ("fb * ga", RED_BOX, WHITE), ("fb * gb", GOLD, BLACK))
    ):
        mixed, note = i in (1, 2), ("only share a", "mixes the shares", "mixes the shares", "only share b")[i]
        y = c.y + 32 + i * 52
        line = BLUE if i < 2 else GOLD
        block(s, Box(c.x + 150, y - 17, 110, 34), fill, text, ink=ink)
        s.text(c.x + 140, y - 7, note, "small", BLACK, anchor="ra")
        if mixed:
            arrow(s, [(c.x + 260, y), (c.x + 316, y)], RED_BOX)
            xor(s, c.x + 326, y)
            arrow(s, [(c.x + 336, y), (c.x + 398, y)], line)
        else:
            arrow(s, [(c.x + 260, y), (c.x + 398, y)], line)
        block(s, Box(c.x + 400, y - 17, 84, 34), GRAY_BOX, "register", ink=BLACK)
    top, low = c.y + 32, c.y + 32 + 3 * 52
    s.d.line([(c.x + 326, top + 62), (c.x + 326, low - 62)], fill=SHADOW, width=2)
    s.text(c.x + 336, (top + low) // 2 - 7, "same fresh random z", "small", BLACK)
    for y0, y1, fill, name, ink in (
        (top, top + 52, BLUE, "q, share a", WHITE),
        (low - 52, low, GOLD, "q, share b", BLACK),
    ):
        mid = (y0 + y1) // 2
        s.d.line([(c.x + 484, y0), (c.x + 560, y0), (c.x + 560, mid - 10)], fill=fill, width=2)
        s.d.line([(c.x + 484, y1), (c.x + 560, y1), (c.x + 560, mid + 10)], fill=fill, width=2)
        xor(s, c.x + 560, mid)
        arrow(s, [(c.x + 570, mid), (c.x + 640, mid)], fill)
        block(s, Box(c.x + 642, mid - 17, 110, 34), fill, name, ink=ink)
    s.taskbar([("mask", "one round"), ("glitch", "dom_mul.v")], "91 cycles per block", active=1)
    s.save(OUT / "masked_round.png")


def graph_layout(net):
    """Places for the wires of an S-box: time from left to right, share a on top, share b below, mixed wires between.

    Returns x and y of every net, its share (1, -1 or 0 for both), what it is computed from, and its register stage.
    """
    from aesleak import domains

    carries = domains.flow(net)
    enable = {int(n): i for i, n in enumerate(net.ports_in["en"])}
    stage = {int(q): enable[int(ce)] for q, ce in zip(net.ff_q, net.ff_ce, strict=True)}
    level = net.arrival()
    users: dict[int, list[int]] = {}
    parents: dict[int, list[int]] = {}
    for out, pins, size in zip(net.lut_out.tolist(), net.lut_in.tolist(), net.lut_size.tolist(), strict=True):
        parents[out] = [p for p in pins[:size] if p > 1]
    for q, d in zip(net.ff_q.tolist(), net.ff_d.tolist(), strict=True):
        parents[q] = [d]
    for child, items in parents.items():
        for p in items:
            users.setdefault(p, []).append(child)
    lut = set(net.lut_out.tolist())

    def goal(n: int) -> int:
        """First register stage behind a LUT, 8 for the outputs."""
        found = [stage[u] if u in stage else goal(u) for u in users.get(n, [])]
        return min(found, default=8)

    x: dict[int, float] = {q: float(k) for q, k in stage.items()}
    for n in lut:
        x[n] = goal(n) - 1 + 0.28 * level[n] if stage else float(level[n])
    for port in ("xa", "xb"):
        for n in net.ports_in[port].tolist():
            x[n] = -1.0 if stage else 0.0
    share = {n: {1: 1, 2: -1, 3: 0}[int(carries[n])] for n in x}
    band = share
    y = {n: 0.62 * np.sign(band[n]) if band[n] else 0.0 for n in x}
    rng = np.random.default_rng(3)
    y = {n: v + rng.normal(0, 0.05) for n, v in y.items()}
    columns: dict[tuple[float, float], list[int]] = {}
    for n in x:
        columns.setdefault((round(x[n], 2), float(np.sign(band[n]))), []).append(n)
    for _ in range(60):  # move every node towards its neighbours, then spread the column evenly over its band
        want = {n: np.mean([y[m] for m in [*parents.get(n, []), *users.get(n, [])] if m in y] or [y[n]]) for n in x}
        for (_, side), nodes in columns.items():
            nodes.sort(key=lambda n: want[n])
            lo, hi = {1.0: (0.36, 1.0), -1.0: (-1.0, -0.36), 0.0: (-0.27, 0.27)}[side]
            room = np.linspace(lo, hi, len(nodes) + 2)[1:-1]
            y |= dict(zip(nodes, room, strict=True))
    return x, y, share, parents, stage


def netlist_graph() -> None:
    """The DOM S-box after synthesis: every LUT and flip-flop, coloured by the share it sees."""
    from wykres import okno, plt

    from aesleak import domains
    from aesleak.report import load_sbox

    net = load_sbox("sbox_dom")
    x, y, share, parents, stage = graph_layout(net)
    lut, random = set(net.lut_out.tolist()), set(net.ports_in["z"].tolist())
    colour = {1: "#1652ce", -1: "#f2b233", 0: "#d02020"}
    fig, ax = plt.subplots(figsize=(9.6, 5.2))
    s = np.linspace(0, 1, 16)
    bend = 3 * s**2 - 2 * s**3
    for n, items in parents.items():
        for p in items:
            if p in x and n in x:
                line, alpha = {1: ("#1652ce", 0.38), -1: ("#d99a1c", 0.5), 0: ("#d02020", 0.5)}[share[p]]
                ax.plot(
                    x[p] + (x[n] - x[p]) * s, y[p] + (y[n] - y[p]) * bend, color=line, lw=0.45, alpha=alpha, zorder=1
                )
    for n in lut:
        ax.plot(x[n], y[n], "s", ms=4.6, color=colour[share[n]], mec="#000000", mew=0.4, zorder=3)
        if any(p in random for p in parents[n]):
            ax.plot(x[n], y[n], "s", ms=1.8, color="#ffffff", zorder=4)
    for q in stage:
        ax.plot([x[q], x[q]], [y[q] - 0.012, y[q] + 0.012], color="#000000", lw=3.4, solid_capstyle="butt", zorder=3)
    for port, name in (("xa", "input, share a"), ("xb", "input, share b")):
        nodes = net.ports_in[port].tolist()
        dot = {"ms": 5, "color": colour[share[nodes[0]]], "mec": "#000000", "mew": 0.5}
        ax.plot([x[n] for n in nodes], [y[n] for n in nodes], "o", **dot)
        ax.text(-1, (1.07 if port == "xa" else -1.12), name, ha="center", fontsize=9)
    for k in range(8):
        ax.text(k, 1.07, f"stage {k + 1}", ha="center", fontsize=9)
    ax.text(8.0, 1.07, "output", ha="center", fontsize=9)
    ax.set_xlim(-1.5, 8.7)
    ax.set_ylim(-1.18, 1.16)
    ax.axis("off")
    counts = domains.summary(net)
    status = [
        f"blue: {counts['share_a']} LUTs see only share a",
        f"gold: {counts['share_b']} only share b",
        f"red: {counts['mixed_in_cross_terms']} mix them, white dot: with a fresh random bit",
        "black bars: flip-flops",
    ]
    okno(fig, OUT / "sbox_graph.png", "masked S-box after synthesis: 212 LUTs, 108 flip-flops", "net", status=status)


PICTURES = {
    "banner": banner,
    "attack": attack_gif,
    "tvla": tvla_chart,
    "success": success_chart,
    "glitch": glitch_chart,
    "masked_round": round_diagram,
    "sbox_graph": netlist_graph,
}

if __name__ == "__main__":
    for name in sys.argv[1:] or list(PICTURES):
        PICTURES[name]()
