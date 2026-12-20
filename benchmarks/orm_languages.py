"""Optional PostgreSQL comparison on the same isolated cluster and load driver."""
import argparse
import csv
import shutil
import subprocess
from pathlib import Path
from toolchains import activate
from adapter import COMPILER, HERE, OUTPUT, script
from http_languages import SRC, test

cluster = script(COMPILER, 'test-web-pg').cluster
src = HERE/'orm-src'
parser = argparse.ArgumentParser()
parser.add_argument('--mise', action='store_true')
parser.add_argument('--out', type=Path, default=OUTPUT/'orm')
parser.add_argument('--runs', type=int, default=3)
parser.add_argument('--clients', type=int, nargs='+', default=[1, 8])
parser.add_argument('--ms', type=int, default=1000)
args = parser.parse_args()
out = args.out.resolve()
out.mkdir(parents=True, exist_ok=True)
if not (out/'node_modules/@prisma/client').is_dir():
    raise SystemExit('Install dependencies in the output directory first. See README.md.')
if args.mise:
    activate(["go", "node"])
for file in ('schema.prisma', 'orm.cjs'):
    shutil.copyfile(src/file, out/file)
subprocess.run(['node', 'node_modules/prisma/build/index.js', 'generate', '--schema', 'schema.prisma'],
               cwd=out, check=True)
subprocess.run(['python3', '-B', 'scripts/build-web.py', 'examples/web-pg/main.nx',
                '-o', out/'nx'], cwd=COMPILER, check=True)
subprocess.run(['go', 'build', '-o', out/'load', SRC/'load.go'], check=True)
with cluster() as (env, sql), (out/'samples.csv').open('w') as fp:
    writer = csv.writer(fp)
    writer.writerow('language route clients run successes req_s p50_us p95_us p99_us cpu_pct rss_MiB errors'.split())
    for name, cmd in [('Naxus', [out/'nx']), ('NestJS-Prisma', ['node', 'orm.cjs', 'prisma']),
                      ('NestJS-Drizzle', ['node', 'orm.cjs', 'drizzle'])]:
        test(out, name, cmd, args, writer, db_env=env)
