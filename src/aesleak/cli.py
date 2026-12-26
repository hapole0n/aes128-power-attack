"""Command line: ``aesleak generate | attack | tvla | probe | verify | synth | report``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

from . import __version__, attack, domains, hdl, report, synth, tvla
from .aes import encrypt
from .device import CORES, MODELS, Device
from .netlist import Netlist
from .probing import SboxProbe
from .traces import TraceSet, record


def cmd_generate(args: argparse.Namespace) -> int:
    ts = record(args.core, args.traces, args.model, args.sigma, args.seed)
    ok = (encrypt(ts.plaintext, ts.key) == ts.ciphertext).all()
    ts.save(args.output)
    print(
        f"{args.output}: {len(ts)} traces with {ts.power.shape[1]} samples, core {ts.core}, model {ts.model}, "
        f"sigma {ts.sigma:g}, ciphertexts {'correct' if ok else 'WRONG'}"
    )
    return 0 if ok else 1


def cmd_attack(args: argparse.Namespace) -> int:
    ts = TraceSet.load(args.file)
    n = min(args.traces or len(ts), len(ts))
    power, table = ts.power[:n], attack.DISTANCE if args.method == "cpa" else attack.single_bit()
    if args.profile:
        other = TraceSet.load(args.profile)
        profile = attack.InputProfile(other.power.shape[1]).update(other.ciphertext, other.power, other.key)
        sample = int(profile.correlation().argmax())
        table, power = attack.by_value(profile.table()[:, sample]), power[:, sample : sample + 1]
        print(f"profile from {len(other)} traces of a chip with key {other.key.hex()}, best sample {sample}")
    run = attack.LastRoundAttack(table, power.shape[1])
    grid = sorted({int(x) for x in np.geomspace(min(50, n), n, 8)})
    start = 0
    print("traces  right bytes  bits left")
    for stop in grid:
        run.update(ts.ciphertext[start:stop], power[start:stop])
        start = stop
        scores = run.correlation() if args.method == "cpa" else run.difference()
        guess = attack.best_key(scores.max(-1), ts.key)
        print(f"{stop:6d}  {guess.found:2d} of 16     {attack.remaining_bits(guess.ranks):6.1f}")
    print(f"found  {guess.key.hex()}")
    print(f"real   {ts.key.hex()}")
    right = guess.key == ts.key
    print("the whole key is right" if right else f"{16 - guess.found} bytes of the last round key are wrong")
    return 0 if right else 1


def cmd_tvla(args: argparse.Namespace) -> int:
    device = Device(args.core, seed=args.seed, random_delays=args.random_delays)
    result = tvla.run(device, args.traces, args.target, sigma=args.sigma)
    title = CORES[args.core].title
    print(f"{title}: {result.traces} traces, fixed against random {args.target}, limit {tvla.THRESHOLD}")
    for model in MODELS:
        t = result.max_t(model, args.order)
        print(f"  {model:10s} max |t| = {t:7.1f}   {'LEAKS' if t > tvla.THRESHOLD else 'no leak found'}")
    return 0


def cmd_probe(args: argparse.Namespace) -> int:
    for name in report.SBOXES:
        res = SboxProbe(report.load_sbox(name)).check()
        print(f"{name:11s} {res.wires} wires, leaking settled: {len(res.settled)}, with glitches: {len(res.glitch)}")
    print("shares in the DOM core:", domains.summary(CORES["dom"].netlist()))
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    for tool, binary in (("icarus", "iverilog"), ("verilator", "verilator")):
        if not hdl.available(binary):
            print(f"{tool}: not installed, skipped")
            continue
        for core in CORES:
            print(f"{tool}: {hdl.known_answers(core, tool, args.vectors)}", flush=True)
    return 0


def cmd_synth(args: argparse.Namespace) -> int:
    folder, different = Path(__file__).parent / "netlists", 0
    for target in synth.TARGETS:
        if args.only and target.name not in args.only:
            continue
        netlist = synth.synthesize(target)
        print(f"{target.name:11s} {netlist.area()}", flush=True)
        if args.check and netlist != Netlist.load(folder / f"{target.name}.npz"):
            print(f"{target.name:11s} is not the netlist inside the package")
            different += 1
        if args.write:
            netlist.save(folder / f"{target.name}.npz")
    return 1 if different else 0


def cmd_report(args: argparse.Namespace) -> int:
    report.Report(Path(args.root), args.quick).run(args.section, args.fresh)
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="aesleak", description="Power analysis of an AES-128 core and its masked version.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)

    c = sub.add_parser("generate", help="simulate encryptions and write their power traces")
    c.add_argument("--core", choices=CORES, default="plain")
    c.add_argument("--model", choices=MODELS, default="glitch", help="what the power meter sees (default: %(default)s)")
    c.add_argument("-n", "--traces", type=int, default=2000)
    c.add_argument("--sigma", type=float, default=0.0, help="noise in switching wires")
    c.add_argument("--seed", type=int, default=1)
    c.add_argument("-o", "--output", default="traces.npz")
    c.set_defaults(run=cmd_generate)

    c = sub.add_parser("attack", help="recover the key from a trace file")
    c.add_argument("file")
    c.add_argument("--method", choices=("cpa", "dpa"), default="cpa")
    c.add_argument("-n", "--traces", type=int, help="use only the first traces")
    c.add_argument("--profile", metavar="FILE", help="traces of the same core with another key, to attack glitches")
    c.set_defaults(run=cmd_attack)

    c = sub.add_parser("tvla", help="leakage test, fixed against random data")
    c.add_argument("--core", choices=CORES, default="dom")
    c.add_argument("-n", "--traces", type=int, default=20000)
    c.add_argument("--target", choices=("plaintext", "key"), default="plaintext")
    c.add_argument("--order", type=int, choices=(1, 2), default=1)
    c.add_argument("--sigma", type=float, default=0.0)
    c.add_argument("--seed", type=int, default=1)
    c.add_argument("--random-delays", action="store_true", help="every LUT gets its own delay of 1 to 3 steps")
    c.set_defaults(run=cmd_tvla)

    c = sub.add_parser("probe", help="exact check of every wire of the masked S-boxes")
    c.set_defaults(run=cmd_probe)

    c = sub.add_parser("verify", help="known answer tests in Icarus Verilog and Verilator")
    c.add_argument("--vectors", type=int, default=286)
    c.set_defaults(run=cmd_verify)

    c = sub.add_parser("synth", help="synthesize the cores with Yosys and print their size")
    c.add_argument("--only", nargs="*", metavar="NAME")
    c.add_argument("--write", action="store_true", help="replace the netlists inside the package")
    c.add_argument(
        "--check", action="store_true", help="fail when the result differs from the netlist inside the package"
    )
    c.set_defaults(run=cmd_synth)

    c = sub.add_parser("report", help="repeat all measurements and write results.json")
    c.add_argument("--section", nargs="*", choices=list(report.SECTIONS))
    c.add_argument("--quick", action="store_true", help="a sixteenth of the traces, for a first look")
    c.add_argument("--fresh", action="store_true", help="do not continue an interrupted run")
    c.add_argument("--root", default=str(synth.ROOT))
    c.set_defaults(run=cmd_report)
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return args.run(args)
    except (RuntimeError, FileNotFoundError) as error:
        print(f"aesleak: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
