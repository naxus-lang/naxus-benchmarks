"""Pair unchanged-link updates from two checked SDK builds, preserving compiler output."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import platform
import runpy
import sys
from tempfile import TemporaryDirectory
import time

from single_presentation import pair
from single_report import percentile

HERE = Path(__file__).resolve().parent
COMPILER = Path(os.environ.get("NAXUS_COMPILER", HERE.parents[2] / "naxus/compiler"))
BOOT = COMPILER / "scripts/bootstrap"
sys.path.insert(0, str(BOOT))
LINKS = runpy.run_path(str(BOOT / "test-route-links.py"))
CASES = ("small", "large", "distinct")
DOM = """(async () => {
 const button = document.querySelector('button'), samples = [];
 for (let i = 1; i <= 40; ++i) {
   const elapsed = await new Promise(resolve => {
     const observer = new MutationObserver(() => {
       const end = performance.now();
       observer.disconnect();
       resolve(end-start);
     });
     observer.observe(button, {subtree:true, childList:true, characterData:true});
     const start = performance.now();
     button.click();
   });
   if (button.textContent !== String(i)) throw Error('counter');
   if (i > 10) samples.push(elapsed);
 }
 return samples;
})()"""
ARM = """(() => {
 const button = document.querySelector('button'), box = button.getBoundingClientRect();
 window.rows = [];
 button.addEventListener('click', e => {
   if (!e.isTrusted) throw Error('input');
   performance.mark('nx-start-'+rows.length);
   const observer = new MutationObserver(() => {
     performance.mark('nx-dom-'+rows.length);
     rows.push([e.timeStamp]);
     observer.disconnect();
   });
   observer.observe(button, {subtree:true, childList:true, characterData:true});
 }, true);
 return [box.x + box.width / 2, box.y + box.height / 2];
})()"""
CATEGORIES = ("devtools.timeline,blink.user_timing,benchmark,cc,viz,input,latencyInfo,"
              "graphics.pipeline,disabled-by-default-devtools.timeline.frame")
EVENTS = {"EventTiming", "Paint", "DrawFrame", "Display::FrameDisplayed",
          "AnimationFrame::Presentation", "AnimationFrame", "PipelineReporter"}
TRAILING_CLICKS = 1


def trace(log, event):
    if event["method"] == "Tracing.tracingComplete":
        log["status"] = event["params"]
    if event["method"] == "Tracing.dataCollected":
        for e in event["params"]["value"]:
            if e["name"] in EVENTS or e["name"].startswith("nx-"):
                if "id" not in e:
                    e["id"] = e.get("id2", {}).get("local")
                log["events"].append(e)


def presented(ev, command, log):
    x, y = ev(ARM)
    warm, count = 3, 10
    # Give the compositor another frame to report the last measured draw.
    # Keep the measured interval fixed even if some frames fail to match.
    for i in range(warm + count + TRAILING_CLICKS):
        if i == warm:
            command("Tracing.start", categories=CATEGORIES, transferMode="ReportEvents", options="record-until-full")
        for kind, buttons in (("mousePressed", 1), ("mouseReleased", 0)):
            command("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", buttons=buttons, clickCount=1)
        time.sleep(.065 + .001 * (7*i % 17))
        assert ev("Number(document.querySelector('button').textContent)") == i + 1
    command("Tracing.end")
    LINKS["until"](lambda: command("Runtime.getIsolateId") and "status" in log)
    rows = ev("rows")
    assert len(rows) == warm + count + TRAILING_CLICKS
    return pair(dict(log=log, id="route", warm=warm, rows=rows[:warm + count]))


def summarize(runs):
    summary = {}
    for key in sorted({row["case"] for row in runs}):
        events = [e for row in runs if row["case"] == key for e in row["observations"]]
        good = [value for status, value in events if status == "ok"]
        summary[key] = dict(total=len(events), failures=len(events)-len(good),
                            status=dict(Counter(status for status, _ in events)),
                            median=percentile(good, 50), p95=percentile(good, 95))
    return summary


def run(args):
    apps = {}
    for case in args.cases:
        def source(path):
            return {str(p.relative_to(path)): p.read_bytes() for p in (path/"src").iterdir()}
        assert source(args.before/case) == source(args.after/case)
        for name, path in (("before", args.before), ("after", args.after)):
            apps[case + "-" + name] = path / case
    log, runs = {}, []
    hashes = {name: hashlib.sha256((app/"out/release/main.mjs").read_bytes()).hexdigest()
              for name, app in apps.items()}
    with TemporaryDirectory() as tmp, LINKS["browser"](
            args.chrome, Path(tmp)/"profile", apps, lambda e: trace(log, e)) as (load, ev, command, requests, messages, errors):
        version = command("Browser.getVersion")["product"]
        discarded = []
        for i in range(args.rounds):
            order = list(apps) if i % 2 == int(args.reverse) else list(reversed(apps))
            for offset in range(0, len(order), 2):
                keys = order[offset:offset+2]
                for attempt in range(10):
                    wall, clock = time.time(), time.monotonic()
                    block = []
                    for key in keys:
                        load(key)
                        assert ev("document.visibilityState === 'visible'")
                        start = requests.copy()
                        if args.trace:
                            log.clear()
                            log["events"] = []
                            events = presented(ev, command, log)
                            observations = [(status, data.get("presentation")) for status, data in events]
                        else:
                            result = command("Runtime.evaluate", expression=DOM, awaitPromise=True, returnByValue=True)
                            assert "exceptionDetails" not in result, result
                            observations = [("ok", v) for v in result["result"]["value"]]
                            assert len(observations) == 30
                        assert not errors and not messages and start == requests, (errors, messages, requests)
                        assert ev("[...document.querySelectorAll('a')].every((a,n)=>a.pathname==='/articles/'+(1+n%100))")
                        public = apps[key] / "out/release/.naxus-web/public"
                        if not public.exists():
                            public = apps[key] / "out/release"
                        sample = dict(case=key, round=i, observations=observations,
                                      modules=[name for _, name, _ in start],
                                      initialBytes=sum((public / name).stat().st_size for _, name, _ in start))
                        if args.trace:
                            sample["stages"] = [{key: data[key] for key in ("inputDelay", "processing", "afterDOM")}
                                                for status, data in events if status == "ok"]
                        block.append(sample)
                    elapsed = time.monotonic() - clock
                    skew = time.time() - wall - elapsed
                    if abs(skew) < 1:
                        runs.extend(block)
                        break
                    # Discard both sides, even when only one browser session slept.
                    discarded.append(dict(round=i, cases=keys, skew=skew))
                    print("clock discontinuity", discarded[-1], flush=True)
                else:
                    raise RuntimeError("cannot get an uninterrupted comparison")
            print("round", i + 1, summarize(runs), flush=True)
    return dict(chrome=version, machine=platform.machine(), os=platform.mac_ver()[0],
                unit="ms", mode="trusted-presentation" if args.trace else "click-dom",
                trailingClicks=TRAILING_CLICKS if args.trace else 0,
                module=hashes, discarded=discarded, runs=runs, summary=summarize(runs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for path in ("before", "after", "chrome", "output"):
        parser.add_argument(path, type=Path)
    parser.add_argument("--rounds", type=int, default=6)
    parser.add_argument("--trace", action="store_true")
    parser.add_argument("--cases", choices=CASES, default=CASES, nargs="+")
    parser.add_argument("--reverse", action="store_true")
    options = parser.parse_args()
    assert __debug__ and not options.output.exists() and options.rounds > 0
    options.output.write_text(json.dumps(run(options), indent=2) + "\n")
