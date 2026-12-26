"""Local-only lifecycle check. Only operate in newly created trial directories."""
import hashlib
import json
from pathlib import Path
import plistlib
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(sys.argv[1]).resolve()
APP = 'Naxus Memo.app'
EXE = Path('Contents/MacOS/NaxusMemo')
DOCS = 'Naxus Memo Documents'


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files(directory):
    entries = list(directory.rglob('*'))
    require(not any(p.is_symlink() for p in entries), 'Unexpected link')
    return {str(p.relative_to(directory)): sha(p) for p in entries if p.is_file()}


def verify(app, info):
    require(not app.is_symlink() and files(app) == info['members'], 'Unexpected bundle contents')
    subprocess.run(['codesign', '--verify', '--strict', app], check=True)
    plist = plistlib.loads((app / 'Contents/Info.plist').read_bytes())
    require(plist['CFBundleVersion'] == str(info['build']), 'Incorrect revision')
    require(plist['LSMinimumSystemVersion'] == info['minimum'], 'Incorrect deployment target')
    require(sha(app / EXE) == info['executable'], 'Unexpected binary')


def unpack(info, dest):
    archive = ROOT / 'dist' / info['archive']
    require(sha(archive) == info['sha256'], 'Archive checksum mismatch')
    with zipfile.ZipFile(archive) as z:
        seen = set()
        for member in z.infolist():
            path = Path(member.filename)
            require(path.parts and path.parts[0] == APP and '..' not in path.parts,
                    'Unexpected ZIP path')
            require(not stat.S_ISLNK(member.external_attr >> 16), 'Unexpected ZIP link')
            require(path not in seen, 'Duplicate ZIP path')
            seen.add(path)
        require(z.testzip() is None, 'Corrupt archive')
    dest.mkdir()
    subprocess.run(['ditto', '-x', '-k', archive, dest], check=True)
    require(list(dest.iterdir()) == [dest / APP], 'Unexpected archive contents')
    verify(dest / APP, info)
    return dest / APP


class WrongVersion(Exception):
    pass


def launch(app, info, workspace, requested):
    # No build paths, SDK/compiler variables, PATH tool managers or working-directory resources.
    env = {'PATH': '/usr/bin:/bin', 'LANG': 'en_US.UTF-8', 'TMPDIR': str(workspace) + '/'}
    result = subprocess.run([app / EXE, '--check'], env=env, cwd=workspace, timeout=25,
                            text=True, stdout=subprocess.PIPE, check=True)
    require(result.stdout.strip() == f"Naxus Memo build {info['build']} ready", 'Launch mismatch')
    if info['build'] != requested:
        raise WrongVersion()
    require(not (workspace / 'documents').exists(), 'Used current directory')
    verify(app, info)


def activate(staged, app, previous, info, working, requested):
    # All paths are private to this run. Never merge into an existing bundle.
    if app.exists():
        app.rename(previous)
    try:
        staged.rename(app)
        launch(app, info, working, requested)
    except Exception:
        if app.exists():
            app.rename(staged)
        if previous.exists():
            previous.rename(app)
        raise


def lifecycle(versions):
    trial = Path(tempfile.mkdtemp(prefix='install-', dir=ROOT))
    install = trial / '導入 試験'
    install.mkdir()
    working = trial / 'unrelated'
    working.mkdir()
    app = install / APP
    docs = install / DOCS
    expected = None
    for step, build in enumerate((1, 2, 1, 2)):
        info = versions[build - 1]
        staged = unpack(info, trial / f'phase-{step}')
        previous = trial / f'previous-{step}'
        if step == 1:
            # Deliberately require a different version after a genuine launch.
            try:
                activate(staged, app, previous, info, working, 1)
            except WrongVersion:
                verify(app, versions[0])
                launch(app, versions[0], working, 1)
                require(files(docs) == expected, 'Failed update altered documents')
                print('PASS rejected revision rolled back, previous app started')
            else:
                raise RuntimeError('Accepted wrong version')
        activate(staged, app, previous, info, working, build)
        if step == 0:
            require(len(files(docs)) == 48 and files(docs) == files(app / 'Contents/Resources/Samples'),
                    'First launch samples mismatch')
            (docs / '01 京都の旅.txt').write_text('更新をまたぐ試験文書\n', encoding='utf-8')
            (docs / '02 大阪の旅.txt').unlink()
            (docs / '自分のメモ.txt').write_text('保存済みの追記\n', encoding='utf-8')
            expected = files(docs)
        require(files(docs) == expected, 'Edited documents changed')
        print(f'PASS phase {step + 1}: version {build} startup, signature and documents')

    # Negative control on a fresh scratch copy. Do not launch it.
    damaged = unpack(versions[1], trial / 'negative')
    (damaged / 'Contents/Resources/Samples/01 京都の旅.txt').write_text('変更', encoding='utf-8')
    result = subprocess.run(['codesign', '--verify', '--strict', damaged], capture_output=True)
    require(result.returncode != 0, 'Signature check accepted a changed resource')
    print('PASS modified sample rejected by signature check')
    collision = trial / 'occupied'
    blocked = unpack(versions[1], collision)
    sentinel = trial / 'sentinel'
    sentinel.mkdir()
    (collision / DOCS).symlink_to(sentinel, target_is_directory=True)
    result = subprocess.run([blocked / EXE, '--check'], env={'PATH': '/usr/bin:/bin'}, cwd=working,
                            capture_output=True, timeout=25)
    require(result.returncode == 1 and b'Memo documents unavailable' in result.stderr and not files(sentinel),
            'Unexpected link handling')
    print('PASS documents symlink refused')
    verify(app, versions[1])
    shutil.rmtree(app)
    require(not app.exists() and files(docs) == expected, 'Removal changed documents')
    print('PASS installed app removed, edited documents preserved')


if __name__ == '__main__':
    inventory = json.loads((ROOT / 'inventory.json').read_text())
    require([i['build'] for i in inventory] == [1, 2], 'Unexpected builds')
    require(inventory[0]['executable'] != inventory[1]['executable'], 'Same executable')
    lifecycle(inventory)
