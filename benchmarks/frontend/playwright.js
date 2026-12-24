// This function is passed to playwright-cli run-code, not imported by the app.
async function run(page, id, spec, files, digest) {
  const browser = page.context().browser();
  const contexts = new Set();
  const errors = [];
  async function open() {
    const context = await browser.newContext({
      viewport:{width:1280,height:800}, locale:'ja-JP', serviceWorkers:'block'
    });
    contexts.add(context);
    const p = await context.newPage();
    p.setDefaultTimeout(5000);
    p.on('pageerror', e => errors.push(String(e)));
    await p.addInitScript(install);
    // Only serve the selected build. No external requests, dev server or HMR.
    await p.route('**/*', route => {
      const prefix = 'http://localhost/';
      const url = route.request().url();
      const path = url.startsWith(prefix) ? url.slice(prefix.length) || 'index.html' : null;
      if (path === 'favicon.ico') return route.fulfill({status:204});
      if (!Object.hasOwn(files,path)) {
        errors.push('unexpected resource: ' + url);
        return route.abort();
      }
      return route.fulfill({path:files[path]});
    });
    await p.goto('http://localhost/');
    if (digest) {
      const actual = await p.evaluate(async () => {
        const body = await (await fetch('/main.mjs')).arrayBuffer();
        const hash = await crypto.subtle.digest('SHA-256',body);
        return Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2,'0')).join('');
      });
      if (actual !== digest) throw Error('served module mismatch');
    }
    return {
      evaluate:fn => p.evaluate(fn),
      remember:s => p.evaluate(remember,s),
      synthetic:(s,v) => p.evaluate(edit,[s,v]),
      click(s,text) {
        const root = p.locator(s);
        return (text ? root.getByText(text,{exact:true}) : root).click();
      },
      fill:(s,v) => p.locator(s).fill(v),
      key:key => key === 'Tab' || key === 'Backspace' ? p.keyboard.press(key) : p.keyboard.insertText(key),
      select:v => p.locator('select').selectOption(v),
      async compose(s,partial,value) {
        await p.locator(s).focus();
        await p.locator(s).selectText();
        const cdp = await context.newCDPSession(p);
        try {
          await cdp.send('Input.imeSetComposition',{text:partial,selectionStart:0,selectionEnd:0});
          await cdp.send('Input.insertText',{text:value});
        } finally { await cdp.detach(); }
      },
      async check(label,expected) {
        const deadline = Date.now() + 5000;
        let actual, stable = 0;
        do {
          actual = await p.evaluate(observe,id);
          if (errors.length) throw Error(errors.join('; '));
          stable = matches(actual,expected) ? stable + 1 : 0;
          if (stable === 3) return;
          await p.evaluate(() => new Promise(resolve => requestAnimationFrame(() => resolve(true))));
        } while (Date.now() < deadline);
        throw Error(label + ' ' + JSON.stringify({actual,expected}));
      },
      async close() { await context.close(); contexts.delete(context); }
    };
  }
  try {
    const steps = await scenario({open},id,spec);
    return {id,status:'PASS',steps,browser:browser.version()};
  } catch (e) {
    return {id,status:'FAIL',error:String(e),browser:browser.version()};
  } finally {
    for (const context of contexts) await context.close();
  }
}
