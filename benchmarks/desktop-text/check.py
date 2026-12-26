"""Compare desktop-text JSONL against the pinned macOS 27.3.1 reference."""
import argparse
import json
from pathlib import Path

SENTENCE = "東京 Tokyo から大阪 Osaka へ移動します。"
BODY = (SENTENCE + "\n") * 2 + "次の停車駅 Next stop は  です。"
REPLACED = "東京 京都 Kyoto へ移動します。"


def body(word):
    return BODY.replace("  ", f" {word} ")


def require(ok, *context):
    if not ok:
        raise ValueError(" ".join(map(str, context)))


def near(actual, expected, label):
    require(len(actual) == len(expected) and
            all(abs(x - y) <= .01 for x, y in zip(actual, expected)),
            label, actual, "expected", expected)


def events(rows, name):
    return [r for r in rows if r["event"] == name]


def single(rows, name):
    require(len(rows) == 1, name, "count", len(rows))
    return rows[0]


def sample(rows, label):
    return single([r for r in events(rows, "sample") if r["label"] == label], label)


def check_layout(layout, text, width):
    reference = json.loads(Path(__file__).with_name("positions.json").read_text())
    positions = reference[str(width)]
    breaks = [0, 14 if width == 160 else 24, 27]
    if text == BODY:
        breaks = [0, 14, 28, 42, 56, 72, 78]
        positions = positions * 2 + reference["destination"]
    require(layout["text"] == text and layout["width"] == width and
            layout["font"] == reference["font"] and layout["size"] == 16 and
            layout["origin"] == [8, 8] and layout["padding"] == 0 and layout["scale"] == 2,
            "layout conditions", layout["n"], layout["font"], layout["scale"])
    lines = layout["lines"]
    require(len(lines) == len(positions), width, "line count", len(lines))
    for i, (line, xs) in enumerate(zip(lines, positions)):
        start, end = breaks[i:i + 2]
        require(line["range"] == [start, end - start] and line["text"] == text[start:end],
                width, "line", i, line["range"], line["text"])
        near(line["used"], [8, 8 + 18*i, xs[-1] - 8, 18], "line bounds")
        points = line["points"]
        last = end - 1 if line["text"].endswith("\n") else end
        indexes = list(range(start, last + 1))
        require([p[0] for p in points] == [p[2] for p in points] == indexes,
                width, "insertion/hit", i, points)
        near([p[1] for p in points], xs, "positions")


def check_rect(r, x, y, width=0, height=18, scroll=0, viewport=176, resolved=None):
    g = r["rect"]
    n = r["n"]
    require(r["scale"] == 2 and r["depth"] == 0, "scale or unfinished input", n)
    near(g["view"], [x, y, width, height], n)
    near(g["viewport"], [0, scroll, viewport, 108], n)
    win = [24 + x, 66 + 108 - (y - scroll) - height, width, height]
    near(g["window"], win, n)
    near(g["screen"], [win[0] + g["origin"][0], win[1] + g["origin"][1], width, height], n)
    requested = r["marked"] or [r["selected"][0], 0]
    require(r["actual"] == (resolved or requested) and r["requested"] == requested and g["hit"] == requested[0],
            n, "range/hit", r["actual"], r["requested"], g["hit"])


def check_geometry(rows, width):
    check_layout(rows[0], SENTENCE, width)
    split, right, last = (14, 152.190, 153.483) if width == 160 else (24, 260.738, 44.934)
    expected = [
        ("start", [0, 0], 8, 8, "down"),
        ("end", [split, 0], right, 8, "up"),
        ("start", [split, 0], 8, 26, "down"),
        ("last", [27, 0], last, 26, "up"),
        ("span", [3, 17], 41.735, 8, None),
        ("insert", [12, 0], 120.595, 8, None),
        ("replaced", [12, 0], 120.595, 8, None),
    ]
    samples = events(rows, "sample")
    require(len(samples) == len(expected), width, "sample count")
    for r, (label, sel, x, y, affinity) in zip(samples, expected):
        text = REPLACED if label in ("insert", "replaced") else SENTENCE
        require(r["label"] == label and r["selected"] == sel and not r["marked"] and
                r["text"] == r["committed"] == text and (not affinity or r["affinity"] == affinity),
                r["n"], label, sel)
        check_rect(r, x, y, viewport=width + 16)
    span = single(events(rows, "span"), "span")
    rects = ([[41.735, 8, 126.265, 18], [8, 26, 49.453, 18]] if width == 160
             else [[41.735, 8, 159.908, 18]])
    require(span["value"] == "Tokyo から大阪 Osaka " and len(span["rects"]) == len(rects),
            "selection", span)
    for actual, expected in zip(span["rects"], rects):
        near(actual, expected, "selection")
    changes = [r for r in rows if r["event"] in ("change", "insert", "publish")]
    require([r["event"] for r in changes] == ["change", "insert", "publish"] and
            all(r["text"] == REPLACED and r["marked"] is None for r in changes) and
            samples[4]["n"] < changes[0]["n"] < changes[-1]["n"] < samples[5]["n"],
            "replacement count/order", width)


def check_setup(rows):
    check_layout(rows[0], BODY, 160)
    before, ready = sample(rows, "beforeScroll"), sample(rows, "ready")
    require(before["n"] < ready["n"], "scroll order")
    for r in [before, ready]:
        require(r["text"] == r["committed"] == BODY and r["selected"] == [74, 0] and
                r["marked"] is None, "initial caret", r["n"])
    check_rect(before, 26.961, 98, height=10)
    check_rect(ready, 26.961, 98, scroll=16)


def check_edits(rows, case):
    check_setup(rows)
    committed = BODY
    for r in rows:
        if r["event"] == "publish":
            require(r["marked"] is None and r["depth"] == 0, r["n"], "premature commit")
            committed = r["text"]
        if "committed" in r:
            require(r["committed"] == committed, r["n"], "commit drift")
    pos = 78 if case == "end" else 74
    kyoto = BODY[:pos] + "京都" + BODY[pos:]
    osaka = BODY[:pos] + "大阪" + BODY[pos:]
    require([r["text"] for r in events(rows, "publish")] == [kyoto, osaka],
            "expected exactly two publications")
    changes = [kyoto, kyoto, osaka] if case == "auto" else [kyoto, osaka]
    require([r["text"] for r in events(rows, "change")] == changes, "raw change order/count")
    require([r["text"] for r in events(rows, "insert")] == changes,
            "insert order/count")
    require(rows[-1]["event"] == "close" and rows[-1]["text"] == osaka and
            rows[-1]["selected"] == [pos + 2, 0] and rows[-1]["marked"] is None, "final editor")
    if case != "auto":
        return check_manual(rows, pos)
    expected = [
        ("mark", "きょうと", [74, 4], [78, 0], 59.095),
        ("mark", "京都", [74, 2], [74, 2], 29.548),
        ("insert", "京都", None, [76, 0], 0),
        ("mark", "京都あ", [76, 1], [77, 0], 14.774),
        ("insert", "京都", None, [76, 0], 0),
        ("cancelled", "京都", None, [76, 0], 0),
        ("selected", "京都", None, [74, 2], 0),
        ("mark", "おおさか", [74, 4], [78, 0], 59.095),
        ("mark", "大阪", [74, 2], [74, 2], 29.548),
        ("insert", "大阪", None, [76, 0], 0),
        ("done", "大阪", None, [76, 0], 0),
    ]
    samples = events(rows, "sample")[2:]
    require(len(samples) == len(expected), "edit sample count")
    for r, (label, word, marked, selected, width) in zip(samples, expected):
        require(r["label"] == label and r["text"] == body(word) and
                r["marked"] == marked and r["selected"] == selected, r["n"], "edit", word)
        x = 26.961 if (marked or selected)[0] == 74 else 56.509
        check_rect(r, x, 98, width, scroll=16)
    order = [r["event"] for r in rows if r["event"] not in ("selection", "query", "sample")]
    require(order == "layout mark mark change insert publish mark change insert mark mark change insert publish close".split(),
            "edit order", order)


def check_manual(rows, pos):
    def edited(word):
        return BODY[:pos] + word + BODY[pos:]

    x, after = (76.083, 105.631) if pos == 78 else (26.961, 56.509)
    caret = [pos + 2, 0]
    order = [r["event"] for r in rows if r["event"] in ("change", "insert", "publish")]
    require(order == ["change", "insert", "publish"] * 2, "manual change order", order)
    pubs = events(rows, "publish")
    first, last = [r["n"] for r in pubs]
    for r in pubs:
        require(r["selected"] == caret and r["focus"] and r["key"], "commit caret", r["n"])
    samples = events(rows, "sample")
    require([r["text"] for r in samples if r["label"] == "insert"] ==
            [edited("京都"), edited("大阪")], "manual insert samples")
    for r in samples[2:]:
        require(r["focus"] and r["key"] and "Japanese" in r["source"], "input context", r["n"])
        if r["label"] == "insert":
            require(r["selected"] == caret and r["marked"] is None and
                    r["text"] == r["committed"], "insert state", r["n"])
            check_rect(r, after, 98, scroll=16)
    cancel = single([r for r in samples if first < r["n"] < last and r["label"] == "mark" and
                     r["text"] == edited("京都") and r["marked"] is None and
                     r["selected"] == caret], "cancel")
    check_rect(cancel, after, 98, scroll=16)
    selected = [r for r in events(rows, "selection") if cancel["n"] < r["n"] < last and
                not r["depth"] and r["text"] == edited("京都") and r["marked"] is None]
    require([r["selected"] for r in selected] == [[pos + 1, 1], [pos, 2]], "Shift-Left twice")
    previous = 0
    for word, start, end, marked, selection, left, width in [
        ("きょうと", 0, first, [pos, 4], [pos + 4, 0], x, 59.095),
        ("京都", 0, first, [pos, 2], [pos, 2], x, 29.548),
        ("京都あ", first, cancel["n"], [pos + 2, 1], [pos + 3, 0], after, 14.774),
        ("おおさか", selected[-1]["n"], last, [pos, 4], [pos + 4, 0], x, 59.095),
        ("大阪", selected[-1]["n"], last, [pos, 2], [pos, 2], x, 29.548),
    ]:
        marks = [r for r in samples if start < r["n"] < end and
                 r["marked"] == marked and r["text"] == edited(word)]
        require(marks and marks[0]["n"] > previous, "missing or out-of-order composition", word)
        previous = marks[0]["n"]
        for r in marks:
            require(r["selected"] == selection,
                    "selection during composition", r["n"])
            # At document end AppKit returned the whole line. In the gap it returned the mark.
            resolved = [72, 6 + len(word)] if pos == 78 else marked
            check_rect(r, left, 98, width, scroll=16, resolved=resolved)
        if word not in ("京都", "大阪"):
            continue
        queries = [r for r in events(rows, "query") if start < r["n"] < end and
                   r["marked"] == r["requested"] == marked and r["text"] == edited(word)]
        require(queries, "no external rectangle query", word)
        for q in queries:
            require(q["actual"] == marks[-1]["actual"], "query range", q["n"])
            for space in ("view", "window", "screen", "viewport"):
                near(q[space], marks[-1]["rect"][space], "query " + space)


def verify(rows, case):
    mode = "auto" if case == "auto" else "manual"
    require([r["n"] for r in rows] == list(range(1, len(rows)+1)), "event sequence")
    require(rows[0] == {"mode": mode, "event": "begin", "n": 1} and
            rows[-1]["event"] == "exit", "mode or incomplete trace")
    for call in ("mark", "insert", "unmark"):
        returns = [r for r in events(rows, call) if r["depth"] == 0]
        snapshots = [r for r in events(rows, "sample") if r["label"] == call]
        require(len(returns) == len(snapshots), call, "completion count")
        for ret, state in zip(returns, snapshots):
            require(ret["n"] < state["n"] and
                    all(ret[k] == state[k] for k in ("text", "marked", "selected")),
                    call, "completion state", ret["n"])
    for name in ["begin", "close", "exit"]:
        single(events(rows, name), name)
    starts = [i for i, r in enumerate(rows) if r["event"] == "layout"]
    require(len(starts) == (1 if mode == "manual" else 3) and starts[0] == 1, "layout count")
    if mode == "auto":
        for a, b, width in zip(starts, starts[1:], [160, 256]):
            check_geometry(rows[a:b], width)
    check_edits(rows[starts[-1]:-1], case)


def read(path):
    with path.open(encoding="utf-8") as f:
        return list(map(json.loads, f))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["auto", "gap", "end"])
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    rows = read(args.trace)
    verify(rows, args.mode)
    if args.mode == "auto":
        print("PASS auto: 160/256 pt, insertion points, wrap affinity, selection, scroll, synthetic editing")
    else:
        print("PASS manual trace only. Confirm physical input and candidate position with the operator.")
    print(len(rows), "events,", len(events(rows, "query")), "external rectangle queries")
