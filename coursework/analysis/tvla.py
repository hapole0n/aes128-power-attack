"""TVLA (ISO/IEC 17825, podejscie bazowe): test t Welcha fixed-vs-random na sladach rdzenia bez ochrony.
|t| > 4.5 w danej probce = wykryty wyciek."""
from pathlib import Path
import numpy as np
from leakage import DIR, SIGMAS

THRESHOLD = 4.5
IMG = Path(__file__).resolve().parent.parent / "docs" / "img"


def welch_t(a, b):
    va, vb = a.var(0, ddof=1), b.var(0, ddof=1)
    return (a.mean(0) - b.mean(0)) / np.sqrt(va / len(a) + vb / len(b) + 1e-12)


def tvla(sigma):
    d = np.load(DIR / f"traces_sigma{sigma}.npz")
    fixed = d["fixed"]
    return welch_t(fixed, d["traces"][:len(fixed)])  # tyle samo sladow w obu grupach


def plot(sigma=4):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    t = tvla(sigma)
    fig, ax = plt.subplots(figsize=(6, 2.6))
    ax.bar(range(11), np.abs(t), color=["#d62728" if v > THRESHOLD else "#1f77b4" for v in np.abs(t)])
    ax.axhline(THRESHOLD, color="#333333", ls="--", lw=1)
    ax.text(10.4, THRESHOLD, " 4,5", va="bottom", ha="right", fontsize=8)
    ax.set_xticks(range(11))
    ax.set_xlabel("takt (próbka śladu)")
    ax.set_ylabel("|t| Welcha")
    ax.set_title(f"TVLA fixed-vs-random, sigma = {sigma}, 2000 + 2000 śladów", fontsize=9)
    fig.tight_layout()
    IMG.mkdir(parents=True, exist_ok=True)
    fig.savefig(IMG / "tvla.png", dpi=200)
    plt.close(fig)


def main():
    print(f"TVLA (|t| Welcha, prog {THRESHOLD}), probki 0..10:")
    for s in SIGMAS:
        t = np.abs(tvla(s))
        print(f"  sigma={s}: max |t| = {t.max():8.1f}, probek powyzej progu: {(t > THRESHOLD).sum()}/11")
    plot()


if __name__ == "__main__":
    main()
