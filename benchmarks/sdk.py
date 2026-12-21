"""Paired end-to-end measurements on a supplied SDK or a previous bootstrap driver."""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
import tempfile
from time import perf_counter_ns

from adapter import COMPILER, digest, prebuilt
from measure import paired


def timed(args, work, env):
    start = perf_counter_ns()
    p = subprocess.run(args, cwd=work, capture_output=True, env=env, timeout=120)
    return (perf_counter_ns() - start) / 1e6, p


class Driver:
    def __init__(self, binary, sdk, bootstrap=False):
        self.binary, self.sdk, self.info = prebuilt(binary, sdk, bootstrap)
        self.samples = {}
        self.env = {**os.environ, "NAXUS_SDK": str(self.sdk)}
        self.env.pop("NAXUS_BOOTSTRAP_TRACE", None)

    def sample(self, work, source, expected, release=True):
        work.mkdir()
        shutil.copytree(source, work / "src")
        (work / "naxus.toml").write_text('name = "probe"\nversion = "0.1.0"\n')
        entry = work / "src/main.nx"
        ir = work / "probe.ll"
        flags = ["--release"] if release else []
        if self.info["bootstrap"]:
            compile_args = [entry, self.sdk / "packages", ir]
            build_args = [entry, self.sdk, work / "native", *flags]
            exe = work / "native/naxus"
        else:
            compile_args = [entry, "-o", ir]
            build_args = flags
            exe = work / ("out/release/probe" if release else "out/debug/probe")
        result = {}
        for command, flags in (("compile", compile_args), ("build", build_args)):
            elapsed, p = timed([self.binary, command, *flags], work, self.env)
            if p.returncode:
                raise RuntimeError(f"{source.name} {command}: {p.stdout!r} {p.stderr!r}")
            result[command + "_ms"] = elapsed
        elapsed, p = timed([exe], work, self.env)
        outcome = (p.returncode, p.stdout, p.stderr)
        if p.returncode < 0 or outcome != expected.setdefault("outcome", outcome):
            raise RuntimeError(f"{source.name}: program results differ {outcome!r} {expected!r}")
        result.update(process_ms=elapsed, ir_bytes=ir.stat().st_size, executable_bytes=exe.stat().st_size)
        return result


def main():
    parser = argparse.ArgumentParser()
    for arg in ("compiler-bin", "sdk", "baseline-bin", "baseline-sdk", "out"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--compiler", type=Path, default=COMPILER)
    parser.add_argument("--baseline-bootstrap", action="store_true")
    parser.add_argument("--self-source", type=Path,
                        help="also rebuild this common compiler src directory in Debug")
    parser.add_argument("--runs", type=int, default=7)
    parser.add_argument("--cases", nargs="+", choices=("bench", "numeric", "json-list", "layout"),
                        default=["bench", "numeric", "json-list"])
    args = parser.parse_args()
    if args.runs < 3:
        parser.error("at least three timed pairs are required")
    drivers = [Driver(args.baseline_bin, args.baseline_sdk, args.baseline_bootstrap),
               Driver(args.compiler_bin, args.sdk)]
    report = {"platform": platform.platform(), "runs": args.runs, "warmups": 2,
              "order": ["baseline", "candidate"], "drivers": [d.info for d in drivers], "cases": {}}
    with tempfile.TemporaryDirectory(prefix="naxus-measure-") as d:
        root = Path(d).resolve()
        cases = [(name, args.compiler / "examples" / name, True) for name in args.cases]
        if args.self_source:
            cases.append(("compiler", args.self_source.resolve(strict=True), False))
        for name, source, release in cases:
            expected = {}
            for driver in drivers:
                driver.samples.clear()
            def sample(driver, i):
                return driver.sample(root / f"{name}-{i}-{drivers.index(driver)}", source, expected, release)
            paired(drivers, args.runs, sample)
            summaries = {k: [round(median(item.samples[k]), 4) for item in drivers] for k in drivers[0].samples}
            report["cases"][name] = {
                "profile": "release" if release else "debug",
                "inputs": {str(p.relative_to(source)): digest(p) for p in sorted(source.rglob("*.nx"))},
                "exit": expected["outcome"][0], "medians": summaries,
                "samples": [dict(driver.samples) for driver in drivers],
            }
            print(name, summaries, flush=True)
    with args.out.open("x") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
