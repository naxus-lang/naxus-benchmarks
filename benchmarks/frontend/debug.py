"""Replay the same plan using only the product's supported browser commands."""
from contextlib import ExitStack
import json
import runpy
import shutil
import sys

from build import COMPILER, HERE, replace

PROBE = {"check", "remember", "synthetic", "evaluate", "compose"}
BUTTONS = {
    "検索条件をクリア": ("#search button", 1),
    "クリア": ("#app app-search button", 0),
    "クラス": ("#app .choices button", 1),
    "紹介": ("#app nav a", 1),
    "ホーム": ("#app nav a", 0),
    "ライトに変更": ("#app app-appearance button", 0),
    "保存": ("form button", 0),
    "リセット": ("form button", 1),
    "読み込み": ("form button", 2),
}


def instrument(app, shared, case, events, number):
    requests = [e for e in events if e["session"] == number and e["op"] in PROBE]
    code = shared + (HERE / "debug-probe.js").read_text()
    code += f"\nattachProbe('{case}',{json.dumps(requests)});"
    html = app / "index.html"
    replace(html, '<script type="module"', '<script>' + code + '</script><script type="module"')


def replay(case, sdk, source, shared, events):
    if not __debug__:
        raise RuntimeError("Debugger client needs Python assertions")
    bootstrap = COMPILER / "scripts/bootstrap"
    sys.path.insert(0, str(bootstrap))
    try:
        api = runpy.run_path(str(bootstrap / "test-browser-debug.py"))
    finally:
        sys.path.pop(0)
    clients, stacks, counters = {}, {}, {}
    steps = []
    with ExitStack() as sessions:
        for event in events:
            n, op, args = (event[k] for k in ("session", "op", "args"))
            if op == "open":
                app = shutil.copytree(source, source.parent / f"{case}-{n}", ignore=shutil.ignore_patterns("out"))
                instrument(app, shared, case, events, n)
                stacks[n] = sessions.enter_context(ExitStack())
                c = clients[n] = stacks[n].enter_context(api["session"](sdk, app))
                c.wait("#probe")
                api["DEBUG"]["parity"](sdk / "bin/naxus", app, api["ENV"], c.port, routing=True)
                counters[n] = 0
                continue
            c = clients[n]
            if op in PROBE:
                counters[n] += 1
                c.act("click", selector="#probe")
                c.wait("#proof", "textEquals", text=f"done{counters[n]}", timeoutMs=5000)
                if op == "check":
                    steps.append(args[0])
                if op == "compose":
                    c.act("compose", selector=args[0], text=args[1])
                    c.act("commit", selector=args[0], text=args[2])
            elif op == "close":
                stacks[n].close()
            elif op == "click":
                selector, index = BUTTONS[args[1]] if len(args) > 1 else (args[0], 0)
                if case == "S06" and selector == "#app nav a":
                    selector = "#app nav button"
                c.act("click", selector=selector, index=index)
            elif op == "fill":
                selector, index = {
                    "form input:not([type=checkbox])": ("form input", 0),
                    "#app li:nth-child(2) input": ("#app li input", 1)
                }.get(args[0], (args[0], 0))
                c.act("fill", selector=selector, index=index, text=args[1])
            elif op == "key":
                selector = "form input" if case == "S04" else "#search input"
                if args[0] in ("Backspace", "Tab"):
                    c.act("press", selector=selector, index=0, key=args[0])
                else:
                    c.act("commit", selector=selector, text=args[0])
            elif op == "select":
                c.act("select", selector="select", option=["", "13", "27"].index(args[0]))
            else:
                raise ValueError(op)
    return {"status": "PASS", "steps": steps}
