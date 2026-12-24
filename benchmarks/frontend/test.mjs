import {JSDOM} from 'jsdom';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {install, observe, matches} from './scenarios.mjs';

function fixture(html, check) {
  const {window} = new JSDOM(html, {runScripts:'outside-only'});
  try {
    window.console.log = () => {};
    window.eval('(' + install.toString() + ')()');
    const sample = window.eval('(' + observe.toString() + ')');
    check(window, sample);
  } finally { window.close(); }
}

test('correct count does not hide wrong city or lost focus', () => {
  fixture('<main id="search"><input value="東京"><ul><li>東京</li></ul></main>', (w, sample) => {
    const input = w.document.querySelector('input');
    input.focus();
    const expected = {query:'東京', rows:['東京'], focused:true};
    assert.ok(matches(sample('S02'),expected));
    input.blur();
    assert.ok(!matches(sample('S02'),expected));
    input.focus();
    w.document.querySelector('li').textContent = '大阪';
    assert.ok(!matches(sample('S02'),expected));
  });
});

test('stale or duplicate callback fails even when the view is correct', () => {
  fixture('<span id="witness">2</span>', (w, sample) => {
    w.console.log(1011);
    const absent = {logs:['1011'],visible:false,witness:'2'};
    assert.ok(matches(sample('S05'),absent));
    w.console.log(1012);
    assert.ok(!matches(sample('S05'),absent));
    w.observed.logs.pop();
    w.console.log(1022);
    const restored = {logs:['1011','1022']};
    assert.ok(matches(sample('S05'),restored));
    w.console.log(1022);
    assert.ok(!matches(sample('S05'),restored));
  });
});
