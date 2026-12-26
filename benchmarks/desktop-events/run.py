"""Run in a macOS GUI session. Keep every launch and its logs isolated."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

CASES = {
    "normal": ["complete", "close", "accept"],
    "close": ["close", "accept"],
    "quit": ["quit", "accept"],
    "deny": ["close", "deny", "input", "complete", "close", "accept"],
    "defer": ["quit", "defer", "input", "confirm"],
    "defer-deny": ["quit", "defer", "input", "resume", "complete", "close", "accept"],
    "repeat": ["close", "accept"],
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def lifetime(log, status, count):
    require(status in (0, 2), f"exit {status}")
    rows = re.findall(r"^cycle=(\d+) live_windows=0 live_fields=(\d+) older=(\d+)$", log, re.M)
    require(len(rows) == count and log.count("cleared=1\n") == count, "clear or window")
    live = [int(n) for _, n, _ in rows]
    for i, (cycle, n, older) in enumerate(rows, 1):
        require(int(cycle) == i and 0 <= int(older) <= int(n) <= 1, "field count")
    require(max(live) <= live[0], "retained count grew")
    require("released owner=1 window=1" in log, "owner/window retained")
    end = re.search(r"^end fields=([01]) invalid=0$", log, re.M)
    require(end and int(end[1]) <= live[-1], "invalid final state")
    require(status == 2 * int(end[1]), "inconsistent exit")
    return live, int(end[1])


def check(case, log, status, reference):
    require(status in (0, 2), f"exit {status}")
    count = 15 if case == "repeat" else 1
    sections = log.split("visible=1\n")
    require(len(sections) == count + 1, "window count")
    # AppKit focuses the first field before showing each window. Check the
    # entire trace, including gaps between cycles and the final teardown.
    expected = ["start"]
    cycle = ["focus", "resize", "input", "focus", "input"] + CASES[case]
    expected += cycle * count + ["stopped"]
    require(re.findall(r"^(?:nx|adapter) (.+)$", log, re.M) == expected, "unexpected event sequence")
    require(re.findall(r"^(?:nx|adapter) (?:input|focus)\n(.*)$", log, re.M) ==
            (["first", "a", "second", "b"] + (["bc"] if "input" in CASES[case] else [])) * count,
            "unexpected focus or input")
    require(re.findall(r"^(?:nx|adapter) (.+)$", sections[0], re.M) == ["start", "focus"],
            "unexpected event before display")
    live, end = lifetime(log, status, count)
    require(all(n <= ref for n, ref in zip(live, reference[0])) and end <= reference[1],
            "more detached fields than AppKit")
    for index, section in enumerate(sections[1:], 1):
        body, marker, live = section.partition(f"cycle={index} live_windows=0 live_fields=")
        require(marker, "window retained")
        counts = re.match(r"(\d+) older=(\d+)\n", live)
        require(counts, "missing lifetime counts")
        require(body.count("cleared=1") == 1, "clear count")
        print(case, index, "live_fields=" + live.splitlines()[0])
        require("edited=1 focus=1 resized=1" in body, "controls")
        require(re.findall(r"^(?:nx|adapter) (.+)$", body, re.M) == cycle[1:], "cycle notifications")
        actions = CASES[case]
        require(body.count("duplicate ignored") == int(case.startswith("defer")), "duplicate")
        busy = "complete" not in actions
        closing = body.index(f"closing busy={int(busy)}")
        stopped = body.index("worker stopped")
        require((closing < stopped) == busy, "worker order")
        require(body.count("worker stopped") == 1, "worker count")
        require(body.count("completion suppressed") == int(busy), "late completion")
        require(not re.search(r"^(?:nx |adapter |event=)", body[closing:], re.M), "late delivery")
        require(max(stopped, closing) < body.index("cleared=1") < body.index("closed=1"),
                "clear order")
        ticks = [int(x) for x in re.findall(r"progress=(\d+)", body)]
        require(0 < ticks[0] < ticks[-1], "no concurrent progress")
        if busy:
            require("completion suppressed" in body[stopped:body.index("closed=1")],
                    "worker result out of order")
    require("nx stopped" in log, "SDK did not return")


def launch(dest, case, binary):
    path = dest / (binary + "-" + case + ".log")
    with path.open("w") as stream:
        result = subprocess.run([str(dest / binary)], cwd=dest,
                                env=dict(os.environ, M31_CASE=case),
                                stdout=stream, timeout=180 if case == "manual" else 30)
    return path.read_text(), result.returncode


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--legacy", action="store_true")
    parser.add_argument("--manual", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    dest = Path(tempfile.mkdtemp(prefix="m31-events-")).resolve()
    print(dest, flush=True)
    for name in ("legacy.sh", "adapter.m", "contract.c", "request-quit.m", "control.m",
                 "host.m", "main.nx", "host.nx", "naxus.toml", "build.sh", "exercise.inc"):
        shutil.copyfile(root / name, dest / name)
    shutil.copytree(root / "handler", dest / "handler")
    subprocess.run(["bash", "legacy.sh" if args.legacy else "build.sh"], check=True, cwd=dest)
    binary = "out/release/desktop-events"
    if args.manual:
        log, status = launch(dest, "manual", binary)
        print(log)
        lifetime(log, status, 1)
        return status
    if not args.legacy:
        for flags in ([], ["complete"]):
            subprocess.run([dest / "contract", *flags], check=True, timeout=10)
        print("PASS direct entry, cancellation on error and normal quit", flush=True)
    failed = False
    for case in CASES:
        try:
            control, code = launch(dest, case, "appkit-control")
            count = 15 if case == "repeat" else 1
            require(control.count("edited=1 focus=1 resized=1") == count, "control operation")
            require(control.count("closing busy=1") == (count if "complete" not in CASES[case] else 0),
                    "control completion order")
            reference = lifetime(control, code, count)
            log, status = launch(dest, case, binary)
            if not args.legacy:
                sizes = re.findall(r"^size=530,200 scale=([0-9.]+)$", log, re.M)
                scales = re.findall(r"^scale-change=([0-9.]+)$", log, re.M)
                require(len(sizes) == count and all(float(x) > 0 for x in sizes), "geometry")
                require(scales == [v for x in sizes for v in ("2" if x == "1" else "1", x)],
                        "scale sequence or late scale")
                require(log.count("adapter focus\n") == 2 * count, "adapter callback")
            check(case, log, status, reference)
            print(case, "PASS AppKit", reference[0], "SDK", status, flush=True)
        except (ValueError, subprocess.TimeoutExpired) as error:
            failed = True
            print(case, "FAIL", error, flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
