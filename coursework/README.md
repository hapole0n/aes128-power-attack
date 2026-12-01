# UP — atak DPA na AES-128 (symulacja, Artix-7)

## Cel
Projekt z przedmiotu Układy programowalne: syntezowalny rdzeń AES-128 w Verilogu, ślady poboru mocy z symulacji,
atak DPA/CPA odzyskujący klucz, a następnie maskowanie i ocena wycieku (TVLA). Układ: `xc7a35tcpg236-1`, Vivado 2024.2.

## Struktura
- `rtl/` — moduły Verilog (`aes128.v`)
- `sim/` — testbenche (`tb_aes128_fips.v`: wektory FIPS-197, `tb_aes_traces.v`: dane do śladów mocy)
- `analysis/` — Python: model mocy, atak CPA/DPA, TVLA, wykresy (lab 3)
- `scripts/` — skrypty Tcl oraz `make_docs.py` (dokumenty)
- `docs/` — opis projektu A4 (LaTeX/PDF/DOCX) i ściąga
- `verify_lab2/` — sumator z Lab 2, sprawdzenie środowiska
- `build/` — wyniki Vivado (poza git)

## Jak zbudować
W katalogu projektu (najpierw `mkdir build`, jeśli go nie ma), `vivado` = `C:\Xilinx\Vivado\2024.2\bin\vivado.bat`:

```
vivado -mode batch -source scripts/build_lab2.tcl -log build/lab2.log -journal build/lab2.jou
vivado -mode batch -source scripts/run_aes_sim.tcl -log build/aes_sim.log -journal build/aes_sim.jou
vivado -mode batch -source scripts/synth_aes.tcl -log build/synth_aes.log -journal build/synth_aes.jou
```

Sukces: `LAB2 OK` oraz `AES FIPS-197 OK`. Dokumenty (wymagają `tectonic` i Pillow): `python scripts/make_docs.py`.

## Lab 3: ślady mocy i atak CPA/DPA

```
vivado -mode batch -source scripts/gen_traces.tcl -log build/traces.log -journal build/traces.jou
python analysis/run_demo.py        (albo run_demo.bat; korzysta z zapisanych CSV)
python scripts/make_report.py      (raport PDF)
```

Sukces: `GEN TRACES OK` oraz `KLUCZ ODZYSKANY ... -> zgodny`.
