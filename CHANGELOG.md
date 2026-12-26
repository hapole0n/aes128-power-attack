# Changelog

## 1.0.0 (2026-12-26)

First release as a package. The version from class is in `coursework/`.

- Masked AES-128 core in Verilog with domain oriented masking of the state and of the key schedule, and the same core
  without registers in the S-box as a counterexample.
- The first DOM S-box is kept in `rtl/first_try`, with the reasons why it is wrong.
- Known answer tests in Icarus Verilog and Verilator: 286 vectors of FIPS-197 and NIST AESAVS for each core.
- Power traces from the synthesized netlist, glitches included. The simulator is compared with Icarus Verilog.
- Attacks: CPA, DPA, an attack on glitches with a profile, a second order attack. The attack on the unprotected core is
  also measured with an unknown moment and with the power of the whole last clock cycle in one sample.
- Leakage test (TVLA) of first and second order, an exact check of every wire of the masked S-boxes, and a check that the
  shares meet only inside the multipliers of the core.
- Command line `aesleak`, notebook, `results.json` with all measurements, films and charts made from the same data.
