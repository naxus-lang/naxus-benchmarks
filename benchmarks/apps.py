"""Paired Release application measurements on Rust and self-hosted Naxus SDKs."""
import argparse
import json
from pathlib import Path
import platform
from statistics import median
import subprocess
import tempfile

from adapter import COMPILER, digest
from app_timing import Timer, elapsed
from compiler import ANSWERS, measure, order, prepare, sample, verify_app
from sdk import Driver


def drivers(rust, naxus):
    pair = {}
    for name, root in (("rust", rust), ("naxus", naxus)):
        driver = Driver(root / "bin/naxus", root)
        version = subprocess.check_output([driver.binary, "--version"], env=driver.env,
                                          text=True, timeout=10).strip()
        if not version.startswith("naxus ") or ("(self-hosted)" in version) != (name == "naxus"):
            raise ValueError(f"unexpected {name} SDK version: {version}")
        driver.info["version"] = version
        pair[name] = driver
    if pair["rust"].info["inputs"] != pair["naxus"].info["inputs"]:
        raise ValueError("SDK runtime, libraries and packages must match")
    if pair["rust"].info["binary_sha256"] == pair["naxus"].info["binary_sha256"]:
        raise ValueError("expected two different compiler binaries")
    return pair


def compare(rust, naxus):
    if not rust or len(rust) != len(naxus):
        raise ValueError("expected matching nonempty samples")
    delta = [n - r for r, n in zip(rust, naxus)]
    mid = median(delta)
    mad = median(abs(x - mid) for x in delta)
    # Screen out clock granularity, small relative effects and inconsistent pairs.
    winner = "unclear"
    consistent = sum(x * mid > 0 for x in delta)
    if (len(delta) >= 5 and consistent * 5 >= len(delta) * 4
            and abs(mid) > max(2 * mad, 0.0001, 0.02 * min(median(rust), median(naxus)))
            and (median(naxus) - median(rust)) * mid > 0):
        winner = "naxus" if mid < 0 else "rust"
    return dict(rust_ms=median(rust), naxus_ms=median(naxus), paired_delta_ms=mid,
                mad_ms=mad, consistent=consistent, winner=winner)


def benchmark(name, index, pair, root, timer, args):
    source = root / "input"
    answer = prepare(args.compiler, name, source)
    case = dict(inputs={str(f.relative_to(source)): digest(f) for f in sorted(source.rglob("*.nx"))},
                expected=ANSWERS[name], builds={}, samples={k: [] for k in pair})
    expected = {}
    programs = {}
    for label in order(list(pair), index):
        work = root / label
        products = {}
        initial = sample(pair[label], work, source, name, args, expected, answer, products)
        case["builds"][label] = {**initial, **products}
        programs[label] = {"process": work / "out/release/probe", "main": timer.link(work)}
    for phase in ("process", "main"):
        for i in range(-args.warmups, args.runs):
            for label in order(list(pair), i + index):
                metrics, result = measure([programs[label][phase]], root / label,
                                          pair[label].env, args.timeout)
                if phase == "process":
                    verify_app(name, result)
                    if i >= 0:
                        case["samples"][label].append(metrics)
                else:
                    duration = elapsed(name, result)
                    if i >= 0:
                        case["samples"][label][i]["main_ms"] = duration
        key = "ms" if phase == "process" else "main_ms"
        case[phase] = compare(*([s[key] for s in case["samples"][k]] for k in ("rust", "naxus")))
    case["peak_rss_bytes"] = {k: max(v["rss_bytes"] for v in rows) for k, rows in case["samples"].items()}
    return case


def main():
    parser = argparse.ArgumentParser()
    for key in ("rust-sdk", "naxus-sdk", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--compiler", type=Path, default=COMPILER)
    parser.add_argument("--cases", nargs="+", choices=sorted(ANSWERS), default=sorted(ANSWERS))
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--warmups", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=120)
    parser.set_defaults(profile="release", repeat_build=False, front_only=False, phases=False)
    args = parser.parse_args()
    if args.out.exists() or args.runs < 1 or args.warmups < 0 or args.timeout < 1:
        parser.error("use a new output path, positive runs and timeout, and nonnegative warmups")
    if len(set(args.cases)) != len(args.cases):
        parser.error("duplicate cases")
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        parser.error("the SDK timer requires macOS arm64")
    pair = drivers(args.rust_sdk, args.naxus_sdk)
    report = dict(platform=platform.platform(), runs=args.runs, warmups=args.warmups,
                  profile=args.profile, drivers={k: d.info for k, d in pair.items()}, cases={})
    with tempfile.TemporaryDirectory(prefix="naxus-apps-") as tmp:
        root = Path(tmp).resolve()
        timer = Timer(pair["rust"].sdk, root)
        for index, name in enumerate(args.cases):
            folder = root / name
            folder.mkdir()
            case = benchmark(name, index, pair, folder, timer, args)
            report["cases"][name] = case
            print(name, *(f"{k} {case[k]['rust_ms']:.6f}/{case[k]['naxus_ms']:.6f} ms {case[k]['winner']}"
                          for k in ("process", "main")), flush=True)
    with args.out.open("x") as out:
        json.dump(report, out, indent=2)


if __name__ == "__main__":
    main()
