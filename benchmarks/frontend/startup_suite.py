"""Reproduce the complete correctness-first baseline from a prepared SDK."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from startup import BASE, HERE, init, verify, save, sha
from startup_build import measure
from startup_diagnostics import edited, cli_cost, debug
from startup_http import main as http
from startup_report import report


def main():
    if not __debug__:
        raise RuntimeError('Python assertions are required')
    common=[]
    for args in ([],['--mode','debug']):
        result=subprocess.run([sys.executable,'-B',HERE/'run.py',*args],cwd=HERE,
                              stdout=subprocess.PIPE,text=True)
        print(result.stdout,flush=True)
        result.check_returncode()
        common.append(Path(result.stdout.splitlines()[0]))
    assert len(json.loads(common[0].read_text())['eligible'])==6
    r=Path(tempfile.mkdtemp(dir=BASE,prefix='startup-'))
    print(r,flush=True)
    save(r/'common.json',{str(p.relative_to(BASE)):sha(p) for p in common})
    init(r)
    verify(r)
    measure(r)
    edited(r)
    cli_cost(r)
    http(r, ('audit','repeat','normal','probe'))
    http(r, ('recheck',))
    debug(r)
    report(r)
    print(r/'report.md')


if __name__=='__main__':
    main()
