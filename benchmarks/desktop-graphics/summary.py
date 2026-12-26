"""Verify the operation trace and aggregate raw data. No framework dependencies."""
import csv
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from run import LEGACY, ORDERS, REGIONS

PHASE = ["first", "warm", "edit", "cached", "fresh", "resize", "restore"]
MIB = 1024 ** 2


def expected():
    yield 0, 0, 720, 420, 0
    for i in range(24):
        yield 1, i * 4, 720, 420, 0
    for i in range(36):
        yield 2, 0, 720, 420, 1 - i % 2
    for _ in range(3):
        for y in [*range(0, 96, 6), *range(96, 0, -6)]:
            yield 3, y, 720, 420, 0
    for i in range(120):
        yield 4, 112 + i * 28, 720, 420, 0
    for i in range(12):
        yield 5, 7, 720 - i * 32, 420 - i * 8, 1
    yield 6, 0, 720, 420, 0


def stats(xs):
    if not xs:
        return {"n": 0}
    return dict(n=len(xs), median=statistics.median(xs),
                p95=sorted(xs)[math.ceil(.95 * len(xs)) - 1], max=max(xs))


def read(folder, name, *, observation=False):
    info = json.loads((folder / (name + ".json")).read_text())
    with (folder / (name + ".csv")).open() as f:
        meta = next(f).split()
        rows = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]
    retained = (observation and name.startswith("observe-") and info["code"] == 4
                and "OBS_WINDOW_RETAINED" in (folder / (name + ".err")).read_text())
    if (info["code"] and not retained) or len(rows) != 290 or meta[0] != "META" or info["mode"] != name[-1]:
        raise ValueError(name)
    for i, (row, step) in enumerate(zip(rows, expected())):
        actual = tuple(row[k] for k in ("phase", "offset", "width", "height", "edit"))
        first, last = step[1] // 28, (step[1] + step[3] - 1) // 28
        if (actual != step or row["i"] != i or (row["first"], row["last"]) != (first, last)
                or row["cpu"] < 0 or (i and row["request"] <= rows[i-1]["request"])
                or not all(math.isfinite(x) for x in row.values())):
            raise ValueError((name, i, row))
        if name[-1] in "CDE" and not (row["completed"] and row["gpuEnd"] >= row["gpuStart"] > 0):
            raise ValueError(("missing GPU timing", name, i))
        if name[-1] != "A" and row["built"] + row["hits"] != last - first + 1:
            raise ValueError(("cache", name, i))
        if name[-1] in "CDE" and row["bytes"] != row["built"] * 28 * step[2] * 4 * row["scale"]**2:
            raise ValueError(("bytes", name, i))
        if name[-1] == "E":
            visible = last - first + 1
            if (row["patched"] != row["built"] or not 0 <= row["patched"] <= visible
                    or row["pieces"] != 1 + int(step[1] % (24*28) + step[3] > 24*28)
                    or row["storeBytes"] != 720 * 24 * 28 * 4 * row["scale"]**2
                    or (step[0] == 2 and row["patched"] != 1)
                    or (step[0] == 3 and row["patched"] != 0)
                    or (i == 0 and row["patched"] != 15)):
                raise ValueError(("region cache", name, i))
        if name[-1] in "DE":
            if not row["surfaceID"] or not 1 <= row["surfaces"] <= 4:
                raise ValueError(("invalid surface", name, i))
            if row["presented"] or row["notified"]:
                raise ValueError(("unexpected drawable feedback", name, i))
            if i and row["surfaceID"] == rows[i-1]["surfaceID"]:
                raise ValueError(("reused front", name, i))
            if row["reused"] and (not i or any(rows[i-1][k] != row[k] for k in ("width","height","scale"))):
                raise ValueError(("stale surface", name, i))
    return info, meta, rows


def collect(folder, memory_rounds=None):
    modes = json.loads((folder / "environment.json").read_text()).get("modes", "ABC")
    if modes == "CDE":
        timing, memory = REGIONS * 2, REGIONS
    elif modes == "ABCD":
        timing, memory = ORDERS * 2, ORDERS
    elif modes == "ABC":
        timing, memory = LEGACY, LEGACY[::2]
    else:
        raise ValueError(modes)
    if memory_rounds is not None:
        if not 1 <= memory_rounds <= len(memory):
            raise ValueError("invalid number of complete memory rounds")
        memory = memory[:memory_rounds]
    for name in ["verify"] + ["life-" + m for m in modes]:
        if json.loads((folder / (name + ".json")).read_text())["code"]:
            raise ValueError(("prerequisite failed", name))
    metrics = defaultdict(list)
    trials = {}
    counts = Counter()
    display = set()
    for kind, orders in (("timing", timing), ("memory", memory)):
        for run, order in enumerate(orders):
            caches = {}
            for mode in order:
                name = f"{kind}-{run}-{mode}"
                info, meta, rows = read(folder, name)
                display.add((*meta[1:5], meta[8], *sorted(set(r["scale"] for r in rows))))
                caches[mode] = [(r["built"], r["hits"]) for r in rows]
                values = defaultdict(list)
                hidden = sum(not r["visible"] for r in rows)
                counts[kind + "." + mode + ".hidden"] += hidden
                if kind == "memory":
                    values["steady_MiB"] = [statistics.median(r["rss"] for r in rows
                                                             if r["phase"] in (3, 4)) / MIB]
                    values["peak_MiB"] = [float(meta[7]) / MIB]
                else:
                    start = rows[0]["submit"] - info["start"]
                    if not 0 < start < 15000:
                        raise ValueError(("clock", name, start))
                    if rows[0]["visible"]:
                        values["startup"] = [start]
                    if mode in "CDE":
                        values["metal_setup"] = [float(meta[5])]
                        values["shaders"] = [float(meta[6])]
                        shown = [r for r in rows if r["visible"] and r["presented"] and r["notified"]]
                        if shown:
                            values["first_observed_presentation"] = [shown[0]["presented"] - info["start"]]
                    for i, row in enumerate(rows):
                        phase = PHASE[int(row["phase"])]
                        key = phase + "."
                        counts[mode + "." + key + "frames"] += 1
                        if not row["visible"]:
                            counts[mode + "." + key + "occluded"] += 1
                            continue
                        for field in ("cpu", "period", "raster", "upload", "bytes", "built", "hits", "layouts"):
                            values[key + field].append(row[field])
                        if mode in "CDE":
                            values[key + "gpu"].append(row["gpuEnd"] - row["gpuStart"])
                            values[key + "wait"].append(row["wait"])
                            if mode == "E":
                                for field in ("patched", "pieces", "storeBytes", "reflow"):
                                    values[key + field].append(row[field])
                            if mode in "DE":
                                for field in ("scheduling", "surfaces", "busy", "reused"):
                                    values[key + field].append(row[field])
                                counts[mode + "." + key + "allocations"] += int(not row["reused"])
                            elif not row["notified"] or not row["presented"]:
                                why = "zero" if row["notified"] else "missing"
                                counts[mode + "." + key + why] += 1
                            else:
                                values[key + "to_present"].append(row["presented"] - row["request"])
                        if not i or rows[i-1]["phase"] != row["phase"] or not rows[i-1]["visible"]:
                            continue
                        for field in ("request", "submit", "presented"):
                            if row[field] and rows[i-1][field]:
                                delta = row[field] - rows[i-1][field]
                                if field == "presented" and delta <= 0:
                                    counts[mode + "." + key + "nonincreasing"] += 1
                                values[key + field + "_interval"].append(delta)
                for field, series in values.items():
                    metrics[mode + "." + field].extend(series)
                trials[name] = dict(hidden=hidden, results={k: stats(v) for k, v in values.items()})
            if modes == "CDE":
                if caches["C"] != caches["D"] or caches["D"][:278] != caches["E"][:278]:
                    raise ValueError(("unexpected cache difference", kind, run))
            elif any(caches[m] != caches["B"] for m in modes[2:]):
                raise ValueError(("image cache mismatch", kind, run))
    if len(display) != 1 or len(next(iter(display))) != 6:
        raise ValueError(("display changed", display))
    return dict(display=list(display), counts=dict(counts), trials=trials,
                summary={k: stats(v) for k, v in metrics.items()})


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--memory-rounds", type=int, help="Use an explicit prefix of complete rounds")
    args = parser.parse_args()
    result = collect(args.folder, args.memory_rounds)
    if args.memory_rounds is not None:
        result["memory_rounds"] = args.memory_rounds
    print(json.dumps(result, indent=2, sort_keys=True))
