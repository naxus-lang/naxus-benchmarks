// Synthetic DOM checks only. Never authorize browser benchmarks from these results.
import {readFileSync} from 'node:fs';
import {JSDOM, VirtualConsole} from 'jsdom';
import {install, observe, scenario, matches, edit, remember} from './scenarios.mjs';
import assert from 'node:assert/strict';

const specs = JSON.parse(readFileSync(new URL('scenarios.json',import.meta.url)));
const errors = [];
const results = {};
for (const [id,spec] of Object.entries(specs)) {
  const sessions = new Set();
  async function open() {
    const root = process.argv[2] + '/' + spec.page + '/';
    const read = file => readFileSync(root + file,'utf8');
    const vc = new VirtualConsole();
    vc.on('jsdomError', e => errors.push(String(e.cause || e)));
    const {window:w} = new JSDOM(read('index.html'), {
      runScripts:'outside-only', pretendToBeVisual:true, url:'http://localhost/', virtualConsole:vc
    });
    // jsdom has no layout or scrolling. Navigation and DOM disposal still run.
    w.scrollTo = () => {};
    sessions.add(w);
    const $ = s => w.document.querySelector(s);
    const evaluate = (fn,arg) => w.eval('(' + fn.toString() + ')')(arg);
    evaluate(install);
    const src = $('script[type=module]').src.split('/').pop();
    const body = read(src).replace(/^export \{\};/m,'').replace(/^import data from .*$/m, () => 'const data = ' + read('data.json') + ';');
    w.eval('"use strict";\n' + body);
    const frame = () => new Promise(resolve => w.requestAnimationFrame(resolve));
    const wait = async (test, message) => {
      for (let i=0; i<12; ++i) {
        if (errors.length) throw Error(errors.join('; '));
        if (test()) return;
        await frame();
      }
      throw Error(message());
    };
    await wait(() => $('#app input, #search input, #profile input'), () => 'mount failed');
    return {
      evaluate, remember:s => evaluate(remember,s), synthetic:(s,v) => evaluate(edit,[s,v]),
      async check(label,expected) {
        const sample = () => evaluate(observe,id);
        const mismatch = () => label + ' ' + JSON.stringify({actual:sample(), expected});
        await wait(() => matches(sample(),expected), mismatch);
        await frame();
        assert.ok(matches(sample(),expected),mismatch());
      },
      click(s,text) {
        const node = text ? [...$(s).querySelectorAll('button,a')].find(b => b.textContent.trim() === text) : $(s);
        node.focus();
        node.click();
      },
      fill(s,v) { $(s).focus(); evaluate(edit,[s,v]); },
      key(key) {
        const el = w.document.activeElement;
        if (key === 'Tab') return $('select').focus();
        evaluate(edit,['#search input', key === 'Backspace' ? el.value.slice(0,-1) : el.value + key]);
      },
      select(value) {
        $('select').value = value;
        $('select').dispatchEvent(new w.Event('change',{bubbles:true}));
      },
      compose(s,partial,value) {
        $(s).focus();
        $(s).dispatchEvent(new w.CompositionEvent('compositionstart',{bubbles:true}));
        evaluate(edit,[s,partial]);
        $(s).value = value;
        $(s).dispatchEvent(new w.CompositionEvent('compositionend',{bubbles:true,data:value}));
        evaluate(edit,[s,value]);
      },
      close() { sessions.delete(w); w.close(); }
    };
  }
  try {
    const steps = await scenario({open},id,spec);
    results[id] = {status:'DOM_ONLY',steps};
    console.log(id,steps.length,'DOM checks');
  } catch(e) {
    results[id] = {status:'FAIL',error:String(e)};
    console.error(id,e.stack);
    process.exitCode = 1;
  } finally {
    for (const w of sessions) w.close();
    errors.length = 0;
  }
}
console.log(JSON.stringify(results));
