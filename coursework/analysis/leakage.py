"""Model mocy: slad = dystans Hamminga rejestru state w kazdym z 11 taktow (+ szum gaussowski).
Wejscie: traces/raw.csv, traces/fixed.csv (z Vivado). Wyjscie: traces/traces_sigma{S}.npz."""
from pathlib import Path
import numpy as np
from aes import HW, encrypt

DIR = Path(__file__).resolve().parent / "traces"
KEY = bytes.fromhex("0f1571c947d9e8590cb7add6af7f6798")  # ten sam co w sim/tb_aes_traces.v
SIGMAS = (0, 2, 4, 8)
SEED = 2026


def load_csv(path):
    """-> pt [N,16], ct [N,16], stany [N,12,16] (s_prev, s0..s10), uint8."""
    lines = Path(path).read_text().split()[1:]
    a = np.frombuffer(bytes.fromhex("".join(lines).replace(",", "")), dtype=np.uint8)
    a = a.reshape(len(lines), 14, 16)
    return a[:, 0], a[:, 1], a[:, 2:]


def hd_traces(states):
    """Dystans Hamminga miedzy kolejnymi stanami: [N,12,16] -> [N,11]."""
    return HW[states[:, 1:] ^ states[:, :-1]].sum(axis=2).astype(np.float32)


def check(pt, ct, st):
    k = np.frombuffer(KEY, dtype=np.uint8)
    assert (st[:, 1] == pt ^ k).all() and (st[:, -1] == ct).all(), "s0 / s10 niezgodne"
    for i in range(0, len(pt), max(1, len(pt) // 50)):  # wyrywkowo: RTL == wzorzec Pythona
        assert bytes(encrypt(pt[i], KEY)) == bytes(ct[i]), f"szyfrogram {i} niezgodny"


def main():
    rng = np.random.default_rng(SEED)
    pt, ct, st = load_csv(DIR / "raw.csv")
    fpt, fct, fst = load_csv(DIR / "fixed.csv")
    check(pt, ct, st)
    check(fpt, fct, fst)
    raw, fixed = hd_traces(st), hd_traces(fst)
    for s in SIGMAS:
        np.savez(DIR / f"traces_sigma{s}.npz", pt=pt, ct=ct,
                 traces=raw + rng.normal(0, s, raw.shape).astype(np.float32),
                 fixed=fixed + rng.normal(0, s, fixed.shape).astype(np.float32))
    print(f"leakage: {len(raw)} sladow losowych + {len(fixed)} stalych, 11 probek, sigma = {SIGMAS}")
    print(f"  sredni HD na takt (sigma=0): {[round(float(x), 1) for x in raw.mean(axis=0)]}")


if __name__ == "__main__":
    main()
