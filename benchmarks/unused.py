"""Compare matched SDKs on unchanged Native and Web applications on macOS."""
import argparse
from collections import Counter
import json
import platform
import re
import shutil
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

from adapter import HERE, digest
from compiler import measure
from measure import paired
from report import compare
from sdk import Driver

NATIVE = ("plain", "file", "import", "dead", "used")
PACKAGE = ("plain", "permit", "dead", "response")
WEB = ("A02", "U1", "U2", "U3")
LABELS = ("baseline", "target")


def prepare(path, name):
    if name in WEB:
        # Reuse only the Naxus inputs from the frontend suite.
        sys.path.insert(0, str(HERE / "frontend"))
        try:
            from startup_fixtures import prepare as frontend
        finally:
            sys.path.pop(0)
        frontend(path, name, "naxus")
        return
    path.mkdir()
    (path / "naxus.toml").write_text('name = "probe"\nversion = "0.1.0"\nentry = "main.nx"\n')
    if name in ("permit", "response"):
        shutil.copy(HERE / "unused" / (name + ".nx"), path / "main.nx")
        return
    if name != "plain":
        shutil.copy(HERE / "unused" / "optional-feature.nx", path)
    source = ""
    if name in ("import", "dead", "used"):
        source += "import { OptionalFeature } from './optional-feature.nx';\n"
    source += "class App {\n"
    if name in ("dead", "used"):
        source += "  constructor(private extra: OptionalFeature) {}\n"
    if name == "dead":
        source += "  unused(): void { this.extra.connect(); }\n"
    if name == "used":
        source += "  run() { console.log(this.extra.label()); return 0.0; }\n"
    else:
        source += '  run() { console.log("ok"); return 0.0; }\n'
    (path / "main.nx").write_text(source + "}\n")


def libraries(exe):
    text = subprocess.check_output(["otool", "-L", exe], text=True, timeout=30)
    return sorted(line.strip().split(" (compatibility")[0]
                  for line in text.splitlines()[1:] if line.strip())


def scripts(product):
    if not product.is_file():
        raise ValueError(f"missing JS entry: {product}")
    return {str(p.relative_to(product.parent)): digest(p)
            for p in sorted(product.parent.rglob("*")) if p.suffix in (".js", ".mjs") and p.is_file()}


def syntax_counts(output, count):
    row = re.search(rb"^syntax reused (\d+) parsed (\d+)$", output, re.M)
    shared = re.search(rb"^syntax shared (\d+)$", output, re.M)
    if not row:
        raise ValueError(f"missing syntax counts: {output!r}")
    reused, parsed = map(int, row.groups())
    sdk = int(shared[1]) if shared else 0
    if reused + parsed != count or sdk > reused:
        raise ValueError(f"inconsistent syntax counts for {count} inputs: {output!r}")
    return dict(reused=reused, parsed=parsed, sdk=sdk)


def sample(driver, work, name, probe=False):
    web = name in WEB
    product = work / "out/release" / ("main.mjs" if web else "probe")
    metrics = {}
    details = {}
    if probe:
        packages = driver.sdk / "packages"
        lines = subprocess.check_output([driver.sdk / "bin/naxus-compiler", "sources",
                                         work / "main.nx", packages], cwd=work, env=driver.env,
                                        text=True, timeout=120).splitlines()
        details["sources"] = [str(Path(p).relative_to(packages if Path(p).is_relative_to(packages) else work))
                              for p in lines]
    for phase in ("build", "hit", "edit"):
        if phase == "edit":
            if web:
                path, old, new = "features/search/search.html", "都市名検索", "都市名を検索"
            elif name == "used":
                path, old, new = "optional-feature.nx", '"used"', '"USED"'
            else:
                path, old, new = "main.nx", '"ok"', '"OK"'
            entry = work / path
            source = entry.read_text()
            if source.count(old) != 1:
                raise ValueError(f"{name}: edit no longer matches {path}")
            entry.write_text(source.replace(old, new))
        command = [driver.binary, "build", "--release"]
        if probe:
            command.append("--explain-cache")
        timing, result = measure(command, work, driver.env, 120)
        if result[0]:
            raise RuntimeError(f"{name} {phase}: {result!r}")
        if probe:
            cache = work / ".naxus/cache/self"
            details[phase] = dict(**syntax_counts(result[1], len(lines)),
                                  syntax_bytes=(cache / "syntax").stat().st_size,
                                  ir=digest(cache / "main.ll"), executable=digest(product))
        metrics[phase + "_ms"] = timing["ms"]
        if phase == "build":
            metrics["compiler_rss_bytes"] = timing["rss_bytes"]
        if web:
            details[phase] = scripts(product)
            if phase == "build":
                metrics["js_bytes"] = sum((product.parent / p).stat().st_size for p in details[phase])
            if phase != "build" and (details["build"] == details[phase]) != (phase == "hit"):
                raise ValueError(f"{name}: stale or unstable JS at {phase}")
        else:
            elapsed, result = measure([product], work, driver.env, 30)
            expected = b"used\n" if name == "used" else b"ok\n"
            if phase == "edit":
                expected = expected.upper()
            if result != (0, expected, b""):
                raise ValueError(f"{name} {phase}: wrong output {result!r}")
            if phase == "build":
                metrics["executable_bytes"] = product.stat().st_size
                details["libraries"] = libraries(product)
                metrics.update(process_ms=elapsed["ms"], runtime_rss_bytes=elapsed["rss_bytes"])
                details["output"] = expected.decode().strip()
    return metrics, details


def checks(data):
    """Thresholds apply between versions, never between different workloads."""
    rows = compare(data)
    target = data["target"]["cases"]
    for name in ("U1", "U2"):
        if name in target:
            for stage in ("build", "hit", "edit"):
                if target[name]["details"][stage] != target["A02"]["details"][stage]:
                    rows.append([name, f"{stage} JS differs from A02", 0, 1, "REVIEW"])
    for name in dict.fromkeys(NATIVE + PACKAGE):
        if name in target:
            for lib in target[name]["details"]["libraries"]:
                if Path(lib).name.startswith("libpq."):
                    rows.append([name, "unreachable libpq linked", 0, 1, "REVIEW"])
    return rows


def execute(args):
    baseline = args.baseline_sdk or args.sdk
    drivers = [Driver(s / "bin/naxus", s) for s in (baseline, args.sdk)]
    data = {"mode": "calibration" if args.calibrate else "comparison", "paired": True,
            "suite": args.suite, "profile": "release", "harness": digest(Path(__file__)),
            "platform": platform.platform(), "runs": args.runs, "warmups": 2,
            "rules": json.loads((HERE / "thresholds.json").read_text()), "inputs": {}}
    for label, driver in zip(LABELS, drivers):
        data[label] = {"sdk": driver.info, "compiler": digest(driver.sdk / "bin/naxus-compiler"), "cases": {}}
    names = {"native": NATIVE, "web": WEB, "all": NATIVE + WEB, "package": PACKAGE}[args.suite]
    with TemporaryDirectory(prefix="naxus-unused-") as folder:
        root = Path(folder).resolve()
        for name in names:
            source = root / name
            prepare(source, name)
            data["inputs"][name] = {str(p.relative_to(source)): digest(p)
                                    for p in sorted(source.rglob("*")) if p.is_file()}
            for driver in drivers:
                driver.samples.clear()
            details = {}

            def run(driver, index):
                side = drivers.index(driver)
                label = LABELS[side]
                work = root / f"{name}-{side}-{index}"
                shutil.copytree(source, work)
                metrics, observed = sample(driver, work, name)
                if observed != details.setdefault(label, observed):
                    raise ValueError(f"{label} {name}: inconsistent artifacts")
                return metrics

            paired(drivers, args.runs, run)
            for label, driver in zip(LABELS, drivers):
                data[label]["cases"][name] = {"samples": dict(driver.samples), "details": details[label]}
                if args.suite == "package":
                    # Keep explanation, hashing and the separate source listing out of the timed pairs.
                    trace = shutil.copytree(source, root / f"{name}-trace")
                    _, record = sample(driver, trace, name, probe=True)
                    details[label].update(record)
                    shutil.rmtree(trace)
            if args.suite == "package":
                before, after = (details[label] for label in LABELS)
                if before["sources"] != after["sources"]:
                    raise ValueError(f"{name}: source closure changed")
                for phase in ("build", "hit", "edit"):
                    for key in ("ir", "executable"):
                        if before[phase][key] != after[phase][key]:
                            raise ValueError(f"{name} {phase}: {key} changed")
            print(name, "build_ms", *(round(median(d.samples["build_ms"]), 3) for d in drivers), flush=True)
    data["summary"] = checks(data)
    data["counts"] = dict(Counter(row[-1] for row in data["summary"]))
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    baseline = parser.add_mutually_exclusive_group(required=True)
    baseline.add_argument("--baseline-sdk", type=Path)
    baseline.add_argument("--calibrate", action="store_true", help="measure the same SDK on both sides")
    parser.add_argument("--suite", choices=("native", "web", "all", "package"), default="all")
    parser.add_argument("--runs", type=int, default=11)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    if args.runs < 5 or args.out.exists():
        parser.error("use at least 5 pairs and a new report path")
    if args.baseline_sdk and args.baseline_sdk.resolve() == args.sdk.resolve():
        parser.error("use --calibrate for the same SDK")
    data = execute(args)
    with args.out.open("x") as report:
        json.dump(data, report, indent=2, sort_keys=True)
    for name, key, before, after, status in data["summary"]:
        if status != "OK":
            print(f"{status} {name} {key}: {before} -> {after}")
    print(data["mode"], data["counts"], args.out)
    return 2 if args.strict and data["counts"].get("REVIEW") else 0


if __name__ == "__main__":
    sys.exit(main())
