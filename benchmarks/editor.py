"""Compare the same stdio LSP binary using either local or external analysis."""
import argparse
import json
import os
from pathlib import Path
import platform
import signal
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from adapter import digest


def fixture(root, size):
    (root / "naxus.toml").write_text('name="editor"\nversion="1"\n')
    main = root / "main.nx"
    sources = []
    for i in range(size):
        (root / f"item{i}.nx").write_text(f'class Item{i} {{ text(): string {{ return "ready"; }} }}\n')
        sources.append(f"import {{ Item{i} }} from './item{i}.nx';")
    sources.extend(["class App {", "  constructor(private item: Item0) {}",
                    "  run() { return this.item.text(); }", "}"])
    main.write_text("\n".join(sources))
    return main


def exercise(server, compiler, entry, samples, *, daemon="off", observe=None, member="text", dependency="item0.nx"):
    env = os.environ.copy()
    env.pop("NAXUS_ANALYZER", None)
    env["NAXUS_DAEMON"] = daemon
    if compiler:
        env["NAXUS_ANALYZER"] = str(compiler)
    root = entry.parent
    uri = entry.as_uri()
    text = entry.read_text()
    pos = {"line": text[:text.index("." + member + "(")].count("\n"),
           "character": len(text[:text.index("." + member + "(")].split("\n")[-1]) + 2}
    seq = 0
    with subprocess.Popen([server], stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=root, env=env) as proc:
        if observe:
            observe(proc.pid)

        def send(method, params, request=False):
            nonlocal seq
            msg = dict(jsonrpc="2.0", method=method)
            if params is not None:
                msg["params"] = params
            if request:
                seq += 1
                msg["id"] = seq
            body = json.dumps(msg).encode()
            proc.stdin.write(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
            proc.stdin.flush()
            if request:
                reply = receive()
                if "error" in reply:
                    raise RuntimeError(reply["error"])
                return reply["result"]

        def receive(notification=None):
            while True:
                length = 0
                while (line := proc.stdout.readline()) != b"\r\n":
                    if not line:
                        raise RuntimeError("server closed unexpectedly")
                    if line.lower().startswith(b"content-length:"):
                        length = int(line.split(b":")[1])
                msg = json.loads(proc.stdout.read(length))
                if notification and msg.get("method") == notification and msg["params"]["uri"] == uri:
                    return msg["params"]
                if not notification and msg.get("id") == seq:
                    return msg

        try:
            send("initialize", dict(capabilities={}, rootUri=root.as_uri()), True)
            send("initialized", {})
            send("textDocument/didOpen", dict(textDocument=dict(uri=uri, text=text, version=1, languageId="naxus")))
            initial = receive("textDocument/publishDiagnostics")
            if initial["diagnostics"]:
                raise RuntimeError(initial)
            query = dict(textDocument=dict(uri=uri), position=pos)
            latency = []
            for i in range(samples + 2):
                start = perf_counter_ns()
                locations = send("textDocument/definition", query, True)
                elapsed = (perf_counter_ns() - start) / 1e6
                if not locations or locations[0]["uri"] != (root / dependency).as_uri():
                    raise RuntimeError(locations)
                if i >= 2:
                    latency.append(elapsed)
            send("shutdown", None, True)
            send("exit", None)
            proc.stdin.close()
            _, status, usage = os.wait4(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
            if proc.returncode:
                raise RuntimeError(proc.returncode)
            return {"median_ms": median(latency), "samples_ms": latency, "ru_maxrss": usage.ru_maxrss}
        finally:
            if proc.returncode is None:
                proc.kill()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("server", type=Path, help="standalone LSP server, outside the SDK")
    parser.add_argument("compiler", type=Path, help="development SDK bin/naxus")
    parser.add_argument("output", type=Path)
    parser.add_argument("--dependencies", type=int, default=32)
    parser.add_argument("--runs", type=int, default=15)
    args = parser.parse_args()
    server = args.server.resolve(strict=True)
    compiler = args.compiler.resolve(strict=True)
    if any((server.parents[1] / f"lib/naxus-editor-{v}").exists() for v in ("v1", "v2")):
        parser.error("a bundled server always selects its own compiler")
    if args.dependencies <= 0 or args.runs <= 0:
        parser.error("use positive counts")
    report = {"platform": platform.platform(), "server": digest(server), "compiler": digest(compiler),
              "dependencies": args.dependencies, "warmups": 2}
    with TemporaryDirectory() as folder:
        entry = fixture(Path(folder).resolve(), args.dependencies)
        for label, binary in (("rust", None), ("naxus", compiler)):
            signal.alarm(120)
            report[label] = exercise(server, binary, entry, args.runs)
            signal.alarm(0)
            print(label, report[label]["median_ms"], "ms", report[label]["ru_maxrss"], "ru_maxrss")
    with args.output.open("x") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
