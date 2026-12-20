"""Compare staged and simultaneous connections without retrying failed requests."""
import argparse
import resource
import subprocess
import tempfile
import time
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('server', type=Path)
parser.add_argument('--runs', type=int, default=12)
parser.add_argument('--clients', type=int, default=256)
args = parser.parse_args()
if min(args.runs, args.clients) < 1:
    parser.error('Positive counts required')
root = Path(__file__).resolve().parents[1]
soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
if soft < args.clients * 2 + 64:
    resource.setrlimit(resource.RLIMIT_NOFILE, (args.clients * 2 + 64, hard))
failed = False
with tempfile.TemporaryDirectory() as tmp:
    load = Path(tmp) / 'load'
    subprocess.run(['go', 'build', '-o', load, root / 'benchmarks/http-src/load.go'], check=True)
    for mode, flags in [('staged', ['--stagger']), ('burst', [])]:
        failures = 0
        with subprocess.Popen([args.server.resolve()]) as server:
            try:
                time.sleep(0.3)
                for attempt in range(args.runs):
                    if server.poll() is not None:
                        raise SystemExit('Server exited before test')
                    result = subprocess.run([load, 'health', str(args.clients), '100', *flags],
                                            capture_output=True, text=True, timeout=20)
                    if result.returncode:
                        failures += 1
                    print(mode, attempt + 1, (result.stderr or result.stdout or 'no output').splitlines()[0],
                          flush=True)
                    time.sleep(0.55)
                if server.poll() is not None:
                    raise SystemExit('Unexpected server exit')
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    raise
        print(f'{mode} failures {failures}/{args.runs}')
        failed |= bool(failures or server.returncode)
raise SystemExit(int(failed))
