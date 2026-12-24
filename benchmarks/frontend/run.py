"""M26.4.1 correctness only. No timings or rankings."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import tempfile
import uuid

from build import COMPILER, HERE, ROOT, naxus, other
from debug import replay

TARGETS = ("naxus", "angular", "vanilla")


def output(*command, cwd=HERE, timeout=60):
    p = subprocess.run(command, cwd=cwd, text=True, capture_output=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout or str(p.returncode))[:1200])
    return p.stdout.strip()


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def source_info(path):
    return dict(head=output("git", "rev-parse", "HEAD", cwd=path),
                dirty=bool(output("git", "status", "--porcelain", cwd=path)))


def snippet(shared, case, spec, directory):
    files = {p.name: str(p) for p in directory.iterdir() if p.is_file()}
    digest = sha(directory / "main.mjs") if directory.parent.name == "naxus" else None
    args = ", ".join(json.dumps(arg) for arg in [case, spec, files, digest])
    return ("async page => {\n" + shared + (HERE / "playwright.js").read_text() +
            f"\nreturn run(page, {args});\n}}")


def browser_cases(directory, specs, shared, rows):
    session = "-s=nx" + uuid.uuid4().hex[:10]
    def cli(*args):
        return output("playwright-cli", session, *args, cwd=directory)
    cli("open", "--browser=chrome")
    try:
        for case, spec in specs.items():
            script = directory / (case + ".js")
            script.write_text(snippet(shared, case, spec, directory / spec["page"]))
            try:
                result = json.loads(cli("run-code", "--filename=" + script.name, "--raw"))
                if result["id"] != case or result["status"] not in ("PASS", "FAIL"):
                    raise ValueError("unexpected Playwright CLI result")
                rows[case] = result
            except Exception as error:
                rows[case] = {"status": "ERROR", "error": str(error)}
    finally:
        cli("close")


def smoke(directory, rows):
    p = subprocess.run(["node", HERE / "smoke.mjs", directory], text=True,
                       stdout=subprocess.PIPE, timeout=90)
    rows.update(json.loads(p.stdout.splitlines()[-1]))
    if p.returncode and all(r["status"] == "DOM_ONLY" for r in rows.values()):
        raise RuntimeError("smoke runner exited abnormally")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["playwright", "smoke", "debug"], default="playwright")
    parser.add_argument("--sdk", default=os.environ.get("NAXUS_SDK"))
    parser.add_argument("--target", choices=TARGETS, action="append")
    args = parser.parse_args()
    targets = args.target or (["naxus"] if args.mode == "debug" else TARGETS)
    if args.mode == "debug" and targets != ["naxus"]:
        parser.error("debug only supports naxus")
    if "naxus" in targets and not args.sdk:
        parser.error("specify --sdk or NAXUS_SDK")
    if args.mode == "smoke":
        subprocess.run(["node", "--test", "test.mjs"], cwd=HERE, check=True)
    specs = json.loads((HERE / "scenarios.json").read_text())
    shared = (HERE / "scenarios.mjs").read_text().replace("export ", "")
    plans = json.loads(output("node", "debug-plan.mjs"))
    out = ROOT / "out/perf/frontend"
    out.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix=args.mode + "-", dir=out))
    report = run / "result.json"
    (run / "plan.json").write_text(json.dumps(plans, ensure_ascii=False, indent=2))
    sources = [f for folder in (HERE, HERE / "angular", HERE / "vanilla")
               for f in folder.iterdir() if f.is_file()]
    data = dict(mode=args.mode, os=platform.platform(), arch=platform.machine(),
                node=output("node", "--version"), benchmarks=source_info(ROOT),
                inputs={str(f.relative_to(HERE)): sha(f) for f in sorted(sources)},
                targets={}, eligible=[])
    print(report, flush=True)
    ok = True
    for target in targets:
        rows = {}
        entry = data["targets"][target] = {"cases": rows}
        public = run / target
        try:
            if target == "naxus":
                sdk = Path(args.sdk).resolve()
                entry["compiler"] = source_info(COMPILER)
                entry["version"] = output(sdk / "bin/naxus-compiler", "--version")
                entry["sdk"] = naxus(sdk, run / "work", public)
            else:
                other(target, public)
            entry["files"] = {str(f.relative_to(public)): sha(f) for f in sorted(public.glob("*/*")) if f.is_file()}
            if args.mode == "smoke":
                smoke(public, rows)
            elif args.mode == "debug":
                for case, spec in specs.items():
                    try:
                        rows[case] = replay(case, sdk, run / "work" / spec["page"], shared, plans[case])
                    except Exception as error:
                        rows[case] = {"status": "ERROR", "error": repr(error)}
            else:
                version = data["playwright"] = output("playwright-cli", "--version")
                if version != "0.1.27":
                    raise ValueError("expected playwright-cli 0.1.27")
                browser_cases(public, specs, shared, rows)
        except Exception as error:
            ok = False
            entry["error"] = str(error)
            print(target, error)
        for case in specs:
            row = rows.setdefault(case, {"status": "ERROR"})
            expected = [e["args"][0] for e in plans[case] if e["op"] == "check"]
            if row["status"] in ("PASS", "DOM_ONLY") and row.get("steps") != expected:
                row.update(status="ERROR", error="missing or out-of-order checkpoints")
            if row["status"] != ("DOM_ONLY" if args.mode == "smoke" else "PASS"):
                ok = False
            print(target, case, row["status"], row.get("error", ""), flush=True)
        report.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    if args.mode == "playwright" and {"naxus", "angular"} <= set(targets):
        for case in specs:
            results = [t["cases"][case] for t in data["targets"].values()]
            if (all(r["status"] == "PASS" and r.get("browser") for r in results)
                    and len({r["browser"] for r in results}) == 1
                    and not any("error" in t for t in data["targets"].values())):
                data["eligible"].append(case)
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
