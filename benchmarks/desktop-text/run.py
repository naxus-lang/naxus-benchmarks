"""Build a private copy, then run a hidden reference check before any manual trial."""
import argparse
import os
from pathlib import Path
import subprocess

from check import read, verify

HERE = Path(__file__).resolve().parent


def run(dest, case):
    mode = "auto" if case == "auto" else "manual"
    trace = dest / (case + ".jsonl")
    env = dict(os.environ, NX_MANUAL="1" if mode == "manual" else "0")
    with trace.open("xb") as output, trace.with_suffix(".err").open("xb") as error:
        result = subprocess.run(["out/release/desktop-text"], cwd=dest, env=env,
                                stdout=output, stderr=error, timeout=30 if mode == "auto" else None)
    trace.with_suffix(".status").write_text(str(result.returncode) + "\n")
    result.check_returncode()
    verify(read(trace), case)
    print("PASS", case, trace, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dest", type=Path, help="new directory under out/")
    parser.add_argument("--manual", choices=["gap", "end"])
    args = parser.parse_args()
    os.umask(0o077)
    dest = args.dest.resolve()
    subprocess.run(["bash", str(HERE / "build.sh"), str(dest)], check=True)
    run(dest, "auto")
    if args.manual:
        print("Test text only. Editing and composition are logged.", flush=True)
        run(dest, args.manual)
        print("Check the position of both candidate panels and any duplicate input visually.")


if __name__ == "__main__":
    main()
