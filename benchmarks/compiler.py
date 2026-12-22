"""Compare compiler SDKs on identical clean projects, including per-process peak RSS."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
from statistics import median
import subprocess
import tempfile
from time import perf_counter_ns

from adapter import COMPILER, compiler_sources, digest
from sdk import Driver
from stress_inputs import graph, graph_answer


HERE = Path(__file__).resolve().parent
ANSWERS = json.loads((HERE / "answers.json").read_text())
APPS = tuple(name for name in ANSWERS if (HERE / "apps" / name / "main.nx").is_file())
EXAMPLES = tuple(name for name in ANSWERS if name not in APPS + ("compute", "rows"))
GENERATED = ("compute", "rows", "fan32", "fan128", "balanced32", "balanced128", "balanced512")


def prepare(repo, name, source):
    if name in APPS:
        shutil.copytree(HERE / "apps" / name, source)
        return None
    if name in EXAMPLES or name == "compiler":
        folder = compiler_sources(repo) if name == "compiler" else repo / "examples" / name
        shutil.copytree(folder, source)
        return None
    source.mkdir()
    if name.startswith(("fan", "balanced")):
        balanced = name.startswith("balanced")
        count = int(name[len("balanced" if balanced else "fan"):])
        graph(source, "naxus", count, "fan", balanced=balanced)
        return graph_answer(count, "fan", "clean")
    if name not in ("compute", "rows"):
        raise ValueError(f"unknown input: {name}")
    if name == "compute":
        # 512 full periods plus 321 steps, so the result does not depend on timing.
        (source / "main.nx").write_text("""class App {
  run() {
    let x = 7;
    for (let i = 0; i < 33554753; i = i + 1) {
      x = (x * 25173 + 13849) & 65535;
    }
    console.log(x);
    return 0.0;
  }
}
""")
        return "4396"
    (source / "row.nx").write_text("struct Row { id: int; }\n")
    (source / "main.nx").write_text("""import { Row } from './row.nx';
class App {
  run() {
    let rows = new List<Row> {};
    for (let i = 0; i < 524288; i = i + 1) {
      rows.add(new Row { id: i });
    }
    let total = 0;
    for (let i = 0; i < rows.length(); i = i + 1) {
      total = total + rows[i].id;
    }
    console.log(total);
    return 0.0;
  }
}
""")
    return str(524288 * 524287 // 2)


def verify_app(name, outcome):
    status, output = ANSWERS[name]
    if outcome != (status, output.encode(), b""):
        raise RuntimeError(f"{name}: expected exit {status}, output {output!r} and no stderr, got {outcome!r}")


def timeout(*_):
    raise TimeoutError("child exceeded the benchmark time limit")


def measure(args, work, env, limit):
    # Regular files avoid pipe backpressure. Reap this PID exactly once. RUSAGE_CHILDREN
    # would retain a high-water mark from earlier invocations of other compilers.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        start = perf_counter_ns()
        with subprocess.Popen(args, cwd=work, env=env, stdout=out, stderr=err,
                              start_new_session=True) as p:
            previous = signal.signal(signal.SIGALRM, timeout)
            try:
                signal.alarm(limit)
                _, status, usage = os.wait4(p.pid, 0)
                p.returncode = os.waitstatus_to_exitcode(status)
                elapsed = (perf_counter_ns() - start) / 1e6
            except BaseException:
                if p.returncode is None:
                    try:
                        os.killpg(p.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                raise
            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, previous)
        out.seek(0)
        err.seek(0)
        metrics = {"ms": elapsed, "user_ms": usage.ru_utime * 1000, "system_ms": usage.ru_stime * 1000,
                   "rss_bytes": usage.ru_maxrss * (1 if platform.system() == "Darwin" else 1024)}
        return metrics, (p.returncode, out.read(), err.read())


def order(labels, index):
    # Rotate the first driver and reverse direction after each complete rotation.
    offset = index % len(labels)
    cycle = labels[offset:] + labels[:offset]
    return cycle if (index // len(labels)) % 2 == 0 else cycle[::-1]


def phase_times(stdout, stderr):
    """Parse one serial compile. Stage 0 reports resolve separately."""
    phases = {}
    stage0 = None
    for line in (stdout.splitlines() + stderr.splitlines()):
        rust = re.fullmatch(rb"timing (load|resolve|check|emit) ([0-9]+) us", line)
        naxus = re.fullmatch(rb"timing (load|check|emit) ns ([0-9]+)", line)
        match = rust or naxus
        if not match:
            continue
        if stage0 is not None and stage0 != bool(rust):
            raise ValueError("mixed compiler timing formats")
        stage0 = bool(rust)
        name = match[1].decode()
        if name in phases:
            raise ValueError(f"duplicate timing for {name}")
        phases[name] = int(match[2]) / (1000 if rust else 1_000_000)
    required = {"load", "check", "emit"}
    if stage0:
        required.add("resolve")
    if not required <= phases.keys():
        raise ValueError(f"missing compiler phases, got {sorted(phases)}")
    # Compute per sample before aggregating. Keep check alone for the
    # stricter comparison against the Rust checker excluding resolution.
    phases["analysis"] = phases.get("resolve", 0) + phases["check"]
    return {"phase_" + k + "_ms": v for k, v in phases.items()}


def sample(driver, folder, source, name, args, expected, answer, products=None):
    folder.mkdir()
    shutil.copytree(source, folder / "src")
    target = "naxus" if name == "compiler" else "probe"
    (folder / "naxus.toml").write_text(f'name = "{target}"\nversion = "0.1.0"\nentry = "src/main.nx"\n')
    entry = folder / "src/main.nx"
    ir = folder / "app.ll"
    exe = folder / "out" / args.profile / target
    metrics = {}

    def run(phase, command):
        values, outcome = measure(command, folder, driver.env, args.timeout)
        if outcome[0] < 0 or (command[0] == driver.binary and outcome[0]):
            raise RuntimeError(f"{name} {phase}: {outcome!r}")
        metrics.update({phase + "_" + k: v for k, v in values.items()})
        return outcome

    run("check", [driver.binary, "check", entry])
    run("compile", [driver.binary, "compile", entry, "-o", ir])
    metrics["ir_bytes"] = ir.stat().st_size
    if args.phases:
        # Keep the CLI timings above free of instrumentation.
        timed = folder / "timed.ll"
        _, (status, stdout, stderr) = measure(
            [driver.binary, "compile", entry, "--timings", "-o", timed],
            folder, driver.env, args.timeout)
        if status or digest(timed) != digest(ir):
            raise RuntimeError(f"{name}: instrumented compile failed or changed IR: {stderr!r}")
        metrics.update(phase_times(stdout, stderr))
    if not args.front_only:
        build = [driver.binary, "build"] + (["--release"] if args.profile == "release" else [])
        program = [exe] + (["--version"] if name == "compiler" else [])
        run("build", build)
        metrics["executable_bytes"] = exe.stat().st_size
        outcome = run("run", program)
        if name in ANSWERS:
            verify_app(name, outcome)
        if answer is not None and outcome != (0, (answer + "\n").encode(), b""):
            raise RuntimeError(f"{name}: expected {answer!r}, got {outcome!r}")
        if outcome != expected.setdefault("result", outcome):
            raise RuntimeError(f"{name}: different exit status, stdout or stderr: {outcome!r}")
        if run("warm", program) != outcome:
            raise RuntimeError(f"{name}: output changed on second launch")
        # Hash after both launches so reading the file does not warm the first run.
        if products is not None:
            products["executable_sha256"] = digest(exe)
        # Measure an unchanged rebuild separately from the clean native build.
        if args.repeat_build:
            run("repeat", build)
            if run("rerun", program) != outcome:
                raise RuntimeError(f"{name}: output changed after rebuilding")
            if products is not None:
                products["repeat_sha256"] = digest(exe)
    if products is not None:
        products["ir_sha256"] = digest(ir)
    return metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sdk", action="append", required=True, metavar="LABEL=PATH")
    parser.add_argument("--compiler", type=Path, default=COMPILER)
    parser.add_argument("--cases", nargs="+", choices=EXAMPLES + APPS + GENERATED + ("compiler",),
                        default=["bench", "numeric", "json-list", "compute", "rows", "fan32", "fan128"])
    parser.add_argument("--profile", choices=["debug", "release"], default="release")
    parser.add_argument("--front-only", action="store_true")
    parser.add_argument("--repeat-build", action="store_true")
    parser.add_argument("--phases", action="store_true",
                        help="measure compile --timings separately and compare its IR with compile")
    parser.add_argument("--warmups", type=int, default=2)
    parser.add_argument("--runs", type=int, default=9)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.runs < 1 or args.warmups < 0 or args.timeout < 1 or args.out.exists():
        parser.error("use positive runs/timeouts, nonnegative warmups and a new output file")
    if len(args.sdk) < 2 or len(set(args.cases)) != len(args.cases) or args.front_only and args.repeat_build:
        parser.error("use two or more SDKs, distinct cases and compatible build options")
    drivers = {}
    for item in args.sdk:
        label, sep, value = item.partition("=")
        if not sep or not value or not label or label in drivers:
            parser.error("specify each SDK as a unique LABEL=PATH")
        root = Path(value)
        driver = Driver(root / "bin/naxus", root)
        driver.info["binary_bytes"] = driver.binary.stat().st_size
        drivers[label] = driver
    report = {"platform": platform.platform(), "drivers": {k: d.info for k, d in drivers.items()},
              "profile": args.profile, "front_only": args.front_only, "phases": args.phases, "repeat_build": args.repeat_build,
              "runs": args.runs, "warmups": args.warmups, "cases": {}}
    with tempfile.TemporaryDirectory(prefix="naxus-compiler-") as tmp:
        root = Path(tmp).resolve()
        for name in args.cases:
            source = root / name
            answer = prepare(args.compiler, name, source)
            expected = {}
            data = {label: [] for label in drivers}
            products = {label: [] for label in drivers} if name == "compiler" else None
            for i in range(-args.warmups, args.runs):
                for label in order(list(drivers), i):
                    work = root / "project"
                    hashes = {} if products is not None and i >= 0 else None
                    values = sample(drivers[label], work, source, name, args, expected, answer, hashes)
                    if hashes is not None:
                        products[label].append(hashes)
                    if i >= 0:
                        data[label].append(values)
                    shutil.rmtree(work)
            case = {"inputs": {str(p.relative_to(source)): digest(p) for p in sorted(source.rglob("*.nx"))},
                    "samples": data, "medians": {}, "maxima": {}}
            if products is not None:
                case["products"] = products
            if expected:
                status, stdout, stderr = expected["result"]
                case.update(exit=status, stdout_sha256=hashlib.sha256(stdout).hexdigest(),
                            stderr_sha256=hashlib.sha256(stderr).hexdigest())
            for label, samples in data.items():
                case["medians"][label] = {k: median(s[k] for s in samples) for k in samples[0]}
                case["maxima"][label] = {k: max(s[k] for s in samples) for k in samples[0] if k.endswith("_rss_bytes")}
                print(name, label, {k: round(v, 3) for k, v in case["medians"][label].items()
                                    if k.endswith("_ms") and not k.endswith(("_user_ms", "_system_ms"))}, flush=True)
            report["cases"][name] = case
    with args.out.open("x") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
