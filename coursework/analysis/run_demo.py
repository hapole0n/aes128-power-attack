"""Demo jednym poleceniem: slady -> atak CPA/DPA -> TVLA -> wykresy.
Korzysta z zapisanych traces/raw.csv i fixed.csv (Vivado niepotrzebne; regeneracja: scripts/gen_traces.tcl)."""
import sys
import time
import attack
import leakage
import plots
import tvla

t0 = time.time()
if not (leakage.DIR / "raw.csv").exists():
    sys.exit("Brak analysis/traces/raw.csv - uruchom w Vivado: scripts/gen_traces.tcl")
print("== 1. Model mocy (HD rejestru state) ==")
leakage.main()
print("\n== 2. Atak na ostatnia runde ==")
ok, _ = attack.main()
print("\n== 3. TVLA ==")
tvla.main()
print("\n== 4. Wykresy i success rate ==")
plots.main()
print(f"\nDEMO {'OK' if ok else 'BLAD'}: klucz {'zgodny' if ok else 'NIEZGODNY'}, czas {time.time() - t0:.0f} s")
sys.exit(0 if ok else 1)
