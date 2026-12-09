"""Maskowanie (obrona pierwszego rzedu) -- demonstracja w modelu symulacyjnym (09.12.2026).
Rejestr stanu trzymany jako wartosc zamaskowana swieza losowa maska na kazdym takcie,
wiec dystans Hamminga miedzy kolejnymi taktami przestaje zalezec od klucza.
Pokazuje, ze ten sam atak CPA/DPA i test TVLA przestaja wykrywac klucz/wyciek.
Korzysta z zapisanych traces/raw.csv i fixed.csv (Vivado niepotrzebne)."""
from pathlib import Path
import json
import numpy as np
from aes import HW, invert_key_schedule
import attack
import leakage
import tvla

DIR = leakage.DIR
IMG = Path(__file__).resolve().parent.parent / "docs" / "img"
KEY = leakage.KEY
SIGMA = 2
SEED = 2026
THR = 4.5


def masked_hd(states, rng):
    """states [N,12,16] -> slady HD po zamaskowaniu kazdego taktu swieza maska [N,11]."""
    m = rng.integers(0, 256, size=states.shape, dtype=np.uint8)
    ms = states ^ m
    return HW[ms[:, 1:] ^ ms[:, :-1]].sum(axis=2).astype(np.float32)


def main():
    rng = np.random.default_rng(SEED)
    pt, ct, st = leakage.load_csv(DIR / "raw.csv")
    fpt, fct, fst = leakage.load_csv(DIR / "fixed.csv")
    noise = lambda n: rng.normal(0, SIGMA, (n, 11)).astype(np.float32)
    base = leakage.hd_traces(st) + noise(len(st))          # bez ochrony
    mask = masked_hd(st, rng) + noise(len(st))             # z maskowaniem
    fbase = leakage.hd_traces(fst) + noise(len(fst))
    fmask = masked_hd(fst, rng) + noise(len(fst))

    print(f"KLUCZ ZASZYTY         {KEY.hex()}")
    k_b, r_b = attack.recover(ct, base[:, attack.SAMPLE], "cpa")
    key_b = bytes(invert_key_schedule(k_b))
    print(f"[bez ochrony] CPA  -> {key_b.hex()}  bajtow 16/16? {int((r_b == 0).sum())}  "
          f"-> {'zgodny' if key_b == KEY else 'NIEZGODNY'}")
    k_m, r_m = attack.recover(ct, mask[:, attack.SAMPLE], "cpa")
    key_m = bytes(invert_key_schedule(k_m))
    _, r_md = attack.recover(ct, mask[:, attack.SAMPLE], "dpa")
    print(f"[maskowanie]  CPA  -> {key_m.hex()}  bajtow trafionych {int((r_m == 0).sum())}/16  "
          f"-> {'zgodny' if key_m == KEY else 'NIEZGODNY'}")
    print(f"[maskowanie]  DPA  -> bajtow trafionych {int((r_md == 0).sum())}/16")

    n = len(fst)
    t_b = np.abs(tvla.welch_t(fbase, base[:n]))
    t_m = np.abs(tvla.welch_t(fmask, mask[:n]))
    print(f"TVLA bez ochrony: max |t| = {t_b.max():7.1f}, probek > {THR}: {(t_b > THR).sum()}/11")
    print(f"TVLA maskowanie : max |t| = {t_m.max():7.1f}, probek > {THR}: {(t_m > THR).sum()}/11")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    p = 0
    gb = np.abs(attack.cpa_scores(ct, base[:, attack.SAMPLE], p))
    gm = np.abs(attack.cpa_scores(ct, mask[:, attack.SAMPLE], p))
    kc = int(attack.K10[p])
    fig, ax = plt.subplots(1, 3, figsize=(9.2, 2.7))
    for a, g, tt in ((ax[0], gb, "CPA bez ochrony (bajt 0)"), (ax[1], gm, "CPA z maskowaniem (bajt 0)")):
        a.plot(g, color="#1f77b4", lw=0.6)
        a.plot(kc, g[kc], "o", color="#d62728", ms=4)
        a.set_title(tt, fontsize=9)
        a.set_xlabel("hipoteza bajtu klucza")
        a.set_ylabel("|korelacja|")
    ax[1].set_ylim(ax[0].get_ylim())
    x = np.arange(11)
    ax[2].bar(x - 0.2, t_b, 0.4, label="bez ochrony", color="#d62728")
    ax[2].bar(x + 0.2, t_m, 0.4, label="maskowanie", color="#1f77b4")
    ax[2].axhline(THR, color="#333333", ls="--", lw=1)
    ax[2].set_title("TVLA |t| (fixed-vs-random)", fontsize=9)
    ax[2].set_xlabel("takt")
    ax[2].set_ylabel("|t| Welcha")
    ax[2].legend(fontsize=7)
    fig.tight_layout()
    IMG.mkdir(parents=True, exist_ok=True)
    fig.savefig(IMG / "e_maskowanie.png", dpi=200)
    plt.close(fig)

    out = {"klucz": KEY.hex(), "sigma": SIGMA,
           "bez_ochrony": {"klucz": key_b.hex(), "bajty_cpa": int((r_b == 0).sum()),
                           "tvla_max_t": round(float(t_b.max()), 1), "tvla_probek": int((t_b > THR).sum())},
           "maskowanie": {"klucz_cpa": key_m.hex(), "bajty_cpa": int((r_m == 0).sum()),
                          "bajty_dpa": int((r_md == 0).sum()),
                          "tvla_max_t": round(float(t_m.max()), 1), "tvla_probek": int((t_m > THR).sum())}}
    (Path(__file__).resolve().parent / "wyniki_maskowanie.json").write_text(json.dumps(out, indent=1))
    print("zapisano docs/img/e_maskowanie.png oraz analysis/wyniki_maskowanie.json")
    return out


if __name__ == "__main__":
    main()
