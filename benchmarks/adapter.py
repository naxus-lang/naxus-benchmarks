"""The only module that knows the layout of a compiler checkout."""
import hashlib
import importlib.util
import os
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parent / "out/perf"
COMPILER = Path(os.environ.get("NAXUS_COMPILER") or HERE.parents[1] / "naxus/compiler").expanduser().resolve()


def compiler_sources(repo):
    legacy = repo / "naxus-compiler/src"
    return legacy if legacy.is_dir() else repo / "src"


def check_checkout(repo):
    if not (repo / "Cargo.toml").is_file() or not (repo / "scripts/split_build.py").is_file():
        raise SystemExit(f"Naxus compiler checkout not found at {repo}. "
                         "Set NAXUS_COMPILER to the naxus/compiler directory.")


def run(cmd, cwd=None, **kw):
    p = subprocess.run(cmd, cwd=cwd, stdout=kw.pop("stdout", subprocess.PIPE),
                       stderr=subprocess.PIPE, text=True, timeout=600, **kw)
    if p.returncode:
        raise RuntimeError(f"{cmd} exited {p.returncode}\n{p.stderr[-3000:]}")
    return p


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def script(repo, name):
    check_checkout(repo)
    spec = importlib.util.spec_from_file_location(name, repo / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def revision(repo, ref):
    return run(["git", "rev-parse", "--verify", "--end-of-options",
                ref + "^{commit}"], repo).stdout.strip()


def extract_baseline(repo, temp, sha):
    root = temp / "baseline"
    root.mkdir()
    archive = temp / "baseline.tar"
    checkout = Path(run(["git", "rev-parse", "--show-toplevel"], repo).stdout.strip())
    run(["git", "archive", "-o", archive, sha], checkout)
    run(["tar", "-xm", "-f", archive], root)
    if (root / "compiler/Cargo.toml").is_file():
        root = root / "compiler"
    return root


def build(repo, temp, out, ref=None):
    sha = revision(repo, ref or "HEAD")
    root = repo
    if ref:
        root = extract_baseline(repo, temp, sha)
    target = out / "cargo" / sha if ref else repo / "target"
    print("Building", ref or "working tree", sha[:10], flush=True)
    run(["cargo", "build", "--locked", "--release", "--target-dir", target], root)
    binary = target / "release/naxus"
    info = {"commit": sha, "binary_sha256": digest(binary),
            "runtime": {p.name: digest(p) for p in sorted((root / "runtime").glob("*.[ch]"))}}
    if not ref:
        info["status"] = run(["git", "status", "--porcelain"], repo).stdout
    return binary, root, info


def inputs(repo, root, quick, sizes, steps, shared, scale_only):
    for folder in ("packages",):
        shutil.copytree(repo / folder, root / folder)
    cases = {}
    names = ["bench", "compiler-mini"]
    if not quick:
        names += ["article", "allocators", "cqrs-strict"]
    for name in ([] if scale_only else names):
        folder = root / name
        if name == "article":
            folder.mkdir()
            shutil.copy(HERE / "article-main.nx", folder / "main.nx")
            shutil.copy(repo / "examples/cqrs-strict/article.nx", folder)
        else:
            shutil.copytree(repo / "examples" / name, folder)
        cases[name] = folder / ("bench-service.nx" if name == "bench" else "main.nx")
    for size in sizes:
        name = f"di-{size}"
        folder = root / name
        folder.mkdir()
        tree_size = size - int(shared)
        leaf = script(repo, "di_tree").generate(folder, tree_size, steps)
        if shared:
            leaf = folder / "shared.nx"
            leaf.write_text("class Shared { read(): double { let value = 1.0; return value; } }\n")
            for i in range((tree_size + 2) // 4, tree_size):
                f = folder / f"service{i:05d}.nx"
                f.write_text("import { Shared } from './shared.nx';\n" +
                             f.read_text().replace("  run()", "  constructor(private shared: Shared) {}\n  run()")
                             .replace("return value;", "return value + this.shared.read();"))
        cases[name] = leaf
    return cases


def native_links(root, ir):
    return script(root, "split_build").runtime_links([ir])


def fingerprint(root, cases):
    h = hashlib.sha256()
    groups = {}
    for f in sorted(root.rglob("*.nx")):
        rel = f.relative_to(root)
        content = f.read_bytes()
        h.update(str(rel).encode() + b"\0" + hashlib.sha256(content).digest())
        name = rel.parts[0]
        if name in cases and name.startswith("di-"):
            stats = groups.setdefault(name, dict(files=0, lines=0, imports=0, direct_callers=0))
            stats["files"] += 1
            stats["lines"] += len(content.splitlines())
            stats["imports"] += content.count(b"import {")
            stats["direct_callers"] += int(b"'./" + cases[name].name.encode() + b"'" in content)
    return {"sha256": h.hexdigest(), "generated": groups}


def prebuilt(binary, sdk, bootstrap=False):
    """Use an already built compiler and record its exact runtime and package inputs."""
    binary, sdk = binary.resolve(strict=True), sdk.resolve(strict=True)
    if not bootstrap and binary != (sdk / "bin/naxus").resolve(strict=True):
        raise ValueError("the chosen binary must belong to the selected SDK")
    if not os.access(binary, os.X_OK):
        raise ValueError(f"compiler is not executable: {binary}")
    for name in ("runtime/naxus_rt.c", "lib/libnaxus_llvm.dylib", "packages/@naxus/io/files.nx"):
        if not (sdk / name).is_file():
            raise ValueError(f"missing SDK resource: {name}")
    files = [f for name in ("runtime", "lib", "packages") for f in sorted((sdk / name).rglob("*")) if f.is_file()]
    return binary, sdk, {"binary_sha256": digest(binary), "bootstrap": bootstrap,
                         "inputs": {str(f.relative_to(sdk)): digest(f) for f in files}}
