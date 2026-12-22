"""macOS development SDK. Repeat identical edits and compare wire output."""
import argparse
import ctypes
import json
import math
import os
from pathlib import Path
import platform
import runpy
import signal
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
import threading
from time import perf_counter_ns

from adapter import COMPILER, compiler_sources, digest
from editor import exercise, fixture


def summary(values):
    return dict(median=median(values), p95=sorted(values)[math.ceil(len(values)*.95)-1], samples=values)


def measure(sdk, entry, target, edits, root, runs):
    session = runpy.run_path(str(COMPILER / "scripts/bootstrap/test-daemon.py"))["Session"]
    overlay = root / "overlay"
    data = {mode: {k: [] for k in ("cold", *edits)} for mode in ("off", "fresh", "reuse")}
    stats = {k: [] for k in edits}
    workers = {}
    overlay.write_text(edits["same"])
    for mode in ("fresh", "reuse"):
        workers[mode] = session(sdk, *(["--reuse"] if mode == "reuse" else []))
        workers[mode].run("editor", entry, "diagnostics", 0, target, overlay)
    for i in range(runs):
        for edit, text in [("cold", edits["same"]), *edits.items()]:
            overlay.write_text(text if edit in ("same", "cold", "undo") else text + f"\n// revision {i}\n")
            args = ("editor", entry, "diagnostics", 0, target, overlay)
            expected = None
            modes = list(data)
            for mode in modes[i%3:] + modes[:i%3]:
                start = perf_counter_ns()
                if mode == "off":
                    p = subprocess.run([sdk / "bin/naxus-editor", *map(str, args)],
                                       capture_output=True, timeout=30)
                    result = (p.returncode, p.stdout)
                else:
                    if edit == "cold":
                        worker = session(sdk, *(["--reuse"] if mode == "reuse" else []))
                    else:
                        worker = workers[mode]
                    result = worker.run(*args)
                elapsed = (perf_counter_ns() - start) / 1e6
                if expected is None:
                    expected = result
                if expected != result or (edit in ("cold", "same", "undo") and result[0]):
                    raise ValueError((mode, edit, result[0], result[1][-300:]))
                data[mode][edit].append(elapsed)
                if mode != "off":
                    if edit == "cold":
                        worker.close()
                    elif mode == "reuse":
                        if int(worker.misses) != int(edit in ("body", "public")):
                            raise ValueError((edit, worker.hits, worker.misses))
                        stats[edit].append([int(worker.hits), int(worker.misses)])
    for worker in workers.values():
        worker.close()
    return dict(ms={mode: {k: summary(v) for k,v in rows.items()} for mode, rows in data.items()},
                reused_parsed=stats)


def memory(pid, stop, samples):
    lib = ctypes.CDLL("/usr/lib/libproc.dylib")
    children = (ctypes.c_int * 32)()
    info = (ctypes.c_uint64 * 32)()
    while not stop.is_set():
        count = lib.proc_listchildpids(pid, children, ctypes.sizeof(children))
        total = 0
        for p in [pid, *children[:max(0, count)]]:
            if p and lib.proc_pidinfo(p, 4, 0, info, ctypes.sizeof(info)) > 0:
                total += info[1]
        if total:
            samples.append(total)
        stop.wait(.0005)


def lsp(sdk, entry, runs, **query):
    results = {}
    for mode in ("off", "fresh", "reuse"):
        server = sdk / "bin/naxus-lsp"
        times = exercise(server, None, entry, runs, daemon=mode, **query)
        samples = []
        stop = threading.Event()
        threads = []

        def observe(pid):
            threads.append(threading.Thread(target=memory, args=(pid, stop, samples)))
            threads[-1].start()

        try:
            exercise(server, None, entry, max(runs, 100), daemon=mode, observe=observe, **query)
        finally:
            stop.set()
            for thread in threads:
                thread.join()
        if not samples:
            raise RuntimeError("cannot read parent + child RSS")
        results[mode] = dict(ms=summary(times["samples_ms"]), rss_bytes=samples)
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("sdk", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--runs", type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.runs <= 63:
        parser.error("use 1..63 runs to stay within one cache generation")
    sdk = args.sdk.resolve()
    os.environ.pop("NAXUS_SDK", None)
    report = dict(platform=platform.platform(), runs=args.runs,
                  files={p.name:digest(p) for p in (sdk / "bin").iterdir()})
    with args.output.open("x") as output:
        for size in (1, 32, 128, 512, "compiler"):
            signal.alarm(600)
            with TemporaryDirectory() as folder:
                root = Path(folder).resolve()
                if size == "compiler":
                    entry = compiler_sources(COMPILER) / "main.nx"
                    target = entry.parent / "native/host.nx"
                    saved = target.read_text()
                    edits = dict(same=saved, body=saved.replace("return nx_bootstrap_fs", "return 0 + nx_bootstrap_fs", 1),
                                 public=saved.replace("exists(path: string)", "exists(path: int)"))
                else:
                    entry = fixture(root, size)
                    target = root / "item0.nx"
                    saved = target.read_text()
                    edits = dict(same=saved, body=saved.replace("ready", "changed"),
                                 public=saved.replace('string { return "ready";', 'int { return 1;'))
                edits["undo"] = saved
                result = measure(sdk, entry, target, edits, root, args.runs)
                if size == "compiler":
                    result["definition"] = lsp(sdk, entry, args.runs, member="run", dependency="cli/cli.nx")
                else:
                    result["definition"] = lsp(sdk, entry, args.runs)
                report[str(size)] = result
                print(size, {k:round(v["same"]["median"],3) for k,v in result["ms"].items()}, flush=True)
                output.seek(0)
                json.dump(report, output, indent=2)
                output.flush()
            signal.alarm(0)


if __name__ == "__main__":
    main()
