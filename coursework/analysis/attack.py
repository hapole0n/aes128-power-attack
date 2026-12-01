"""Atak na ostatnia runde AES-128: CPA (korelacja Pearsona) i klasyczne DPA (Kocher, roznica srednich).
Model: HD rejestru state w ostatnim takcie (s9 -> s10 = ct), probka nr 10 sladu.
Na pozycji j rejestru: s9[j] = InvSbox(ct[p] ^ k10[p]), gdzie p = INV_SHIFT[j] (odwrotne ShiftRows),
wiec hipoteza o bajcie k10[p] przewiduje HW(s9[j] ^ ct[j])."""
from pathlib import Path
import numpy as np
from aes import HW, INV_SBOX, INV_SHIFT, expand_key, invert_key_schedule
from leakage import DIR, KEY, SIGMAS

SAMPLE = 10                        # takt ostatniej rundy
K10 = np.array(expand_key(KEY)[10], dtype=np.uint8)
POS = np.argsort(INV_SHIFT)        # bajt klucza p wycieka na pozycji POS[p] rejestru
DPA_BIT = 0
GUESS = np.arange(256, dtype=np.uint8)


def s9_guess(ct, p):
    """[N,256]: przewidywany bajt s9 na pozycji POS[p] dla kazdej hipotezy k10[p]."""
    return INV_SBOX[ct[:, p, None] ^ GUESS[None, :]]


def predict_hd(ct, p):
    return HW[s9_guess(ct, p) ^ ct[:, POS[p], None]].astype(np.float32)


def predict_bit(ct, p):
    return ((s9_guess(ct, p) ^ ct[:, POS[p], None]) >> DPA_BIT) & 1


def cpa_scores(ct, y, p):
    """|korelacja| dla 256 hipotez bajtu p; y: [N] (jedna probka) albo [N,T]."""
    h = predict_hd(ct, p)
    h -= h.mean(0)
    y2 = y.reshape(len(y), -1) - y.reshape(len(y), -1).mean(0)
    r = (h.T @ y2) / (np.linalg.norm(h, axis=0)[:, None] * np.linalg.norm(y2, axis=0) + 1e-12)
    return r[:, 0] if y.ndim == 1 else r


def dpa_scores(ct, y, p):
    """|srednia(bit=1) - srednia(bit=0)| dla 256 hipotez."""
    b = predict_bit(ct, p).astype(np.float32)
    n1 = b.sum(0)
    m1 = (b.T @ y) / np.maximum(n1, 1)
    m0 = ((1 - b).T @ y) / np.maximum(len(y) - n1, 1)
    return np.abs(m1 - m0)


def recover(ct, y, method="cpa"):
    """-> odzyskany k10 (16 bajtow) i rangi poprawnych bajtow (0 = trafiony)."""
    f = cpa_scores if method == "cpa" else dpa_scores
    k, ranks = [], []
    for p in range(16):
        sc = np.abs(f(ct, y, p))
        k.append(int(sc.argmax()))
        ranks.append(int((sc > sc[K10[p]]).sum()))
    return np.array(k, dtype=np.uint8), np.array(ranks)


def traces_needed(ct, y, method, grid):
    """Najmniejsze n z siatki, od ktorego caly klucz jest odzyskany (i pozostaje odzyskany)."""
    ok = [(recover(ct[:n], y[:n], method)[1] == 0).all() for n in grid]
    for i in range(len(grid)):
        if all(ok[i:]):
            return grid[i]
    return None


GRID = [25, 50, 75, 100, 150, 200, 300, 400, 500, 750, 1000, 1500, 2000, 3000, 4000, 5000]


def load(sigma):
    d = np.load(DIR / f"traces_sigma{sigma}.npz")
    return d["ct"], d["traces"]


def main():
    print(f"KLUCZ ZASZYTY      {KEY.hex()}")
    ct, tr = load(2)
    k10, ranks = recover(ct, tr[:, SAMPLE], "cpa")
    key = bytes(invert_key_schedule(k10))
    print(f"k10 odzyskany      {bytes(k10).hex()} (CPA, sigma=2, N={len(ct)})")
    print(f"KLUCZ ODZYSKANY    {key.hex()} -> {'zgodny' if key == KEY else 'NIEZGODNY'}")
    print("Liczba sladow potrzebna do odzyskania calego klucza (16/16 bajtow):")
    out = {}
    for s in SIGMAS:
        ct, tr = load(s)
        out[s] = {m: traces_needed(ct, tr[:, SAMPLE], m, GRID) for m in ("cpa", "dpa")}
        fmt = lambda n: f">{GRID[-1]}" if n is None else str(n)
        print(f"  sigma={s}:  CPA {fmt(out[s]['cpa']):>6}   DPA {fmt(out[s]['dpa']):>6}")
    return key == KEY, out


if __name__ == "__main__":
    ok, _ = main()
    raise SystemExit(0 if ok else 1)
