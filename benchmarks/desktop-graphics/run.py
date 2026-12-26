"""Release-only macOS graphics comparison, run from naxus-benchmarks."""
import argparse
import csv
import ctypes
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import time

HERE = Path(__file__).resolve().parent
LEGACY = ["ABC", "CBA", "BCA", "ACB", "CAB", "BAC"]
REGIONS = ["CDE", "DEC", "ECD", "EDC", "CED", "DCE"]
ORDERS = ["ABDC", "BCAD", "CDBA", "DACB"]


def capture(*cmd):
    return subprocess.check_output(cmd, text=True).strip()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(out, binary, name, kind, mode):
    clock = ctypes.CDLL("/System/Library/Frameworks/QuartzCore.framework/QuartzCore").CACurrentMediaTime
    clock.restype = ctypes.c_double
    env = dict(os.environ, NX_TEST=kind, NX_MODE=mode)
    print(name, flush=True)
    with (out / (name + ".csv")).open("x") as log, (out / (name + ".err")).open("x") as err:
        start = clock() * 1000
        code = subprocess.run([binary], env=env, stdout=log, stderr=err, timeout=75).returncode
    (out / (name + ".json")).write_text(json.dumps(dict(start=start, code=code, mode=mode, kind=kind)))
    if code == 4 and name.startswith("observe-") and "OBS_WINDOW_RETAINED" in (out / (name + ".err")).read_text():
        print(name, "window still retained after stream stopped", flush=True)
        return
    if code:
        raise RuntimeError((out / (name + ".err")).read_text())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--measure", action="store_true")
    parser.add_argument("--regions", action="store_true", help="compare C/D/E")
    args = parser.parse_args()
    modes = "CDE" if args.regions else "ABCD"
    order_set = REGIONS if args.regions else ORDERS
    os.environ.pop("NX_OBSERVE", None)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    sdk = Path(os.environ["NAXUS_SDK"]).resolve()
    subprocess.run(["shasum", "-a", "256", "--quiet", "-c", "SHA256SUMS"], cwd=sdk, check=True)
    env = dict(modes=modes, sdk=digest(sdk / "bin/naxus-compiler"), version=capture(sdk / "bin/naxus", "--version"),
               benchmarks=capture("git", "rev-parse", "HEAD"), os=capture("sw_vers"),
               arch=platform.machine(), power=capture("pmset", "-g", "batt"),
               displays=capture("system_profiler", "SPDisplaysDataType"),
               clang=capture("xcrun", "clang", "--version"),
               files={p.name:digest(p) for p in HERE.iterdir() if p.is_file()})
    (out / "environment.json").write_text(json.dumps(env, indent=2))
    build = out / "build"
    log = capture("bash", HERE / "build.sh", build)
    (out / "build.log").write_text(log)
    if any(s in log.lower() for s in ("webkit", "javascriptcore", "libnode", "chromium", "screencapturekit")):
        raise RuntimeError(log)
    binary = build / "out/release/desktop-graphics"
    run(out, binary, "verify", "verify", "A")
    for mode in modes:
        run(out, binary, "life-" + mode, "life", mode)
    if args.measure:
        for kind, orders in (("timing", order_set * 2), ("memory", order_set)):
            for i, order in enumerate(orders):
                for mode in order:
                    time.sleep(.35)
                    name = f"{kind}-{i}-{mode}"
                    run(out, binary, name, kind, mode)
                    with (out / (name + ".csv")).open() as f:
                        next(f)
                        rows = list(csv.DictReader(f))
                    hidden = sum(r["visible"] == "0" for r in rows)
                    print(f"  {len(rows)} frames, {hidden} occluded", flush=True)
        (out / "power-end.txt").write_text(capture("pmset", "-g", "batt"))


if __name__ == "__main__":
    main()
