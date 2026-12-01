# analysis

Atak na ostatnią rundę AES-128 na śladach z symulacji (`python analysis/run_demo.py`, ok. 45 s):

- `aes.py` — wzorzec AES-128 w Pythonie (S-box, harmonogram klucza i jego odwrócenie)
- `leakage.py` — ślady: dystans Hamminga rejestru `state` w 11 taktach + szum σ = 0, 2, 4, 8
- `attack.py` — CPA i DPA, odzyskanie klucza i porównanie z zaszytym
- `tvla.py` — test t Welcha fixed-vs-random
- `plots.py` — wykresy do `docs/img/` i success rate
- `traces/raw.csv`, `traces/fixed.csv` — dane z Vivado (`scripts/gen_traces.tcl`)
