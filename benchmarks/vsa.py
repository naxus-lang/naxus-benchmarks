"""Check the cost of moving the same work into independent injected features."""
import argparse
import json
import os
import platform
import shutil
import statistics
from pathlib import Path
from tempfile import TemporaryDirectory

from adapter import digest, prebuilt
from app_timing import Timer, elapsed
from compiler import measure, order

CALLS = 8_000_000
ANSWERS = {32: 3953768217, 128: 3978156142}


def layouts(count):
    # Zero features means direct calls within App. Each feature adds one file.
    return [0, 1, 4, count]


def generate(src, count, groups):
    src.mkdir(parents=True)
    imports, fields, methods, calls = [], [], [], []
    width = count // max(groups, 1)
    for group in range(max(groups, 1)):
        owner, field = f"Feature{group}", f"feature{group}"
        body = []
        for j in range(group * width, (group + 1) * width):
            body.append(f"  item{j}(value: int): int {{ return (value * {j+3} + {j*5+1}) % 997; }}")
            receiver = f"this.{field}" if groups else "this"
            calls.append(f"{receiver}.item{j}(x)")
        if groups:
            path = src / "features" / field / f"{field}.nx"
            path.parent.mkdir(parents=True)
            path.write_text("\n".join([f"class {owner} {{", *body, "}", ""]))
            imports.append(f"import {{ {owner} }} from './{path.relative_to(src).as_posix()}';")
            fields.append(f"private {field}: {owner}")
        else:
            methods.extend(body)
    entry = [*imports, "class App {"]
    if fields:
        entry.append("  constructor(" + ", ".join(fields) + ") {}")
    entry.extend([*methods, "  run() {", "    let total = 0;",
                  f"    for (let i = 0; i < {CALLS // count}; i = i + 1) {{",
                  "      let x = (i * 31) % 1009;",
                  "      total = total + " + " + ".join(calls) + ";",
                  "    }", "    console.log(total);", "    return 0.0;", "  }", "}", ""])
    main = src / "main.nx"
    main.write_text("\n".join(entry))
    return main


def verify(count, outcome):
    if outcome != (0, f"{ANSWERS[count]}\n".encode(), b""):
        raise RuntimeError(f"unexpected result for {count} methods: {outcome!r}")


def benchmark(root, binary, sdk, timer, count, runs, warmups):
    groups = layouts(count)
    samples = {g: {"build_ms": [], "process_ms": [], "main_ms": []} for g in groups}
    entries = {g: generate(root / str(g) / "src", count, g) for g in groups}
    products, timed_programs = {}, {}
    # Use fresh output directories. Check every product before reusing the first
    # one for timing, keeping the timer's separate link out of all measurements.
    for i in range(-warmups, runs):
        for g in order(groups, i):
            work = entries[g].parent.parent
            out = work / f"build-{i}"
            metrics, outcome = measure([binary, "build", entries[g], sdk, out, "--release"],
                                       work, os.environ, 120)
            if outcome[0] or outcome[2]:
                raise RuntimeError(f"build of {entries[g]} failed: {outcome!r}")
            exe = out / "naxus"
            sha = digest(exe)
            if g not in products:
                products[g] = {"files": g + 1, "sha256": sha, "bytes": exe.stat().st_size}
                shutil.copyfile(out / "main.ll", work / "app.ll")
                timed_programs[g] = timer.link(work)
            elif products[g]["sha256"] != sha:
                raise RuntimeError(f"non-reproducible Release build for {entries[g]}")
            if i >= 0:
                samples[g]["build_ms"].append(metrics["ms"])
    for i in range(-warmups, runs):
        for g in order(groups, i):
            work = entries[g].parent.parent
            metrics, outcome = measure([work / "build-0/naxus"], work, os.environ, 30)
            verify(count, outcome)
            _, timed = measure([timed_programs[g]], work, os.environ, 30)
            main = elapsed(count, timed, verify)
            if i >= 0:
                samples[g]["process_ms"].append(metrics["ms"])
                samples[g]["main_ms"].append(main)
    for g in groups:
        medians = {k: statistics.median(v) for k, v in samples[g].items()}
        products[g].update(median=medians, samples=samples[g])
        print(count, g + 1, products[g]["bytes"], {k: round(v, 4) for k, v in medians.items()})
    return {"answer": ANSWERS[count], "layouts": [products[g] for g in groups],
            "identical": len({p["sha256"] for p in products.values()}) == 1}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=12)
    parser.add_argument("--warmups", type=int, default=2)
    parser.add_argument("--require-identical", action="store_true")
    args = parser.parse_args()
    if args.runs < 1 or args.warmups < 0 or args.out.exists():
        parser.error("use positive runs, nonnegative warmups and an unused output path")
    binary, sdk, identity = prebuilt(args.sdk / "bin/naxus", args.sdk)
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        timer = Timer(sdk, root)
        cases = {n: benchmark(root / str(n), binary, sdk, timer, n, args.runs, args.warmups)
                 for n in ANSWERS}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x") as out:
        json.dump({"sdk": identity, "platform": platform.platform(), "runs": args.runs,
                   "warmups": args.warmups, "calls": CALLS, "cases": cases}, out, indent=2)
    if args.require_identical and not all(row["identical"] for row in cases.values()):
        raise SystemExit("Release executables differ across layouts")


if __name__ == "__main__":
    main()
