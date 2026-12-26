"""Independent window stream diagnostic. No image data is saved."""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import time

from run import HERE, ORDERS, REGIONS, capture, digest, run
from summary import PHASE, read, stats


def report(folder):
    order_set = REGIONS[:3] if (folder / "regions").exists() else ORDERS
    trials = {}
    displays = set()
    totals = defaultdict(list)
    coverage = defaultdict(int)
    for i, order in enumerate(order_set):
        for mode in order:
            name = f"observe-{i}-{mode}"
            info, meta, rows = read(folder, name, observation=True)
            displays.add((*meta[1:5],meta[8],*sorted(set(r["scale"] for r in rows))))
            seen = {}
            unmarked = repeats = 0
            size_samples, mismatches = 0, []
            marked = 0
            for line in (folder / (name + ".err")).read_text().splitlines():
                if line.startswith("SIZE "):
                    _, index, stamp, width, height = line.split()
                    n = int(index)
                    if (not 0 <= n < len(rows) or n not in seen
                            or not float(width) > 0 or not float(height) > 0):
                        raise ValueError(("invalid size", name, line))
                    if n >= 277:
                        size_samples += 1
                        if (float(width), float(height)) != (rows[n]["width"], rows[n]["height"]):
                            mismatches.append([n, float(stamp), float(width), float(height)])
                    continue
                if not line.startswith("OBS "):
                    continue
                _, index, stamp = line.split()
                n, ms = int(index), float(stamp)
                if n >= 277 and ms:
                    marked += 1
                if n < 0 or not ms:
                    unmarked += 1
                elif n in seen:
                    repeats += 1
                else:
                    if n >= len(rows) or ms < rows[n]["request"]:
                        raise ValueError(("invalid observation", name, n, ms))
                    seen[n] = ms
            if not seen:
                raise ValueError(("no marked frames", name))
            missing = [n for n in range(len(rows)) if n not in seen]
            trials[name] = dict(exit_code=info["code"], missing=missing, repeats=repeats, unmarked=unmarked)
            if order_set != ORDERS:
                if not size_samples or size_samples != marked:
                    raise ValueError(("missing size", name, size_samples, marked))
                trials[name].update(resize_samples=size_samples, mismatches=mismatches)
            for n, row in enumerate(rows):
                phase = PHASE[int(row["phase"])]
                key = mode + "." + phase
                coverage[key + ".input"] += 1
                if not row["visible"]:
                    coverage[key + ".occluded"] += 1
                if n not in seen:
                    continue
                coverage[key + ".seen"] += 1
                totals[key + ".latency"].append(seen[n] - row["request"])
                if n-1 in seen and rows[n-1]["phase"] == row["phase"]:
                    totals[key + ".interval"].append(seen[n] - seen[n-1])
                if mode == "C":
                    if row["presented"]:
                        totals[key + ".vs_drawable"].append(seen[n] - row["presented"])
                    else:
                        coverage[key + ".zero_despite_observation"] += 1
    if len(displays) != 1:
        raise ValueError(("display changed", displays))
    return dict(display=list(displays), trials=trials, coverage=dict(coverage), metrics={k: stats(v) for k, v in totals.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--regions", action="store_true", help="observe C/D/E")
    opts = parser.parse_args()
    folder = opts.folder.resolve()
    if opts.run:
        folder.mkdir(parents=True, exist_ok=False)
        order_set = REGIONS[:3] if opts.regions else ORDERS
        if opts.regions:
            (folder / "regions").touch()
        os.environ["NX_OBSERVE"] = "1"
        log = capture("bash", HERE / "build.sh", folder / "build")
        (folder / "build.log").write_text(log)
        (folder / "files.json").write_text(json.dumps({p.name: digest(p) for p in HERE.iterdir() if p.is_file()}))
        for i, order in enumerate(order_set):
            for mode in order:
                run(folder, folder / "build/out/release/desktop-graphics",
                    f"observe-{i}-{mode}", "timing", mode)
                time.sleep(.35)
    (folder / "observation.json").write_text(json.dumps(report(folder), indent=2, sort_keys=True))
