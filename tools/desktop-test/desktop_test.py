#!/usr/bin/env python3
"""Run Desktop UI scenarios against a private, instrumented AppKit process."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
TAGS = {'h1', 'p', 'label', 'input', 'button', 'li'}
ELEMENT = {'find', 'inspect', 'focus', 'click', 'fill', 'compose', 'commit',
           'cancelComposition', 'press', 'type', 'wait', 'assert'}
COMMANDS = ELEMENT | {'resize', 'diff', 'quit'}
CONDITIONS = {'attached', 'absent', 'count', 'visible', 'focused', 'enabled',
              'composing', 'committed', 'selection', 'textEquals', 'ime', 'actions', 'anchorVisible'}


class Failure(Exception):
    def __init__(self, reason, **details):
        self.details = dict(error=reason, **details)
        super().__init__(reason)


def integer(n, low=0, high=2147483647):
    return type(n) is int and low <= n <= high


def validate(r):
    if not isinstance(r, dict) or not isinstance(r.get('command'), str) or r['command'] not in COMMANDS:
        raise Failure('unknown-command')
    cmd = r['command']
    allowed = {'id', 'command', 'timeoutMs'}
    if not integer(r.get('timeoutMs', 5000), 1, 30000) or not integer(r.get('id', 0)):
        raise Failure('invalid-request')
    cond = r.get('condition')
    if cmd in {'wait', 'assert'}:
        allowed.add('condition')
        if not isinstance(cond, str) or cond not in CONDITIONS:
            raise Failure('invalid-condition')
        if cond in {'count', 'selection', 'actions'}:
            allowed.add('expected')
            n = r.get('expected')
            if cond == 'selection':
                if not (isinstance(n, list) and len(n) == 2 and all(integer(i) for i in n)):
                    raise Failure('invalid-range')
            elif not integer(n):
                raise Failure('invalid-count')
    if cmd in ELEMENT and cond != 'actions':
        allowed.update({'selector', 'name', 'index'})
        if not isinstance(r.get('selector'), str) or r['selector'] not in TAGS:
            raise Failure('invalid-selector')
        if not integer(r.get('index', 0)) or not isinstance(r.get('name', ''), str):
            raise Failure('invalid-locator')
    if cmd in {'type', 'fill', 'compose', 'commit'} or cond == 'textEquals':
        allowed.add('text')
        text = r.get('text')
        if not isinstance(text, str) or len(text) > 8192 or (cmd == 'compose' and not text):
            raise Failure('invalid-text')
        if cmd == 'type' and not (text.isascii() and text.isalpha() and text.islower()):
            raise Failure('expected-lowercase-letters')
    if cmd == 'press':
        allowed.add('key')
        if not isinstance(r.get('key'), str):
            raise Failure('invalid-key')
    if cmd == 'resize':
        allowed.update({'width', 'height'})
        if not all(integer(r.get(k), 100, 4096) for k in ('width', 'height')):
            raise Failure('invalid-size')
    if r.keys() - allowed:
        raise Failure('unknown-parameter')


def matches(state, r):
    cond = r['condition']
    if cond == 'actions':
        return state['actions'] == r['expected']
    count = state['count']
    if cond == 'count':
        return count == r['expected']
    if cond == 'absent':
        return not count
    if count > 1:
        raise Failure('ambiguous-element', count=count)
    if not count:
        return False
    if cond == 'attached':
        return True
    if cond == 'selection':
        return state.get('selection') == r['expected']
    if cond == 'committed':
        return state.get('composing') is False
    return state.get('equal' if cond == 'textEquals' else cond) is True


def build(project, out, header=None, sources=(), release=False):
    sdk = Path(os.environ.get('NAXUS_SDK', ''))
    if not sdk.is_absolute():
        raise Failure('absolute-sdk-required')
    compiler = sdk / 'bin/naxus-compiler'
    subprocess.run(['shasum', '-a', '256', '--quiet', '-c', 'SHA256SUMS'], cwd=sdk, check=True)
    digest = hashlib.sha256(compiler.read_bytes()).hexdigest()
    print(f'SDK {sdk} compiler {digest}', file=sys.stderr)
    module = out / 'desktop.ll'
    subprocess.run([compiler, 'compile', 'main.nx', '-o', module], cwd=project,
                   check=True, stdout=sys.stderr)
    if 'call i32 @ui_run(ptr @desktop_event)' not in module.read_text():
        raise Failure('expected-desktop-entry')
    binary = out / 'desktop-test'
    flags = [f'-DTEST_INPUT_HEADER="{header.resolve()}"'] if header else []
    subprocess.run(['/usr/bin/clang', '-fobjc-arc', '-fmodules', f'-fmodules-cache-path={out}/modules',
                    '-Wall', '-Wextra', '-Werror', '-Wno-override-module', '-O2' if release else '-O0',
                    '-I', sdk / 'runtime', *flags, HERE / 'host.m', *sources, module,
                    sdk / 'lib' / ('libnaxus_desktop_debug.a' if not release else 'libnaxus_desktop.a'),
                    '-o', binary],
                   check=True, stdout=sys.stderr)
    return binary


class Desktop:
    """One process per session. Mutations are sent at most once."""
    def __init__(self, binary, ime=False):
        self.binary, self.ime = binary, ime
        self.closed = False

    def __enter__(self):
        read, write = os.pipe()
        self.pipe = os.fdopen(read, 'rb', buffering=0)
        env = dict(os.environ, NX_TEST_PIPE=str(write))
        env.pop('NX_TEST_IME', None)
        if self.ime:
            env['NX_TEST_IME'] = '1'
        try:
            self.proc = subprocess.Popen([self.binary], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                         pass_fds=(write,), env=env)
        except BaseException:
            self.pipe.close()
            raise
        finally:
            os.close(write)
        try:
            if not self.receive(time.monotonic() + 10).get('ready'):
                raise Failure('not-ready')
        except BaseException:
            self.stop()
            raise
        return self

    def receive(self, deadline):
        if not select.select([self.pipe], [], [], max(0, deadline - time.monotonic()))[0]:
            raise Failure('response-timeout')
        raw = self.pipe.readline()
        if not raw:
            raise Failure('host-exited')
        result = json.loads(raw)
        if 'error' in result:
            raise Failure(result['error'])
        return result

    def send(self, r, deadline):
        if self.closed:
            raise Failure('session-closed')
        if time.monotonic() >= deadline:
            raise Failure('request-timeout')
        self.proc.stdin.write((json.dumps(r, ensure_ascii=False) + '\n').encode())
        self.proc.stdin.flush()
        result = self.receive(deadline)
        if r['command'] == 'quit':
            self.closed = True
            if self.proc.wait(timeout=3):
                raise Failure('nonzero-exit')
        return result

    def execute(self, r):
        validate(r)
        cmd = r['command']
        deadline = time.monotonic() + r.get('timeoutMs', 5000) / 1000
        if cmd in {'quit', 'resize', 'diff', 'find'}:
            return self.send(r, deadline)
        probe = dict(r, command='stats' if r.get('condition') == 'actions' else 'find')
        if cmd not in {'assert', 'wait', 'inspect'}:
            probe['checkHit'] = True
        while True:
            state = self.send(probe, deadline)
            if cmd in {'wait', 'assert'}:
                if matches(state, r) and (cmd == 'assert' or not state['pending']):
                    return state
                if cmd == 'assert':
                    raise Failure('assertion-failed', observed=state)
            elif state['count'] > 1:
                raise Failure('ambiguous-element', count=state['count'])
            elif state['count'] == 1:
                if cmd == 'inspect':
                    return state
                if state['visible'] and state['enabled'] and state['hittable'] and not state['pending']:
                    break
            if time.monotonic() + 0.02 >= deadline:
                raise Failure('wait-timeout', observed=state)
            time.sleep(0.016)
        if cmd == 'type':
            key_request = dict(r, command='press')
            for key in key_request.pop('text'):
                state = self.send(dict(key_request, key=key), deadline)
            return state
        return self.send(r, deadline)

    def stop(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        finally:
            self.pipe.close()

    def __exit__(self, kind, value, tb):
        try:
            if not kind and not self.closed:
                self.execute({'command': 'quit'})
        finally:
            self.stop()


def run(args):
    out = Path(tempfile.mkdtemp(prefix='desktop-test-')).resolve()
    print(out, file=sys.stderr)
    with (out / 'trace.jsonl').open('w') as trace:
        def record(**fields):
            line = json.dumps(fields, ensure_ascii=False)
            print(line, flush=True)
            print(line, file=trace, flush=True)
        ids = set()
        ident = None
        cmd = 'launch'
        try:
            binary = build(args.project, out, args.input_header, args.source, args.release)
            with Desktop(binary, args.ime) as session:
                record(event='ready', ime=args.ime)
                for i, line in enumerate(args.scenario, start=1):
                    if not line.strip():
                        continue
                    ident, cmd = i, 'parse'
                    r = json.loads(line)
                    validate(r)
                    ident, cmd = r.get('id', i), r['command']
                    if ident in ids:
                        raise Failure('duplicate-id')
                    ids.add(ident)
                    result = session.execute(r)
                    record(id=ident, command=cmd, ok=True, result=result)
                    if session.closed:
                        if args.scenario is not sys.stdin and any(s.strip() for s in args.scenario):
                            raise Failure('commands-after-quit')
                        break
                if ident is None:
                    raise Failure('empty-scenario')
            record(event='closed', ok=True)
            return 0
        except Failure as exc:
            record(id=ident, command=cmd, ok=False, **exc.details)
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            record(id=ident, command=cmd, ok=False, error=type(exc).__name__)
        return 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path, help='Desktop project containing main.nx')
    parser.add_argument('scenario', nargs='?', type=argparse.FileType('r', encoding='utf-8'),
                        default=sys.stdin, help='JSON Lines, default stdin')
    parser.add_argument('--input-header', type=Path, help='test input adapter including naxus_desktop.m')
    parser.add_argument('--source', type=Path, action='append', default=[], help='additional adapter source')
    parser.add_argument('--release', action='store_true')
    parser.add_argument('--ime', action='store_true', help='foreground Apple Romaji test, requires Japanese input')
    sys.exit(run(parser.parse_args()))
