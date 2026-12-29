from copy import deepcopy
import json
import os
import re
import subprocess
import sys
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import vsa
import unused
from async_languages import CASES, LANGUAGES, parse, render, workload
from adapter import COMPILER, OUTPUT, HERE, compiler_sources, digest, extract_baseline, fingerprint, inputs, prebuilt
from measure import paired
from compiler import ANSWERS, APPS, measure, order, phase_times, prepare, sample, verify_app
from apps import compare as compare_apps, drivers
from app_timing import elapsed
from http_languages import paired_summary, target_summary
from programs import EXT, expected, filename, generate, source
from languages import ALL, STANDARD, FORMATS, commands, display, selection, verify
from toolchains import mise_tools
from stress import cases, reference
from stress_inputs import generics, graph, graph_answer
from perf import validate
from report import compare, markdown, verdict


class UnusedFeatureRegression(unittest.TestCase):
    def test_package_probe_accounts_for_all_sources(self):
        self.assertEqual(unused.syntax_counts(b"syntax reused 0 parsed 2\n", 2),
                         dict(reused=0, parsed=2, sdk=0))
        self.assertEqual(unused.syntax_counts(b"syntax reused 10 parsed 1\nsyntax shared 9\n", 11),
                         dict(reused=10, parsed=1, sdk=9))
        for row in (b"syntax skipped", b"syntax reused 9 parsed 1", b"syntax reused 10 parsed 1\nsyntax shared 11"):
            with self.assertRaises(ValueError):
                unused.syntax_counts(row, 11)

    def reports(self):
        native = {"samples": {"build_ms": [20] * 7, "process_ms": [4] * 7,
                              "runtime_rss_bytes": [65536] * 7, "executable_bytes": [512]},
                  "details": {"libraries": ["libSystem"], "output": "ok"}}
        web = {"samples": {"build_ms": [10] * 7, "js_bytes": [410]},
               "details": {"build": "original", "hit": "original", "edit": "edited"}}
        # U2 can take longer than A02 without a regression between SDKs.
        cases = {"plain": native, "dead": deepcopy(native), "A02": web, "U2": deepcopy(web)}
        cases["U2"]["samples"]["build_ms"] = [15] * 7
        return {"baseline": {"cases": cases}, "target": {"cases": deepcopy(cases)},
                "rules": json.loads((HERE / "thresholds.json").read_text()), "paired": True}

    def test_compare_matched_inputs_and_report_each_metric(self):
        data = self.reports()
        self.assertEqual({row[-1] for row in unused.checks(data)}, {"OK"})
        dead = data["target"]["cases"]["dead"]
        for values in dead["samples"].values():
            values[:] = [x * 2 for x in values]
        dead["details"]["libraries"].append("new.dylib")
        flags = {key for name, key, _, _, status in unused.checks(data)
                 if name == "dead" and status == "REVIEW"}
        self.assertEqual(flags, set(dead["samples"]) | {"libraries +new.dylib"})

    def test_unused_import_cannot_change_js_or_pull_in_libpq(self):
        data = self.reports()
        for side in ("baseline", "target"):
            data[side]["cases"]["plain"]["details"]["libraries"].append("/lib/libpq.5.dylib")
        data["target"]["cases"]["U2"]["details"]["edit"] = "different but same size"
        flags = {key for _, key, _, _, status in unused.checks(data) if status == "REVIEW"}
        self.assertEqual(flags, {"edit JS differs from A02", "unreachable libpq linked"})

    def test_chunks_count_even_if_main_is_unchanged(self):
        with TemporaryDirectory() as tmp:
            entry = Path(tmp) / "main.mjs"
            with self.assertRaises(ValueError):
                unused.scripts(entry)
            entry.write_text("a")
            before = unused.scripts(entry)
            (entry.parent / "chunk.js").write_text("b")
            self.assertNotEqual(before, unused.scripts(entry))

    def test_strict_preserves_report_before_exit(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "report.json"
            cmd = ["unused", "--sdk", "new", "--baseline-sdk", "old", "--strict", "--out", str(out)]
            result = {"mode": "comparison", "counts": {"REVIEW": 1}, "summary": []}
            with patch.object(sys, "argv", cmd), patch.object(unused, "execute", return_value=result), \
                    patch("builtins.print"):
                self.assertEqual(unused.main(), 2)
            self.assertEqual(json.loads(out.read_text()), result)


class VerticalSlices(unittest.TestCase):
    def test_layouts_keep_all_calls_in_order(self):
        with TemporaryDirectory() as tmp:
            for n in vsa.ANSWERS:
                self.assertEqual(vsa.CALLS % n, 0)
                for groups in vsa.layouts(n):
                    src = Path(tmp) / f"{n}-{groups}"
                    main = vsa.generate(src, n, groups).read_text()
                    files = list(src.rglob("*.nx"))
                    self.assertEqual(len(files), groups + 1)
                    self.assertEqual(re.findall(r"item(\d+)\(x\)", main), list(map(str, range(n))))
                    methods = [int(j) for p in files for j in re.findall(r"item(\d+)\(value:", p.read_text())]
                    self.assertEqual(sorted(methods), list(range(n)))
                    self.assertIn(f"i < {vsa.CALLS // n};", main)
                    for path in re.findall(r"from '(.+?)'", main):
                        self.assertTrue((src / path).is_file())

    def test_answers_over_the_input_period(self):
        for n, answer in vsa.ANSWERS.items():
            full, rest = divmod(vsa.CALLS // n, 1009)
            total = 0
            for i in range(1009):
                x = i * 31 % 1009
                total += (full + (i < rest)) * sum(((x + 5) * j + 3 * x + 1) % 997 for j in range(n))
            self.assertEqual(total, answer)
            vsa.verify(n, (0, f"{total}\n".encode(), b""))
            for bad in [(1, b"", b""), (0, b"0\n", b""), (0, f"{total}\n".encode(), b"error")]:
                with self.assertRaises(RuntimeError):
                    vsa.verify(n, bad)


class GeneratedApplications(unittest.TestCase):
    def test_fixtures_and_results(self):
        self.assertEqual(set(APPS), {p.parent.name for p in (HERE / "apps").glob("*/main.nx")})
        with TemporaryDirectory() as tmp:
            for name in APPS:
                folder = Path(tmp) / name
                prepare(Path(tmp), name, folder)
                self.assertTrue((folder / "main.nx").is_file())
                self.assertIn(name, ANSWERS)
        verify_app("bench", (8, b"", b""))
        for wrong in [(0, b"", b""), (8, b"extra", b""), (8, b"", b"error")]:
            with self.assertRaises(RuntimeError):
                verify_app("bench", wrong)
        self.assertEqual(elapsed("arrays", (0, b"7\n8\n", b"main_ns=3100\n")), 0.0031)
        with self.assertRaises(RuntimeError):
            elapsed("bench", (8, b"", b"error\nmain_ns=123\n"))
        with self.assertRaises(RuntimeError):
            elapsed("bench", (0, b"", b"main_ns=123\n"))

    def test_consistent_pairs(self):
        self.assertEqual(compare_apps([9]*5, [7]*5)["winner"], "naxus")
        self.assertEqual(compare_apps([7]*5, [9]*5)["winner"], "rust")
        self.assertEqual(compare_apps([7]*5, [9, 9, 9, 6, 6])["winner"], "unclear")
        self.assertEqual(compare_apps([7]*5, [7.01]*5)["winner"], "unclear")
        self.assertEqual(compare_apps([0.00001]*5, [0.00002]*5)["winner"], "unclear")
        self.assertEqual(compare_apps([1], [2])["winner"], "unclear")
        with self.assertRaises(ValueError):
            compare_apps([1, 2], [1])

    def test_reject_mismatched_sdks(self):
        def sdk(label):
            return SimpleNamespace(binary=label, env={}, info=dict(inputs={"lib": label}, binary_sha256=label))

        with patch("apps.Driver", side_effect=[sdk("a"), sdk("b")]), patch(
                "apps.subprocess.check_output", side_effect=["naxus 1", "naxus 2 (self-hosted)"]):
            with self.assertRaisesRegex(ValueError, "must match"):
                drivers(Path("a"), Path("b"))
        with patch("apps.Driver", return_value=sdk("a")), patch(
                "apps.subprocess.check_output", return_value="naxus 2 (self-hosted)"):
            with self.assertRaisesRegex(ValueError, "unexpected rust"):
                drivers(Path("a"), Path("b"))


class CompilerLayout(unittest.TestCase):
    def test_archive_before_and_after_workspace_move(self):
        for base, source in [(".", "naxus-compiler/src"), ("compiler", "src")]:
            with self.subTest(base=base), TemporaryDirectory() as folder:
                repo = Path(folder) / "repo"
                root = repo / base
                (root / source).mkdir(parents=True)
                (root / source / "main.nx").write_text(source)
                (root / "Cargo.toml").touch()

                def git(*args):
                    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

                git("init", "-q")
                git("add", ".")
                restored = extract_baseline(root, Path(folder), git("write-tree"))
                self.assertTrue((restored / "Cargo.toml").exists())
                self.assertEqual((compiler_sources(restored) / "main.nx").read_text(), source)


class Regression(unittest.TestCase):
    def test_compiler_phases(self):
        rust = b"timing load 710 us\ntiming resolve 500 us\ntiming check 2000 us\ntiming emit 901 us"
        nx = b"timing load ns 0\ntiming check ns 2500000\ntiming emit ns 901000\nelapsed ns 8830000"
        self.assertEqual(phase_times(b"", rust), {
            "phase_load_ms": 0.71, "phase_resolve_ms": 0.5, "phase_check_ms": 2.0,
            "phase_analysis_ms": 2.5, "phase_emit_ms": 0.901})
        self.assertEqual(phase_times(nx, b""), {
            "phase_load_ms": 0, "phase_check_ms": 2.5, "phase_analysis_ms": 2.5,
            "phase_emit_ms": 0.901})
        with self.assertRaises(ValueError):
            phase_times(b"IR cache hit\nelapsed ns 500", b"")
        with self.assertRaises(ValueError):
            phase_times(nx, nx)
        with self.assertRaises(ValueError):
            phase_times(b"", rust.replace(b"timing resolve 500 us", b""))
        with self.assertRaises(ValueError):
            phase_times(nx, b"timing resolve 500 us")

    def test_compiler_instrumentation_checks_ir(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "src"
            source.mkdir()
            driver = SimpleNamespace(binary=root / "bin/naxus", env={})
            args = SimpleNamespace(profile="release", front_only=True, phases=True, timeout=15)
            calls = []

            def fake(command, work, env, limit):
                calls.append(command[1])
                if command[1] == "compile":
                    command[-1].write_bytes(b"altered" if "--timings" in command else b"normal")
                return {"ms": 1}, (0, b"", b"")

            with patch("compiler.measure", fake):
                with self.assertRaisesRegex(RuntimeError, "changed IR"):
                    sample(driver, root / "work", source, "compiler", args, {}, None)
            self.assertEqual(calls, ["check", "compile", "compile"])

    def test_compiler_order_balances_first_and_last(self):
        labels = ["rust", "stage1", "self"]
        series = [order(labels, i) for i in range(6)]
        self.assertEqual(series[:3], [v[::-1] for v in series[3:]])
        for label in labels:
            for i in range(3):
                self.assertEqual(sum(v[i] == label for v in series), 2)
        self.assertEqual(labels, ["rust", "stage1", "self"])

    def test_compiler_measure_isolates_children_and_output(self):
        with TemporaryDirectory() as folder:
            command = [sys.executable, "-c", "import sys; print('x'*100000); sys.exit(8)"]
            stats, result = measure(command, folder, os.environ, 15)
            self.assertEqual(result, (8, b"x" * 100000 + b"\n", b""))
            self.assertGreater(stats["rss_bytes"], 0)
            self.assertGreater(stats["ms"], 0)
            _, result = measure([sys.executable, "-c", "pass"], folder, os.environ, 15)
            self.assertEqual(result, (0, b"", b""))

    def test_compiler_fixtures(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertEqual(prepare(root, "fan32", root / "fan"), str(31 * 9))
            self.assertEqual(len(list((root / "fan").glob("*.nx"))), 33)
            self.assertEqual(prepare(root, "balanced32", root / "balanced"), str(31 * 9))
            entry = (root / "balanced/main.nx").read_text()
            self.assertIn("(this.n2.calc(x) + this.n3.calc(x))", entry)
            self.assertEqual(entry.count(".calc(x)"), 31)
            self.assertEqual(prepare(root, "rows", root / "rows"), "137438691328")
            self.assertEqual(prepare(root, "compute", root / "compute"), "4396")

    def test_compiler_checks_every_launch_including_nonzero_results(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "input"
            source.mkdir()
            driver = SimpleNamespace(binary=root / "bin/naxus", env={})
            args = SimpleNamespace(profile="release", front_only=False, phases=False, repeat_build=True, timeout=15)
            expected = {}

            def fake(command, work, env, limit):
                if command[0] != driver.binary:
                    return {"ms": 1}, (8, b"", b"")
                if command[1] == "compile":
                    command[-1].touch()
                if command[1] == "build":
                    exe = work / "out/release/probe"
                    exe.parent.mkdir(parents=True, exist_ok=True)
                    exe.touch()
                return {"ms": 2}, (0, b"", b"")

            with patch("compiler.measure", fake):
                result = sample(driver, root / "first", source, "bench", args, expected, None)
                self.assertEqual([result[k] for k in ("run_ms", "warm_ms", "rerun_ms")], [1, 1, 1])
                expected["result"] = (8, b"different", b"")
                with self.assertRaisesRegex(RuntimeError, "different exit status"):
                    sample(driver, root / "second", source, "bench", args, expected, None)

    def test_compiler_preserves_clean_and_repeat_product_hashes(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "src"
            source.mkdir()
            driver = SimpleNamespace(binary=root / "bin/naxus", env={})
            args = SimpleNamespace(profile="release", front_only=False, phases=False, repeat_build=True, timeout=15)
            work = root / "project"
            exe = work / "out/release/naxus"
            products = {}

            def fake(command, cwd, env, limit):
                if command[0] == exe:
                    self.assertEqual(command[1:], ["--version"])
                elif command[1] == "compile":
                    command[-1].write_bytes(b"ir")
                elif command[1] == "build":
                    exe.parent.mkdir(parents=True, exist_ok=True)
                    exe.write_bytes(b"repeat" if exe.exists() else b"clean")
                return {"ms": 1}, (0, b"", b"")

            with patch("compiler.measure", fake):
                sample(driver, work, source, "compiler", args, {}, None, products)
                self.assertEqual(products["repeat_sha256"], digest(exe))
                exe.write_bytes(b"clean")
                self.assertEqual(products["executable_sha256"], digest(exe))
                self.assertEqual(products["ir_sha256"], digest(work / "app.ll"))
                args.front_only = True
                args.repeat_build = False
                front = {}
                sample(driver, root / "front", source, "compiler", args, {}, None, front)
                self.assertEqual(front, {"ir_sha256": products["ir_sha256"]})

    rules = json.loads((HERE / "thresholds.json").read_text())

    def test_prebuilt_records_inputs_and_rejects_mixed_sdks(self):
        with TemporaryDirectory() as tmp:
            sdk = Path(tmp) / "SDK"
            for name in ("bin/naxus", "runtime/naxus_rt.c", "lib/libnaxus_llvm.dylib",
                         "packages/@naxus/io/files.nx"):
                path = sdk / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("test")
            binary = sdk / "bin/naxus"
            binary.chmod(0o700)
            first = prebuilt(binary, sdk)[2]
            (sdk / "runtime/naxus_rt.c").write_text("edited")
            second = prebuilt(binary, sdk)[2]
            self.assertNotEqual(first["inputs"], second["inputs"])
            self.assertEqual(first["binary_sha256"], second["binary_sha256"])
            other = Path(tmp) / "old-driver"
            other.write_text("test")
            other.chmod(0o700)
            with self.assertRaises(ValueError):
                prebuilt(other, sdk)
            self.assertTrue(prebuilt(other, sdk, bootstrap=True)[2]["bootstrap"])
            (sdk / "lib/libnaxus_llvm.dylib").unlink()
            with self.assertRaises(ValueError):
                prebuilt(binary, sdk)

    def test_compiler_override_and_output_are_independent(self):
        with TemporaryDirectory() as temp:
            checkout = Path(temp).resolve() / "second checkout"
            result = subprocess.run(
                [sys.executable, "-B", "-c",
                 "from adapter import COMPILER, OUTPUT; print(COMPILER); print(OUTPUT)"],
                cwd=HERE, env={**os.environ, "NAXUS_COMPILER": str(checkout)},
                check=True, capture_output=True, text=True)
            self.assertEqual(result.stdout.splitlines(), [str(checkout), str(HERE.parent / "out/perf")])
            self.assertNotEqual(OUTPUT, COMPILER / "out/perf")

    def test_history_without_checkout(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for suite, data in [
                ("results", dict(id="alpha", target=dict(commit="1991c10"), mode="single", summary=[])),
                ("reactive-languages", dict(id="r1", versions=dict(go="1"), cases=[dict(case="direct", width=1)])),
                ("reactive", dict(median_ns=dict(emit=2))),
                ("async-runtime", dict(cases=dict(timer={}))),
            ]:
                folder = root / suite / "saved"
                folder.mkdir(parents=True)
                (folder / "report.json").write_text(json.dumps(data))
            result = subprocess.run(
                [sys.executable, "-B", HERE / "perf.py", "--history", "--out", root],
                cwd=root, env={**os.environ, "NAXUS_COMPILER": str(root / "missing")},
                check=True, capture_output=True, text=True)
            for line in ["alpha 1991c10 single", "r1 reactive-languages go direct/1",
                         "saved reactive emit", "saved async-runtime timer"]:
                self.assertIn(line, result.stdout)

    def test_optional_tools(self):
        self.assertEqual(mise_tools(["naxus", "rust", "cpp"]), [])
        self.assertEqual(mise_tools(["node"]), ["node@26.15.1"])
        self.assertEqual(mise_tools(["typescript", "node"]), ["npm:typescript@5.9.3", "node@26.15.1"])

    def test_http_joint_targets(self):
        exact = dict(language='Naxus', route='health', clients='128', errors='0',
                     p99_us='1200', req_s='200000', cpu_pct='300')
        rows = [exact, dict(exact, p99_us='1200.1'), dict(exact, req_s='199999'),
                dict(exact, cpu_pct='300.1'), dict(exact, errors='1'), dict(exact, clients='32')]
        result = target_summary(rows, (1.2, 200000, 300))
        self.assertEqual(result[('Naxus', 'health', 128)], (1, 5))
        self.assertEqual(result[('Naxus', 'health', 32)], (1, 1))

    def test_http_pairs(self):
        rows = [dict(route='health', clients='128', language=label, run=i,
                     errors=0, p99_us=value)
                for label, i, value in [('baseline', 1, 2000), ('Naxus', 1, 1500),
                                        ('Naxus', 2, 2400), ('baseline', 2, 2300)]]
        self.assertEqual(list(paired_summary(rows, 2)), [('health', 128, 2150, 1950, 1)])
        for invalid in (rows[:-1], rows + [rows[0]], [dict(rows[0], errors=1), *rows[1:]]):
            with self.assertRaises(ValueError):
                list(paired_summary(invalid, 2))

    def test_async_workloads(self):
        self.assertEqual(workload("immediate", 2)["expected"], [1, 2])
        self.assertEqual(workload("staggered", 2)["expected"], [50, 2757])
        self.assertEqual(workload("staggered", 64)["yields"], 2080)
        self.assertEqual(workload("yield", 64)["yields"], 512)
        self.assertEqual(workload("mapped", 64)["expected"], workload("staggered", 64)["expected"])
        self.assertIn("inputs.map", render("main.nx", workload("mapped", 4), 1, 0))
        for case in CASES:
            spec = workload(case, 4)
            for lang in LANGUAGES:
                text = render(filename(lang, 0), spec, 100, 10)
                self.assertNotIn("@", text)
                self.assertIn(str(spec["expected"][-1]), text)
            self.assertNotIn("@", render("host.c", spec, 100, 10))
        self.assertNotIn("yield", render("main.nx", workload("immediate", 2), 10, 1))

    def test_async_cpp(self):
        self.assertIn("cpp", LANGUAGES)
        for case in CASES:
            spec = workload(case, 2)
            spec["descriptors"] = [7, 11, 13, 19]
            text = render("main.cpp", spec, 12, 3)
            self.assertIn(f"#define CASE_{case.upper()} 1", text)
            self.assertIn(f"i < {spec['limit']};", text)
            if case == "socket":
                self.assertIn("fds[] = {7, 11, 13, 19}", text)

    def test_async_output(self):
        self.assertEqual(parse("42 1234567\n", 42), 1.234567)
        for text in ("42", "42 -1", "41 5", "42 5 junk"):
            with self.assertRaises(RuntimeError):
                parse(text, 42)

    def test_absolute_floor(self):
        self.assertEqual(verdict("full_ms", [1]*11, [1.2]*11, self.rules), "OK")
        self.assertEqual(verdict("full_ms", [100]*11, [104]*11, self.rules), "WARN")
        self.assertEqual(verdict("full_ms", [100]*11, [105]*11, self.rules), "REVIEW")

    def test_noise_and_small_samples(self):
        self.assertEqual(verdict("runtime_ms", [1]*5, [1, 2, 1, 2, 2], self.rules), "RECHECK")
        self.assertEqual(verdict("runtime_ms", [1]*3, [2]*3, self.rules), "RECHECK")
        self.assertEqual(verdict("runtime_ms", [1]*11, [1.001]*11, self.rules), "REVIEW")
        self.assertEqual(verdict("full_ms", [10]*5, [11]*5, self.rules, False), "REVIEW")

    def test_allocations_and_dependencies(self):
        def side(n, names):
            return {"cases": {"bench": {"samples": {"allocations": [n]},
                                        "details": {"undefined": names}}}}
        data = dict(target=side(1, ["foo"]), baseline=side(0, []), paired=True, rules=self.rules)
        self.assertEqual([r[-1] for r in compare(data)], ["REVIEW", "REVIEW"])
        data["target"]["cases"]["bench"]["details"]["output"] = "changed"
        with self.assertRaises(ValueError):
            compare(data)

    def test_history_guard(self):
        with self.assertRaisesRegex(ValueError, "environment"):
            validate({"schema": 1, "environment": "a"}, {"schema": 1, "environment": "b"})

    def test_order_and_warmup(self):
        from types import SimpleNamespace
        a, b = SimpleNamespace(samples={}), SimpleNamespace(samples={})
        order = []
        def sample(side, i):
            order.append(side is a)
            return {"x": i}
        paired([a, b], 2, sample)
        self.assertEqual(order, [True, False, False, True]*2)
        self.assertEqual(a.samples, {"x": [2, 3]})

    def test_report(self):
        target = dict(commit="abc", binary_sha256="hash", cases={
            "bench": dict(samples={"full_ms": [2]}, details={})})
        data = dict(target=target, mode="single", id="abc", runs=1,
                    inputs={"generated": {}}, environment=dict(system="OS", cpu="CPU", clang="CC"))
        data["summary"] = compare(data)
        self.assertIn("| bench | full_ms | — | 2.000 |", markdown(data))

    def test_language_matrix(self):
        self.assertEqual(set(EXT), {"naxus", "rust", "go", "c", "cpp", "typescript", "csharp", "java"})
        self.assertEqual(set(EXT), set(FORMATS))
        self.assertEqual(display("cpp"), "C++")
        cmd, = commands("cpp", HERE, "/usr/bin/clang", None, HERE, False)
        self.assertEqual(cmd, [Path("/usr/bin/clang++"), "-std=c++23", "-O2", "main.cpp", "-o", "App"])

    def test_groups(self):
        self.assertEqual(STANDARD, ("naxus", "c", "cpp", "rust", "go"))
        self.assertEqual(ALL, STANDARD + ("typescript", "csharp", "java"))
        self.assertEqual(selection(False, None), ("standard", STANDARD))
        self.assertEqual(selection(True, None), ("all", ALL))
        self.assertEqual(selection(False, ["java"]), ("custom", ["java"]))
        self.assertEqual(mise_tools(STANDARD), ["go@1.26.12"])
        self.assertEqual(mise_tools(["java"]), ["java@graalvm-community-25.0.2"])

    def test_java_native(self):
        compile_cmd, link = commands("java", HERE, "clang", None, HERE, False)
        self.assertEqual(compile_cmd, ["javac", "-proc:none", "-d", "classes", "@sources.txt"])
        self.assertEqual(link[0], "native-image")
        self.assertIn("--no-fallback", link)
        self.assertEqual(link[-3:], ["Main", "-o", "App"])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            generate(root, "java", 7, 8, 1)
            names = (root/"sources.txt").read_text().splitlines()
            self.assertEqual(names, ["Main.java"] + [f"S{i}.java" for i in range(1,7)])
            self.assertIn("System.out.println(run())", (root/"Main.java").read_text())

    def test_tree_inputs(self):
        for lang in EXT:
            with self.subTest(lang=lang), TemporaryDirectory() as tmp:
                root = Path(tmp)
                generate(root, lang, 6, 8, 100)
                self.assertEqual(len(list(root.glob("*." + EXT[lang]))), 6)
                leaf = root / filename(lang, 5)
                self.assertNotEqual(leaf.read_text(), source(lang, 5, 6, 8, 100, 1))

    def test_checksum(self):
        self.assertEqual(expected(5, 8, 0), "190")
        self.assertEqual(expected(5, 8, 1), "6287")
        self.assertNotEqual(expected(5, 8, 100), expected(5, 8, 100, 1))

    def test_invalid_result(self):
        with self.assertRaisesRegex(RuntimeError, "expected 42"):
            verify("true", HERE, "42")

    def test_generated_fanout(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = COMPILER
            cases = inputs(repo, root, False, [10], 8, True, True)
            stats = fingerprint(root, cases)["generated"]["di-10"]
            self.assertEqual((stats["files"], stats["direct_callers"], stats["imports"]), (10, 7, 15))

    def test_stress_matrix(self):
        matrix = set(cases())
        self.assertEqual(len(matrix), 13)
        self.assertNotIn(("naxus", "derive"), matrix)
        for lang, variant in matrix:
            self.assertIn((lang, reference(variant, "full")[0]), matrix)
        self.assertEqual(reference("lto", "full"), ("many", "full"))

    def test_generic_control(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            values = set()
            for lang, name in [("rust", "main.rs"), ("naxus", "main.nx")]:
                for variant in ("reuse", "many", "lto"):
                    values.add(generics(p, lang, 4, variant))
                    code = (p/name).read_text()
                    self.assertEqual(code.count("Tag3"), 1 if variant == "reuse" else 2)
                    if variant == "many":
                        baseline = code
                    if variant == "lto":
                        self.assertEqual(code, baseline)
            self.assertEqual(len(values), 1)

    def test_graph_changes(self):
        for shape in ("fan", "chain"):
            for lang in ("cargo", "rust", "naxus"):
                with TemporaryDirectory() as tmp:
                    main, leaf = graph(Path(tmp), lang, 5, shape)
                    self.assertIn("x = 2;", main.read_text())
                    self.assertIn("x + 1", leaf.read_text())
            answers = [int(graph_answer(5, shape, s)) for s in ("full","unchanged","root","bottom")]
            self.assertEqual(answers, [36,36,40,44] if shape == "fan" else [18,18,19,20])


if __name__ == "__main__":
    unittest.main()
