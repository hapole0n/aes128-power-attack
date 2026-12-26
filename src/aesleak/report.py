"""All measurements behind the README. Writes ``results.json`` and the curves for the pictures.

Every section has its own seeds, can be repeated alone and overwrites only its own part of the file. The whole series
takes about an hour on two shared cores, so it can be interrupted: finished parts wait in ``build/report``, and the
next call goes on from there with the same numbers.
"""

from __future__ import annotations

import hashlib
import json
import pickle
import shutil
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from . import attack, domains, hdl, tvla
from .device import CORES, FIRST_TRY, KEY, MODELS, Device, add_noise
from .gatesim import ALL, GateSim, pack
from .netlist import Netlist
from .probing import SboxProbe
from .synth import ROOT, TARGETS

PROFILE_KEY = bytes.fromhex("8d2e60365f17c7df1040d7501b4a7b5a")  # the attacker's own chip, another key
SIGMAS = (0, 2, 4, 8)
GRID = [50, 100, 150, 200, 250, 300, 400, 500, 600, 750, 1000, 1250, 1500, 2000, 2500, 3000, 4000, 5000]
GRID += [6000, 8000, 10000, 12500, 15000, 20000]
SBOXES = ("sbox_naive", "sbox_first", "sbox_dom")
# SHA-256 of raw.csv and fixed.csv as Vivado wrote them on 2 December 2026
VIVADO_RAW = "96472a3d31df1f18a543c75cf0ab5e4d7518c4f133c33c4680f0105a4a988dac"
VIVADO_FIXED = "ec8d39e28bb7c64bca50e05bca0fe95daaf90d2c991ecf2e250c232f4bd752cb"


def load_sbox(name: str) -> Netlist:
    return Netlist.load(Path(__file__).parent / "netlists" / f"{name}.npz")


class Report:
    """Collects numbers for ``results.json`` and arrays for the charts."""

    def __init__(self, root: Path = ROOT, quick: bool = False, say: Callable[[str], None] = print):
        self.root, self.quick, self.say = root, quick, say
        self.store = root / "build" / ("report-quick" if quick else "report")
        self.json_path, self.npz_path = root / "results.json", root / "docs" / "data" / "curves.npz"
        self.numbers = json.loads(self.json_path.read_text()) if self.json_path.exists() else {}
        self.curves: dict[str, np.ndarray] = {}
        if self.npz_path.exists():
            with np.load(self.npz_path) as z:
                self.curves = {k: z[k] for k in z.files}

    def size(self, full: int) -> int:
        """Number of traces: the full one, or a sixteenth of it for a quick look."""
        return max(full // 16, 4096) if self.quick else full

    def save(self) -> None:
        self.json_path.write_text(json.dumps(self.numbers, indent=1) + "\n")
        self.npz_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(self.npz_path, **self.curves)

    def load(self, name: str) -> Any:
        """Something that an interrupted run has stored, or None."""
        path = self.store / f"{name}.pkl"
        return pickle.loads(path.read_bytes()) if path.exists() else None

    def keep(self, name: str, value: Any) -> Any:
        """Store a part of the work. The file appears complete or not at all."""
        self.store.mkdir(parents=True, exist_ok=True)
        path = self.store / f"{name}.pkl"
        path.with_suffix(".tmp").write_bytes(pickle.dumps(value))
        path.with_suffix(".tmp").replace(path)
        return value

    def part(self, name: str, make: Callable[[], Any]) -> Any:
        """Result of ``make``, or the stored one."""
        stored = self.load(name)
        return self.keep(name, make()) if stored is None else stored

    def run(self, sections: list[str] | None = None, fresh: bool = False) -> None:
        digest = [target.digest(self.root) for target in TARGETS]
        if fresh or (self.load("series") or {}).get("digest") != digest:
            shutil.rmtree(self.store, ignore_errors=True)
        done = self.part("series", lambda: {"digest": digest, "sections": []})
        for name in sections or list(SECTIONS):
            if name in done["sections"]:
                self.say(f"== {name}: finished before the interruption")
                continue
            start = time.time()
            self.say(f"== {name}")
            self.numbers[name] = SECTIONS[name](self)
            self.save()
            done["sections"].append(name)
            self.keep("series", done)
            self.say(f"   done in {time.time() - start:.0f} s")
        shutil.rmtree(self.store)


def area(rep: Report) -> dict:
    """Resources of the three netlists, next to the Vivado numbers of the first version."""
    out = {
        name: core.netlist().area() | {"cycles": core.cycles, "random_bits_per_cycle": core.random_bits}
        for name, core in CORES.items()
    }
    out["plain_vivado"] = {
        "lut": 1364,
        "ff": 271,
        "muxf": 443,
        "wns_ns": 4.65,
        "clock_ns": 10.0,
        "tool": "Vivado 2024.2, synthesis only, xc7a35tcpg236-1",
        "source": "docs/vivado/aes_utilization.rpt, docs/vivado/aes_timing.rpt",
    }
    return out


def known_answers(rep: Report) -> dict:
    """FIPS-197 and NIST AESAVS vectors on the Verilog, in both simulators."""
    out = {}
    for tool, binary in (("icarus", "iverilog"), ("verilator", "verilator")):
        if hdl.available(binary):
            for core in CORES:
                out[f"{core}_{tool}"] = hdl.known_answers(core, tool, 20 if rep.quick else 286)
                rep.say(f"   {tool}: {out[f'{core}_{tool}']}")
    return out


def first_version(rep: Report) -> dict:
    """Numbers of the course version, read from the files it wrote in December 2026."""
    folder = rep.root / "coursework"
    old = json.loads((folder / "docs" / "img" / "wyniki.json").read_text())
    mask = json.loads((folder / "analysis" / "wyniki_maskowanie.json").read_text())
    same = None
    if hdl.available("iverilog"):
        with tempfile.TemporaryDirectory() as tmp:
            files = hdl.register_traces(Path(tmp))
            same = [hashlib.sha256(f.read_bytes()).hexdigest() for f in files] == [VIVADO_RAW, VIVADO_FIXED]
        rep.say(f"   Icarus repeats the two Vivado files byte for byte: {same}")
    return {
        "vivado_files_repeated_by_icarus": same,
        "traces_for_90_percent": old["sr90"],
        "tvla_max_t_unprotected": mask["bez_ochrony"]["tvla_max_t"],
        "tvla_max_t_masked_python_model": mask["maskowanie"]["tvla_max_t"],
    }


def unprotected(rep: Report) -> dict:
    """How many traces the attack on the unprotected core needs, 100 independent sets of traces per point."""
    sets, length = (100, 20000) if not rep.quick else (10, 5000)
    grid = [n for n in GRID if n <= length]
    device, rng = Device("plain", seed=101), np.random.default_rng(102)
    ct, y = [], []
    for rec in device.random_plaintexts(sets * length):
        ct.append(rec.ciphertext)
        y.append(rec.registers[:, -1])
    ct, y = np.concatenate(ct), np.concatenate(y)
    noisy = np.stack([add_noise(y, s, rng) for s in SIGMAS], 1)
    out: dict = {"sets": sets, "sample": "flip-flops at the last clock edge", "traces_for_90_percent": {}}
    for method, prediction in (("cpa", attack.DISTANCE), ("dpa", attack.single_bit())):
        parts = [slice(i, i + length) for i in range(0, sets * length, length)]
        curve = np.array([attack.rank_curve(ct[p], noisy[p], KEY, prediction, grid, method) for p in parts])
        success = (curve == 0).all(-1).mean(0)  # curve is [sets, grid, sigma, 16]
        rep.curves[f"plain_{method}_success"] = success
        rep.curves[f"plain_{method}_found"] = (curve == 0).sum(-1).mean(0)
        rep.curves[f"plain_{method}_bits"] = attack.remaining_bits(curve.mean(0))
        for i, sigma in enumerate(SIGMAS):
            n = attack.traces_for(success[:, i], grid)
            out["traces_for_90_percent"].setdefault(str(sigma), {})[method] = n
            rep.say(f"   {method} sigma {sigma}: whole key in 90 % of the sets from {n} traces")
    rep.curves["plain_grid"] = np.array(grid)

    # the attacker does not know the right moment and takes the best of all samples
    sets, length = (50, 3000) if not rep.quick else (10, 3000)
    grid = [n for n in GRID if n <= length]
    device, wins = Device("plain", seed=103), np.zeros(len(grid))
    recs = device.random_plaintexts(sets * length)
    ct, y = zip(*((r.ciphertext, r.glitch) for r in recs), strict=True)
    ct, y = np.concatenate(ct), np.concatenate(y)
    for i in range(0, sets * length, length):
        search, start = attack.LastRoundAttack(attack.DISTANCE, y.shape[1]), 0
        for g, n in enumerate(grid):
            search.update(ct[i + start : i + n], y[i + start : i + n])
            start = n
            wins[g] += attack.best_key(search.correlation().max(-1), KEY).key == KEY
    out["all_samples"] = {"samples": int(y.shape[1]), "traces_for_90_percent": attack.traces_for(wins / sets, grid)}
    rep.say(f"   search over {y.shape[1]} samples with glitches: {out['all_samples']['traces_for_90_percent']} traces")
    return out


def last_cycle(rep: Report) -> dict:
    """The attack for a slow oscilloscope: the power of the whole last clock cycle is one sample, without noise."""
    sets, length = (100, 4000) if not rep.quick else (10, 4000)
    grid = [n for n in GRID if n <= length]
    device = Device("plain", seed=104)
    recs = device.random_plaintexts(sets * length)
    ct, y = zip(*((r.ciphertext, r.glitch[:, -device.steps :].sum(1)) for r in recs), strict=True)
    ct, y = np.concatenate(ct), np.concatenate(y)
    parts = [slice(i, i + length) for i in range(0, sets * length, length)]
    curve = np.array([attack.rank_curve(ct[p], y[p], KEY, attack.DISTANCE, grid)[:, 0] for p in parts])
    success = (curve == 0).all(-1).mean(0)
    out = {
        "sets": sets,
        "sample": f"all {device.steps} samples of the last clock cycle added up",
        "success": {str(n): round(float(s), 2) for n, s in zip(grid, success, strict=True) if n >= 500},
        "traces_for_90_percent": attack.traces_for(success, grid),
    }
    rep.say(f"   {out}")
    return out


def leakage_test(rep: Report) -> dict:
    """Fixed against random plaintext and fixed against random key, for every core and power model, without noise."""
    out: dict = {"threshold": tvla.THRESHOLD}
    runs = [(c, t, 200 + i + 10 * (t == "key"), False) for t in ("plaintext", "key") for i, c in enumerate(CORES)]
    for core, target, seed, random_delays in [*runs, ("dom", "plaintext", 230, True)]:
        name = f"{core}_{target}" + ("_random_delays" if random_delays else "")

        def test(core=core, target=target, seed=seed, random_delays=random_delays) -> tuple[int, dict]:
            result = tvla.run(Device(core, seed, random_delays=random_delays), rep.size(102400), target)
            return result.traces, {m: result.tests[m].t() for m in MODELS}

        traces, t = rep.part(f"leakage_{name}", test)
        out[name] = {"traces": traces} | {m: round(float(np.abs(t[m]).max()), 1) for m in MODELS}
        rep.curves |= {f"t_{name}_{m}": t[m] for m in MODELS}
        rep.say(f"   {name}: {out[name]}")
    return out


def measure_profile(device: Device, traces: int) -> attack.InputProfile:
    """Average power for every S-box input, on a chip with the attacker's own key."""
    profile = attack.InputProfile(device.core.window * device.steps)
    for rec in device.random_plaintexts(traces, PROFILE_KEY):
        profile.update(rec.ciphertext, rec.glitch, PROFILE_KEY)
    return profile


def glitch_attack(rep: Report) -> dict:
    """Key recovery from the masked core without registers, through its glitches."""
    device = Device("naive", seed=301)
    profile = rep.part("glitch_profile", lambda: measure_profile(device, rep.size(65536)))
    strength = profile.correlation()
    best = int(strength.argmax())
    table = profile.table()[:, best]
    rep.curves["glitch_profile"], rep.curves["glitch_strength"] = table, strength
    sets, length = (30, 8192) if not rep.quick else (4, 8192)
    grid = [n for n in GRID if n <= length]

    def record() -> list[np.ndarray]:
        recs = Device("naive", seed=302).random_plaintexts(sets * length)
        columns = zip(*((r.ciphertext, r.glitch[:, best], r.registers[:, -1]) for r in recs), strict=True)
        return [np.concatenate(column) for column in columns]

    ct, y, hd = rep.part("glitch_traces", record)
    parts = [slice(i, i + length) for i in range(0, len(ct), length)]
    curve = np.array([attack.rank_curve(ct[p], y[p], KEY, attack.by_value(table), grid)[:, 0] for p in parts])
    success = (curve == 0).all(-1).mean(0)
    rep.curves["naive_grid"], rep.curves["naive_success"] = np.array(grid), success
    rep.curves["naive_bits"] = attack.remaining_bits(curve.mean(0))
    rep.curves["naive_found"] = (curve == 0).sum(-1).mean(0)
    classic = attack.LastRoundAttack(attack.DISTANCE).update(ct, hd).correlation()[:, :, 0]
    out = {
        "profile_traces": profile.n,
        "profile_key": PROFILE_KEY.hex(),
        "sets": sets,
        "cycle": best // device.steps,
        "step": best % device.steps,
        "correlation": round(float(strength[best]), 3),
        "traces_for_90_percent": attack.traces_for(success, grid),
        "register_cpa_bytes_found": attack.best_key(classic, KEY).found,
        "register_cpa_traces": len(ct),
    }
    rep.say(f"   {out}")
    return out


class MillionTraces:
    """State of the long run on the DOM core. It can be stored and continued at any batch."""

    def __init__(self, profile: attack.InputProfile):
        self.device = Device("dom", seed=402)
        self.sample = int(profile.correlation().argmax())
        window = self.device.core.window
        self.tests = {m: tvla.LeakageTest(window * (self.device.steps if m == "glitch" else 1)) for m in MODELS}
        self.first = attack.LastRoundAttack(attack.DISTANCE)
        self.second = attack.LastRoundAttack(attack.DISTANCE)
        self.table = attack.LastRoundAttack(attack.by_value(profile.table()[:, self.sample]))
        self.center: float | None = None
        self.batches = 0
        self.history: list[list[float]] = []

    def batch(self) -> None:
        """Half of the traces with the fixed block for the t-test. The random half also goes to the attacks."""
        rng, block = self.device.rng, np.frombuffer(tvla.FIXED_BLOCK, np.uint8)
        fixed = rng.integers(0, 2, self.device.lanes).astype(bool)
        rec = self.device.encrypt(np.where(fixed[:, None], block, self.device.random_blocks()), KEY)
        for model, test in self.tests.items():
            test.update(rec.power(model), fixed)
        ct, edge = rec.ciphertext[~fixed], rec.registers[~fixed, -1].astype(np.float32)
        self.center = edge.mean() if self.center is None else self.center
        self.first.update(ct, edge)
        self.second.update(ct, -((edge - self.center) ** 2))  # more switching bits in a pair of shares, less variance
        self.table.update(ct, rec.glitch[~fixed, self.sample])
        self.batches += 1

    def note(self) -> tuple[int, float, int]:
        """Add a line to the history: traces, max |t|, bytes found by the second order attack and all 16 ranks."""
        ranks = attack.ranks(self.second.correlation()[:, :, 0], KEY)
        t, traces, found = np.abs(self.tests["glitch"].t()).max(), self.tests["glitch"].traces, (ranks == 0).sum()
        self.history.append([self.second.n, traces, t, found, *ranks])
        return traces, t, found


def dom_core(rep: Report) -> dict:
    """The DOM core with a million noise-free traces: test of first and second order, and three attacks."""
    profile = rep.part("dom_profile", lambda: measure_profile(Device("dom", seed=401), rep.size(1 << 17)))
    run = rep.load("dom_state") or MillionTraces(profile)
    while run.batches < -(-rep.size(1 << 20) // run.device.lanes):
        run.batch()
        if run.batches % 8 == 0:
            traces, t, found = run.note()
            rep.keep("dom_state", run)
            if run.batches % 32 == 0:
                rep.say(f"   {traces} traces: max |t| {t:.2f}, second order {found} of 16 bytes, {run.second.n} traces")
    rep.curves["dom_history"] = history = np.array(run.history)
    for m, test in run.tests.items():
        rep.curves[f"t_dom_million_{m}"], rep.curves[f"t2_dom_million_{m}"] = test.t(), test.t(2)
    whole = attack.traces_for(history[:, 3] / 16, history[:, 0].tolist(), 1.0) if len(history) else None
    return {
        "traces": run.tests["glitch"].traces,
        "first_order": {m: round(float(np.abs(t.t()).max()), 1) for m, t in run.tests.items()},
        "second_order": {m: round(float(np.abs(t.t(2)).max()), 1) for m, t in run.tests.items()},
        "attack_traces": run.first.n,
        "register_cpa_bytes_found": attack.best_key(run.first.correlation()[:, :, 0], KEY).found,
        "profiled_attack_bytes_found": attack.best_key(run.table.correlation()[:, :, 0], KEY).found,
        "second_order_bytes_found": attack.best_key(run.second.correlation()[:, :, 0], KEY).found,
        "second_order_whole_key_from_traces": whole,
    }


def sbox_leakage(netlist: Netlist, traces: int, seed: int, secret: int = 0) -> float:
    """Fixed against random input on one S-box with random LUT delays, max |t| over all samples."""
    rng = np.random.default_rng(seed)
    sim = GateSim(netlist, 512, rng.integers(1, 4, len(netlist.lut_out)))
    stages = len(netlist.ports_in["en"])
    test = None
    for i in range(-(-traces // sim.lanes) + 1):
        fixed = rng.integers(0, 2, sim.lanes).astype(bool)
        x = np.where(fixed, secret, rng.integers(0, 256, sim.lanes)).astype(np.uint8)[:, None]
        mask = rng.integers(0, 256, x.shape, np.uint8)
        steps = []
        for stage in range(stages + 1):
            enable = np.zeros((stages, sim.words), np.uint64)
            enable[stage : stage + 1] = ALL
            inputs = {"en": enable, "z": rng.integers(0, 1 << 64, (18, sim.words), np.uint64)}
            if stage == 0:
                inputs |= {"xa": pack(x ^ mask), "xb": pack(mask)}
            steps.append(sim.clock(inputs).steps)
        power = np.concatenate(steps).T
        if i:  # the first round starts from an empty circuit
            test = test or tvla.LeakageTest(power.shape[1])
            test.update(power, fixed)
    return float(np.abs(test.t()).max())


def exact_check(rep: Report) -> dict:
    """Every wire of the masked S-boxes, all secrets, masks and random bits. Then the same S-boxes under a t-test."""
    out = {}
    traces = rep.size(1 << 21)
    for name in SBOXES:
        netlist = load_sbox(name)
        res = SboxProbe(netlist).check()
        out[name] = {"wires": res.wires, "leaking_settled": len(res.settled), "leaking_with_glitches": len(res.glitch)}
        if name != "sbox_naive":
            out[name]["t_test_random_delays"] = {"traces": traces, "max_t": round(sbox_leakage(netlist, traces, 1), 1)}
        rep.say(f"   {name}: {out[name]}")
    out["dom_core_luts_by_share"] = domains.summary(CORES["dom"].netlist())

    def first_core() -> dict:
        result = tvla.run(Device(FIRST_TRY, seed=240), rep.size(204800))
        return {"traces": result.traces} | {m: round(result.max_t(m), 1) for m in MODELS}

    out["first_try_core_t_test"] = rep.part("first_try", first_core)
    rep.say(f"   the core with sbox_first: {out['first_try_core_t_test']}")
    return out


SECTIONS: dict[str, Callable[[Report], dict]] = {
    "area": area,
    "known_answers": known_answers,
    "first_version": first_version,
    "unprotected": unprotected,
    "last_cycle": last_cycle,
    "leakage_test": leakage_test,
    "glitch_attack": glitch_attack,
    "exact_check": exact_check,
    "dom_core": dom_core,
}
