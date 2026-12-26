"""Extra macOS host check. Only restrict the two probes and the extracted application."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

from check import APP, EXE, DOCS, ROOT, files, require, unpack, verify

sdk = Path(os.environ['NAXUS_SDK']).resolve(strict=True)
compiler = Path(os.environ['NAXUS_COMPILER']).resolve(strict=True)
trial = Path(tempfile.mkdtemp(prefix='no-sdk-', dir=ROOT))
profile = trial / 'deny-sdk.sb'
profile.write_text('''(version 1)
(allow default)
(deny file-read* (subpath (param "DEVELOPMENT_SDK")) (subpath (param "COMPILER")))
''')
prefix = ['/usr/bin/sandbox-exec', '-D', f'DEVELOPMENT_SDK={sdk}', '-D', f'COMPILER={compiler}',
          '-f', profile]
env = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'TMPDIR': str(trial) + '/'}
for sample in (sdk / 'SHA256SUMS', compiler / 'runtime/naxus_io.c'):
    with sample.open('rb') as f:
        require(f.read(1), 'Missing probe input')
    probe = subprocess.run([*prefix, '/usr/bin/head', '-c', '1', sample], cwd=trial,
                           capture_output=True, env=env)
    require(probe.returncode != 0 and not probe.stdout and b'Operation not permitted' in probe.stderr
            and sample.name.encode() in probe.stderr, 'Could not confirm blocked read')
print('PASS control reads blocked for both development paths')
for info in json.loads((ROOT / 'inventory.json').read_text()):
    root = trial / str(info['build'])
    app = unpack(info, root)
    check = subprocess.run([*prefix, app / EXE, '--check'], env=env, cwd=trial, text=True,
                           stdout=subprocess.PIPE, check=True, timeout=25)
    require(check.stdout.strip() == f"Naxus Memo build {info['build']} ready", 'Startup failed')
    require(files(root / DOCS) == files(app / 'Contents/Resources/Samples'), 'Seeding mismatch')
    verify(app, info)
    print('PASS local app startup without access to build SDK or compiler', info['build'])
