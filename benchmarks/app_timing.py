"""Measure the SDK LLVM backend's unmodified main on macOS, once per process."""
import ctypes
import os
import re
import subprocess

from compiler import HERE, verify_app


def clang(work, *args):
    cmd = ["clang", "-O2", *args]
    result = subprocess.run(cmd, cwd=work, capture_output=True, timeout=120)
    if result.returncode:
        raise RuntimeError(f"timer link in {work}: {result.stderr.decode()}")


class Timer:
    def __init__(self, sdk, root):
        lib = sdk / "lib"
        backend = ctypes.CDLL(str(lib / "libnaxus_llvm.dylib"))
        self.emit = backend.nx_llvm_emit_v2
        self.emit.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]
        self.emit.restype = ctypes.c_int
        # The paired SDKs have identical libraries and runtime source hashes.
        # Compile the additional runtime units once, outside all timed regions.
        self.objects = []
        sources = [HERE / "app_timer.c"]
        sources += [sdk / "runtime" / f"naxus_{unit}.c" for unit in ("threads", "memory", "rx_pool")]
        for source in sources:
            obj = root / (source.stem + ".o")
            clang(root, "-c", source, "-o", obj)
            self.objects.append(obj)
        self.objects += [lib / f"libnaxus_{unit}.a" for unit in ("core", "tasks", "host")]

    def link(self, work):
        ir = work / "app.ll"
        if not re.search(rb"\bdefine i32 @main\(\)", ir.read_bytes()):
            raise ValueError(f"unsupported entry point in {ir}")
        obj = work / "app.o"
        if self.emit(os.fsencode(ir), os.fsencode(obj), 2):
            raise RuntimeError(f"LLVM failed to emit {ir}")
        exe = work / "timed"
        clang(work, obj, *self.objects, "-Wl,-dead_strip", "-Wl,-e,_timed_entry", "-o", exe)
        return exe


def elapsed(name, outcome, verify=verify_app):
    status, stdout, stderr = outcome
    stamp = re.fullmatch(rb"main_ns=([0-9]+)\n", stderr)
    if not stamp:
        raise RuntimeError(f"{name}: invalid timing output: {stderr!r}")
    verify(name, (status, stdout, b""))
    return int(stamp[1]) / 1e6
