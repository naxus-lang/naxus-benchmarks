"""Exercise the verifier with a real, passing trace and corrupt copies."""
import argparse
from copy import deepcopy
from pathlib import Path

from check import events, read, sample, verify


def reject(original, label, mutate, mode="auto"):
    rows = deepcopy(original)
    mutate(rows)
    for n, event in enumerate(rows, 1):
        event["n"] = n
    try:
        verify(rows, mode)
    except ValueError as err:
        print("rejected", label, "-", err)
        return
    raise AssertionError("accepted " + label)


def reject_auto_errors(original):
    verify(original, "auto")
    reject(original, "mode confusion", lambda rows: None, "gap")
    reject(original, "truncated", lambda rows: rows.pop())
    reject(original, "wrong wrap", lambda rows: rows[1]["lines"][0].update(range=[0, 13]))
    reject(original, "bad hit", lambda rows: rows[1]["lines"][1]["points"][0].__setitem__(2, 13))
    reject(original, "affinity", lambda rows: next(
        r for r in rows if r.get("label") == "end").update(affinity="down"))
    reject(original, "selection rect", lambda rows: events(rows, "span")[0]["rects"].pop())
    reject(original, "scroll", lambda rows: sample(rows, "ready")["rect"]["screen"].__setitem__(1, 0))
    reject(original, "zero-length mark", lambda rows: sample(rows, "cancelled").update(marked=[76, 0]))
    reject(original, "lost selection", lambda rows: sample(rows, "selected").update(selected=[76, 0]))
    reject(original, "missing publication", lambda rows: rows.remove(events(rows, "publish")[-1]))
    for name in ["change", "insert", "publish"]:
        def duplicate(rows):
            item = events(rows, name)[-1]
            rows.insert(item["n"], item.copy())
        reject(original, "duplicate " + name, duplicate)


def reject_manual_errors(rows, case):
    verify(rows, case)

    def candidate(trace):
        return next(r for r in events(trace, "query") if r["marked"] == r["requested"] and
                    r["marked"] and r["marked"][1] == 2 and "京都" in r["text"])

    reject(rows, "wrong position case", lambda data: None, "gap" if case == "end" else "end")
    reject(rows, "shifted candidate anchor", lambda data: candidate(data)["window"].__setitem__(1, 0), case)
    reject(rows, "missing actual range", lambda data: candidate(data).update(actual=None), case)
    reject(rows, "duplicate commit", lambda data: data.insert(
        events(data, "publish")[0]["n"], events(data, "publish")[0].copy()), case)
    reject(rows, "lost IME state", lambda data: next(
        r for r in events(data, "sample") if r["marked"]).update(key=False), case)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("trace", type=Path)
    parser.add_argument("--manual", choices=["gap", "end"])
    args = parser.parse_args()
    original = read(args.trace)
    if args.manual:
        reject_manual_errors(original, args.manual)
    else:
        reject_auto_errors(original)
