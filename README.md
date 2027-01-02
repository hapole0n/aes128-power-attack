**English** | [Polski](README.pl.md)

![A window with power traces of the AES core and the 16 key bytes that turn gold one after another](docs/assets/banner.gif)

[![CI](https://github.com/hapole0n/aes128-power-attack/actions/workflows/ci.yml/badge.svg)](https://github.com/hapole0n/aes128-power-attack/actions/workflows/ci.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-000080)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-008080)](pyproject.toml)
[![Verilog, Artix-7](https://img.shields.io/badge/Verilog-Artix--7-d02020)](rtl)

AES-128 is the cipher behind Wi-Fi, disks and secure web pages, and nobody knows a practical way to break it with
mathematics. But a chip that computes it uses power, and the power depends on the data. Here is an AES core in
Verilog. When its switching wires are simulated, **500 encryptions without noise are enough to read the whole 128-bit key**.
A second, masked core hides the data: the same attack on 523,635 encryptions does not find its key.

This is a study project on a simulated chip with my own keys. No real device was measured or attacked.

![Three cores, the same number of traces: the key bytes of the unprotected core turn gold first, then those of the core with a mask and no registers, the DOM core keeps its key](docs/assets/race.gif)

## Results

| | Unprotected | Mask, no registers | Mask with registers (DOM) |
|---|---|---|---|
| Best first order attack without noise, traces for the whole key | **500** | **4,000** | **not found with 523,635** |
| Leakage test, only flip-flops, max \|t\| | 402 | 2.1 | 3.1 |
| Leakage test, all wires with glitches, max \|t\| | 565 | 156 | 3.1 |
| The same with a fixed and a random key | 367 | 109 | 3.5 |
| LUTs / flip-flops on Artix-7 (Yosys) | 1,364 / 271 | 5,442 / 527 | 5,323 / 2,696 |
| Clock cycles per block | 11 | 11 | 91 |
| Fresh random bits per cycle | 0 | 360 | 160 |

A |t| above 4.5 means that the power depends on the data. The test used 102,400 traces per column, and 1,048,576 traces in a
longer run on the DOM core, where the largest value was 3.3. "Traces" in the first row is the number from which at least
90 % of the attacks found all 16 bytes: 100 independent sets for the first core, 30 for the second.

**500 or 600 traces:** without noise the unprotected core gives all 16 key bytes after 500 traces, with a noise of 2
switching wires after 600. The 600 simulated traces on my profile page and website are this second case.

All three cores give the right ciphertext for 286 vectors of FIPS-197 and NIST AESAVS, in Icarus Verilog and in Verilator.

## How the key gets out

![256 guesses for one key byte, the right one rises in the last round while the 16 key bytes are found](docs/assets/attack.gif)

A wire inside a chip costs energy when it changes from 0 to 1 or back. So the current of a chip shows how many bits
changed, not which ones. That is enough:

1. In the last clock cycle of AES the 128-bit state register changes from its old value to the ciphertext. The attacker
   sees the ciphertext.
2. Between one byte of the old value and the ciphertext there is one table (the S-box) and **one byte of the last round
   key**. A byte has only 256 values, so I try all of them.
3. For every guess I compute the old byte for each encryption and count the bits that had to change. That gives 256
   predictions of the power.
4. The right guess follows the measured power, the wrong ones do not. In the film it is the gold line. The correlation is
   small, 0.26, because the other 15 bytes change at the same time, but it stays while the others get smaller with every trace.
5. The same for the other 15 bytes: 16 * 256 guesses instead of 2^128. The key schedule of AES can be run backwards, so
   the last round key gives the master key.

This is correlation power analysis (CPA). The older difference of means (DPA) looks at one bit instead of eight and
needs far more traces:

![Success rate of CPA and DPA against the number of traces for four noise levels](docs/assets/success.png)

| Noise, standard deviation in switching wires | 0 | 2 | 4 | 8 |
|---|---|---|---|---|
| CPA, traces for 90 % | 500 | 600 | 1,000 | 1,500 |
| DPA, traces for 90 % | 12,500 | 12,500 | 20,000 | more than 20,000 |

These numbers are for the best moment, the clock edge, where only the flip-flops switch. If the attacker searches all 84
samples, it takes 750 traces without noise. The film above is one attack of that kind, with noise 2.

## A mask that is right on paper and still leaks

The usual defence splits every byte `x` into two shares: a random `b` and `a = x ^ b`. Each share alone is random. The core
computes with the shares and never puts `x` on a wire. The first masked core does this correctly, its registers pass the
leakage test, and the attack from above finds no byte in 245,760 traces. The key still comes out, because of this:

![One S-box in slow motion: without registers the switching depends on the secret byte, with registers it does not](docs/assets/ripple.gif)

The film shows every wire of one S-box, one gate delay per frame. The inputs of a gate do not arrive together, so its
output can change several times before it settles. These extra changes are **glitches**. Their number depends on both
shares at once, and so on the secret. Below are the averages over all masks for two secret bytes: on the left the lines
separate by up to 19 switching wires, on the right they lie on each other.

For the attack I take a second simulated chip with a key that I know, measure the average power for each of the 256 byte
values once (65,536 traces), and use this table instead of the prediction from step 3.

![Left: wires that change up to four times in one clock cycle. Right: average activity for every secret byte](docs/assets/glitch.png)

## The core that resists the same attack

![One round of the masked core and one multiplier with its registers](docs/assets/masked_round.png)

Domain oriented masking (DOM) lets the shares meet only inside multipliers. Every mixed product gets a fresh random bit
and waits in a register until it is stable. A register changes once per clock cycle, so a glitch cannot pass it. The S-box
is computed in a tower of small fields with six such multipliers and eight register stages. State and key schedule are
both masked.

![Leakage test of the three cores, only the DOM core stays in the green band](docs/assets/tvla.png)

A t-test only says that nothing was found with so many traces. One S-box is small enough for a complete answer:
`aesleak probe` takes every wire, all 256 secrets, all masks and all random bits, and compares the distributions. The
observer may see every register in front of the wire, which is the worst that a glitch can show.

| S-box | Wires | Leaking when settled | Leaking through glitches | t-test, 2 million traces |
|---|---|---|---|---|
| no registers | 220 | 0 | 180 | |
| first DOM version | 210 | 0 | **26** | 12.5 |
| final DOM version | 212 | 0 | **0** | 2.3 |

The complete core built from the first DOM version passes the t-test (|t| at most 3.6 in 204,800 traces), although the
check finds 26 leaking wires in it. It is kept in [`rtl/first_try`](rtl/first_try) with the reasons.

![The final S-box after synthesis: blue wires see share a, gold ones share b, red ones both, with a random bit](docs/assets/sbox_graph.png)

The mask hides the average power, not its spread. A second order attack looks at the spread: after 261,676 traces it has
15 of the 16 key bytes of the DOM core, and at the end of the run, with 523,635 traces, all of them. That is one run
without noise. First order masking makes the attack harder, it does not make it impossible.

## What went wrong and what I changed

| Where | What happened | What was changed |
|---|---|---|
| Course version, mask | The mask existed only in the Python power model. It said nothing about the Verilog | A masked core in Verilog, traces from its netlist |
| Course version, success rate | 20 draws were shuffles of the same 5,000 traces, so at 5,000 all 20 were the same set. DPA seemed to need 5,000 | 100 sets that share no trace. DPA needs 12,500 |
| First masked core | It passes the test on flip-flops and leaks through glitches | Registers inside the S-box |
| First DOM S-box | One multiplier got `l` and `h + l`, both depend on `l`, so a mixed product saw both shares of it | Operands from different register bits, a register after the change of basis |
| Synthesis | Yosys may turn `fa*ga ^ fa*gb` into `fa*(ga ^ gb)`, and the secret `g` is on a wire | Every product keeps its own hierarchy until it is mapped |
| Synthesis | The S-box table became a ROM with copies of the state register, which changed the power | `proc -norom` |
| Test against Icarus | The simulator and Icarus counted different glitches in the first round after reset: S-box registers have no reset | Both compute one block first. After that all counts are equal |

## Run it

The netlists are part of the package, so the attacks need only Python and numpy.

```bash
git clone https://github.com/hapole0n/aes128-power-attack.git
cd aes128-power-attack
python3 -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

aesleak generate --core plain -n 1500 --sigma 2 -o traces.npz    # encrypt and record the power
aesleak attack traces.npz                                        # find the key
aesleak tvla --core naive -n 20000                               # leakage test, also: plain, dom
aesleak probe                                                    # check every wire of the masked S-boxes
pytest                                                           # 70 tests, 3 to 8 minutes on two cores
```

The notebook [attack.ipynb](notebooks/attack.ipynb) tells the same story with live code
(`pip install -e ".[notebook]"`). With `sudo apt install iverilog verilator yosys` there is also:

```bash
aesleak verify            # known answers in Icarus Verilog and Verilator
aesleak synth --check     # make the netlists again and compare, Yosys 0.33
aesleak report            # all measurements again, about an hour on two cores, writes results.json
```

`pip install -e ".[pictures]"`, `python tools/make_assets.py` and `python tools/films.py` draw the pictures.
The films are in the [release](https://github.com/hapole0n/aes128-power-attack/releases/latest) as mp4.

## How it is built

```mermaid
flowchart LR
    V["rtl/*.v<br>three AES cores"] -->|Yosys| N["netlist of LUTs<br>and flip-flops"]
    N --> S["gatesim.py<br>counts every change of a wire"]
    S --> T["power traces"]
    T --> A["attack.py<br>CPA, DPA, profile"]
    T --> L["tvla.py<br>t-test"]
    N --> P["probing.py<br>exact check of an S-box"]
    V -->|Icarus, Verilator| K["286 known answers"]
    N -->|Icarus, unit delays| S
```

The simulator puts 64 encryptions into one machine word and works on 4,096 of them at once. Its glitch counts are compared
with Icarus Verilog step by step, for equal and for random gate delays.

```text
rtl/           aes128.v: unprotected   aes128_masked.v: REG = 0 without, REG = 1 with registers   first_try/: the wrong one
sim/           testbenches and the 286 vectors
src/aesleak/   gatesim, netlist, synth: from Verilog to traces      attack, tvla, probing, domains: what they give away
               report: all measurements                             cli: the commands above
tests/         70 tests       notebooks/   the story with code       docs/   pictures, reports, Vivado reports
coursework/    the version from class
```

## Limitations

- The traces are simulated: every wire counts the same, wires do not influence each other, and there is no voltage
  regulator, amplifier or clock jitter. A measurement on a board would need more traces, and it could show leaks that this
  model does not have.
- One sample is one gate delay, much finer than an oscilloscope sees. With the power of the whole last clock cycle in one
  sample the attack needs about 2,000 traces, also without noise.
- The netlists are synthesized but not placed and routed, so real delays differ. I also tested random delays of 1 to 3
  steps: |t| stays at 3.1 for the DOM core.
- The exact check covers one S-box, one wire and one clock cycle at a time. For the whole core there is the t-test and a
  check that the shares never meet outside the multipliers.
- The attack on the mask without registers needs a second chip with a known key.
- The random bits come from the testbench. A real chip would need a generator, which is not in this repository.
- Vivado was used only for the unprotected core in class: 1,364 LUTs, 271 flip-flops, 4.65 ns slack at a 10 ns clock,
  estimated after synthesis for xc7a35tcpg236-1 ([reports](docs/vivado)). The masked cores were not run in Vivado.

## About

Semester project for the course Programmable Logic, master's degree, Lublin University of Technology, 2026. The reports
from class are in [docs/reports](docs/reports), in Polish.

The original files in `coursework/` were put into git in December 2026, each commit carries the date of its file.
Everything else carries the day on which it was written.

Method: S. Mangard, E. Oswald, T. Popp, *Power Analysis Attacks*, 2007. H. Gross, S. Mangard, T. Korak, *Domain-Oriented
Masking*, 2016. Test vectors: FIPS-197 and NIST AESAVS.

Code: [MIT](LICENSE). Fonts in the pictures: Liberation and VT323, SIL Open Font License.
Contact: [mail@kropyva.com](mailto:mail@kropyva.com)
