"""Wykresy do raportu (docs/img/*.png) i success rate CPA vs DPA (docs/img/wyniki.json)."""
import json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from aes import HW
from attack import K10, SAMPLE, cpa_scores, load, predict_bit, predict_hd
from leakage import SIGMAS
from tvla import IMG

BYTE = 0                      # bajt klucza na wykresach (a), (b), (d)
SIGMA_SHOW = 2
SR_GRID = np.array([25, 50, 100, 150, 200, 300, 400, 500, 750, 1000, 1500, 2000, 3000, 4000, 5000])
SR_REPS = 20                  # losowych permutacji sladow na punkt
SEED = 7
plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False})


def cum_at(x, grid):
    """Sumy x[:n] dla kazdego n z siatki (x: [N, ...])."""
    return np.cumsum(np.add.reduceat(x, np.r_[0, grid[:-1]], axis=0), axis=0)


def success_rate(ct, ys, grid=SR_GRID, reps=SR_REPS):
    """Odsetek prob, w ktorych odzyskano wszystkie 16 bajtow k10, dla kazdej sigmy, metody i n."""
    rng = np.random.default_rng(SEED)
    n = grid[:, None].astype(np.float64)
    hits = {(s, m): np.zeros(len(grid)) for s in ys for m in ("cpa", "dpa")}
    for _ in range(reps):
        perm = rng.permutation(len(ct))
        c = ct[perm]
        ok = {k: np.ones(len(grid), bool) for k in hits}
        for p in range(16):
            h = predict_hd(c, p).astype(np.float64)
            b = predict_bit(c, p).astype(np.float64)
            sh, shh, sb = cum_at(h, grid), cum_at(h * h, grid), cum_at(b, grid)
            for s, y in ys.items():
                y = y[perm].astype(np.float64)
                sy, syy = cum_at(y, grid)[:, None], cum_at(y * y, grid)[:, None]
                shy, sby = cum_at(h * y[:, None], grid), cum_at(b * y[:, None], grid)
                r = (n * shy - sh * sy) / np.sqrt((n * shh - sh ** 2) * (n * syy - sy ** 2) + 1e-12)
                d = sby / np.maximum(sb, 1) - (sy - sby) / np.maximum(n - sb, 1)
                for m, sc in (("cpa", np.abs(r)), ("dpa", np.abs(d))):
                    best = np.delete(sc, K10[p], axis=1).max(1)
                    ok[(s, m)] &= sc[:, K10[p]] > best
        for k in hits:
            hits[k] += ok[k]
    return {k: v / reps for k, v in hits.items()}


def main():
    IMG.mkdir(parents=True, exist_ok=True)
    ct, tr = load(SIGMA_SHOW)
    y = tr[:, SAMPLE]

    # (a) korelacja 256 hipotez dla jednego bajtu
    r = cpa_scores(ct, y, BYTE)
    fig, ax = plt.subplots(figsize=(6, 2.4))
    ax.plot(range(256), r, color="#9aa5b1", lw=0.8)
    ax.plot(K10[BYTE], r[K10[BYTE]], "o", color="#d62728", ms=5)
    ax.annotate(f"k10[{BYTE}] = 0x{K10[BYTE]:02x}, r = {r[K10[BYTE]]:.3f}", (K10[BYTE], r[K10[BYTE]]),
                xytext=(8, -4), textcoords="offset points")
    ax.set_xlabel("hipoteza bajtu klucza"), ax.set_ylabel("korelacja r")
    ax.set_title(f"(a) CPA, bajt {BYTE}, N = {len(ct)}, sigma = {SIGMA_SHOW}", fontsize=9)
    fig.tight_layout(), fig.savefig(IMG / "a_hipotezy.png", dpi=200), plt.close(fig)

    # (b) korelacja w funkcji liczby sladow
    grid = np.arange(10, len(ct) + 1, 10)
    h = predict_hd(ct, BYTE).astype(np.float64)
    n = grid[:, None].astype(np.float64)
    sh, shh = cum_at(h, grid), cum_at(h * h, grid)
    sy, syy, shy = cum_at(y.astype(float), grid)[:, None], cum_at(y.astype(float) ** 2, grid)[:, None], cum_at(h * y[:, None], grid)
    rr = (n * shy - sh * sy) / np.sqrt((n * shh - sh ** 2) * (n * syy - sy ** 2) + 1e-12)
    wrong = np.delete(rr, K10[BYTE], axis=1)
    fig, ax = plt.subplots(figsize=(6, 2.4))
    ax.fill_between(grid, wrong.min(1), wrong.max(1), color="#c6dbef", label="255 błędnych hipotez")
    ax.plot(grid, rr[:, K10[BYTE]], color="#d62728", lw=1.4, label="poprawna hipoteza")
    ax.set_xscale("log"), ax.set_xlabel("liczba śladów"), ax.set_ylabel("korelacja r")
    ax.set_title(f"(b) CPA, bajt {BYTE}, sigma = {SIGMA_SHOW}", fontsize=9), ax.legend(frameon=False)
    fig.tight_layout(), fig.savefig(IMG / "b_liczba_sladow.png", dpi=200), plt.close(fig)

    # (c) success rate CPA vs DPA przy roznych sigma
    ys = {s: load(s)[1][:, SAMPLE] for s in SIGMAS}
    sr = success_rate(ct, ys)
    fig, ax = plt.subplots(figsize=(6, 2.8))
    shades = dict(zip(SIGMAS, ("#1f77b4", "#2ca02c", "#ff7f0e", "#d62728")))
    for s in SIGMAS:
        ax.plot(SR_GRID, sr[(s, "cpa")], "-o", color=shades[s], ms=3, label=f"CPA sigma={s}")
        ax.plot(SR_GRID, sr[(s, "dpa")], "--s", color=shades[s], ms=3, label=f"DPA sigma={s}")
    ax.set_xscale("log"), ax.set_xlabel("liczba śladów"), ax.set_ylabel("success rate (cały klucz)")
    ax.set_title(f"(c) skuteczność ataku, {SR_REPS} losowań na punkt", fontsize=9)
    ax.legend(frameon=False, ncol=2, fontsize=6.5, loc="upper left")
    fig.tight_layout(), fig.savefig(IMG / "c_success_rate.png", dpi=200), plt.close(fig)

    # (d) korelacja w czasie (11 probek): pik w ostatniej rundzie
    rt = cpa_scores(ct, tr, BYTE)                # [256, 11]
    fig, ax = plt.subplots(figsize=(6, 2.4))
    ax.bar(np.arange(11) - 0.2, np.abs(rt[K10[BYTE]]), 0.4, color="#d62728", label="poprawna hipoteza")
    ax.bar(np.arange(11) + 0.2, np.abs(np.delete(rt, K10[BYTE], 0)).max(0), 0.4, color="#9aa5b1", label="max z błędnych")
    ax.set_xticks(range(11)), ax.set_xlabel("takt (próbka śladu)"), ax.set_ylabel("|r|")
    ax.set_title(f"(d) korelacja w czasie, bajt {BYTE}, sigma = {SIGMA_SHOW}", fontsize=9)
    ax.legend(frameon=False)
    fig.tight_layout(), fig.savefig(IMG / "d_czas.png", dpi=200), plt.close(fig)

    # liczba sladow do success rate >= 90 %
    res = {}
    print("Liczba sladow do success rate >= 90% (caly klucz, 16/16):")
    for s in SIGMAS:
        res[s] = {}
        for m in ("cpa", "dpa"):
            idx = np.nonzero(sr[(s, m)] >= 0.9)[0]
            res[s][m] = int(SR_GRID[idx[0]]) if len(idx) else None
        print(f"  sigma={s}:  CPA {res[s]['cpa'] or '>5000':>6}   DPA {res[s]['dpa'] or '>5000':>6}")
    json.dump({"sr90": res, "grid": SR_GRID.tolist(),
               "sr": {f"{m}_sigma{s}": sr[(s, m)].tolist() for s in SIGMAS for m in ("cpa", "dpa")},
               "r_poprawna": float(r[K10[BYTE]]), "r_max_bledna": float(np.delete(r, K10[BYTE]).max())},
              open(IMG / "wyniki.json", "w"), indent=1)
    print(f"Wykresy zapisane w {IMG}")


if __name__ == "__main__":
    main()
