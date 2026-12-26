"""Capture the existing Web oracle without changing the generated app on disk."""
import contextlib
import io
import json
import runpy
import shutil
import sys
from http.server import HTTPServer
from threading import Thread


def history(compiler, sdk, output):
    base = compiler / 'scripts/bootstrap'
    sys.path.insert(0, str(base))
    env = runpy.run_path(str(base / 'test-browser.py'))
    chrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
    results = {}

    def capture(chrome, server, work, profile, test, **kw):
        if test != 'city identity and delivery order':
            return
        # Capture before store_browser exercises other fixtures in the same folder.
        if not results:
            shutil.copytree(work / 'features', output / 'shared/features')
        src = kw['after']
        src = src.replace('  same(rows(), ["東京A"', '''  const history = [];
  function record(phase) {
    history.push({phase, value:box.value, query:query.dataset.query,
      label:query.textContent, count:count.textContent, rows:rows(),
      actions:state.actions, active:state.active.size, pending:nxPending.size,
      snapshot:state.snapshot(),order:state.order.map(x=>[...x]),
      selection:[document.activeElement===box,box.selectionStart,box.selectionEnd],
      writes:writes.map(n=>calls.get(n)||0)});
  }
  record("initial");
  same(rows(), ["東京A"''')
        src = src.replace('    same(rows(), prior);', '    record("sync"); same(rows(), prior);')
        src = src.replace('    same(rows(), names);', '    record("flush"); same(rows(), names);')
        src = src.replace('  nxUnmount("other");', '''  history.push({phase:"disposed",
    active:state.active.size,pending:nxPending.size,order:state.order,snapshot:state.snapshot()});
  document.body.appendChild(document.createComment("DOM metrics "+JSON.stringify(history,
    (_,v)=>typeof v==="bigint"?Number(v):v)));
  nxUnmount("other");''')
        kw['after'] = src
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            env['run'](chrome, server, work, profile, test, **kw)
        data = json.loads(out.getvalue().splitlines()[0].split(' ', 1)[1])
        assert len(data) == 10
        results[profile] = data
        (output / f'web-{profile}.json').write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')

    with HTTPServer(('127.0.0.1', 0), env['Fixture']) as server:
        server.files = {}
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            env['store_browser'].verify(sdk, chrome, output / 'web', server, capture)
        finally:
            server.shutdown()
            worker.join()
    assert results['debug'] == results['release']
    return results['debug']
