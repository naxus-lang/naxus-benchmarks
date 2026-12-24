// Shared by the CLI and DOM smoke tests. All assertions use an external oracle.
export async function scenario(driver, id, spec) {
  const a = await driver.open();
  const steps = [];
  const expect = async (label, expected, session = a) => {
    await session.check(label, expected);
    steps.push(label);
  };
  const city = '#search input';
  const search = '#app input[type=search]';
  const name = 'form input:not([type=checkbox])';
  const results = (query, rows) => ({query, rows, count: '検索結果 ' + rows.length + ' 件'});
  const cities = (query, rows) => ({
    ...results(query, rows), echo: '検索語「' + query + '」', empty: rows.length === 0
  });
  if (id === 'S01') {
    for (const [i, [q, rows]] of spec.edits.entries()) {
      if (i) {
        if (q) await a.fill(city, q);
        else await a.click('#search', '検索条件をクリア');
      }
      await expect('replace ' + i, cities(q, rows));
    }
  } else if (id === 'S02') {
    await a.click(city);
    await a.remember(city);
    await expect('focused', {...cities('', ['東京','京都','大阪']), focused: true, caret: [0,0]});
    for (const [key, q, rows] of spec.keys) {
      await a.key(key);
      await expect('key ' + key, {...cities(q, rows), focused: true, same: true, caret: [q.length,q.length]});
    }
  } else if (id === 'S03') {
    const [initial, first, second] = spec.orders;
    await expect('initial', results(...initial));
    await a.fill(search, first[0]);
    await expect('rank', results(...first));
    await a.remember('#app li:first-child input');
    await a.fill(search, second[0]);
    await expect('reverse', {...results(...second), sameRows: true, focused: true});
    await a.fill(search, second[0]);
    await expect('repeat', {...results(...second), sameRows: true});
    await a.fill('#app li:nth-child(2) input', 'abcdef');
    await a.evaluate(() => {
      document.activeElement.setSelectionRange(1, 4, 'backward');
    });
    // Isolate reconciliation from the focus transfer of filling the search box.
    await a.synthetic(search, first[0]);
    await expect('focused reorder', {
      ...results(...first), sameRows: true, memo: ['abcdef',true,1,4,'backward']
    });
    await a.click('#app', 'クリア');
    await expect('restore', results(...initial));
  } else if (id === 'S04') {
    const profile = (name, city, active, enabled, saved = '') => ({
      name, city, active, enabled, saved: ('保存済み ' + saved).trim(), invalid: !enabled
    });
    await expect('initial', {...profile('', '', false, false), note: '初期値'});
    await a.fill(name, '東');
    await expect('short', profile('東','',false,false));
    await a.fill(name, '東京');
    await a.key('Tab');
    await expect('tab', {...profile('東京','',false,false), selectFocus:true});
    await a.select('27');
    await expect('valid', profile('東京','27',false,true));
    await a.click('form input[type=checkbox]');
    await expect('active', profile('東京','27',true,true));
    await a.click('form', '保存');
    await expect('saved', {...profile('東京','27',true,true,'東京'), logs:['27','enabled']});
    await a.click('form', 'リセット');
    await expect('reset', profile('','',false,false,'東京'));
    await a.click('form', '読み込み');
    await expect('load', profile('東京','13',true,true,'東京'));
    for (const [value, valid] of [...spec.lengths, ['a'.repeat(50),true], ['a'.repeat(51),false]]) {
      // Programmatic input intentionally bypasses the browser's maxlength clipping.
      await a.synthetic(name, value);
      await expect('length ' + value, profile(value,'13',true,valid,'東京'));
    }
    await a.evaluate(() => document.querySelector('form').dispatchEvent(
      new Event('submit', {bubbles:true,cancelable:true})));
    await expect('rejected', {logs:['27','enabled'], saved:'保存済み 東京'});
    await a.compose('textarea','にゅう','入力');
    await expect('composition', {note:'入力', composition:['compositionstart','compositionend']});
  } else if (id === 'S05') {
    let owner = 1, value = 1;
    const logs = [];
    const delivered = () => logs.push(String(1000 + 10 * owner + value));
    const state = visible => ({witness:String(value), visible, selected:visible ? value : 0, logs:[...logs]});
    delivered();
    await expect('initial', state(true));
    await a.click('#app', 'クラス');
    value = 2;
    delivered();
    await expect('notify', state(true));
    for (let i = 1; i <= spec.cycles; ++i) {
      await a.click('#app nav', '紹介');
      await expect('destroy ' + i, state(false));
      await a.click('#advance');
      value = 3 - value;
      await expect('no stale delivery ' + i, state(false));
      await a.click('#app nav', 'ホーム');
      owner++;
      delivered();
      await expect('initial delivery ' + i, state(true));
      await a.click('#advance');
      value = 3 - value;
      delivered();
      await expect('single delivery ' + i, state(true));
    }
    await a.click('#app nav', '紹介');
    await expect('final destroy', state(false));
    await a.click('#advance');
    value = 3 - value;
    await expect('final update', state(false));
  } else if (id === 'S06') {
    const b = await driver.open();
    const initial = {hosts:[['',6,'dark'],['',6,'dark']]};
    await expect('host A', initial);
    await expect('session B', initial, b);
    await a.fill(search, spec.query);
    await expect('scoped', {hosts:[[spec.query,2,'dark'],['',6,'dark']]});
    await a.click('#app','ライトに変更');
    await expect('shared', {hosts:[[spec.query,2,'light'],['',6,'light']]});
    await expect('isolated', initial, b);
    await a.click('#app nav','紹介');
    await expect('only second home', {hosts:[[null,0,'light'],['',6,'light']]});
    await a.fill('#other input[type=search]', spec.query);
    await expect('surviving home', {hosts:[[null,0,'light'],[spec.query,2,'light']]});
    await a.click('#app nav','ホーム');
    await expect('new home', {hosts:[['',6,'light'],[spec.query,2,'light']]});
    await a.close();
    await b.fill(search, spec.query);
    await expect('independent session', {hosts:[[spec.query,2,'dark'],['',6,'dark']]}, b);
  } else throw Error('Unknown scenario ' + id);
  return steps;
}

// Runs in the document. Capture callbacks before the application starts.
export function install() {
  window.observed = {logs:[], composition:[], errors:[]};
  for (const type of ['error','unhandledrejection'])
    window.addEventListener(type, () => window.observed.errors.push(type));
  const log = console.log;
  console.log = (...args) => {
    window.observed.logs.push(args.map(String).join(' '));
    log.apply(console,args);
  };
  for (const type of ['compositionstart','compositionend'])
    document.addEventListener(type, () => window.observed.composition.push(type), true);
}

export function observe(id) {
  const visible = node => node && !node.closest('[hidden]') &&
    (!node.checkVisibility || node.checkVisibility({visibilityProperty:true,opacityProperty:true}));
  const all = s => [...document.querySelectorAll(s)].filter(visible);
  const $ = s => all(s)[0];
  const text = s => $(s)?.textContent.trim();
  if (window.observed.errors.length) throw Error(window.observed.errors.join(','));
  const {logs,composition,ref,rows} = window.observed;
  if (id === 'S04') {
    const invalid = $('form p');
    return {name:$('form input')?.value, city:$('select')?.value,
      active:$('form input[type=checkbox]')?.checked, enabled:$('button[type=submit]')?.disabled === false,
      saved:text('form + p'), note:$('textarea')?.value, selectFocus:document.activeElement === $('select'),
      invalid:!!invalid && !invalid.hidden, logs, composition};
  }
  if (id === 'S05') return {
    witness:text('#witness'), visible:!!document.querySelector('.choices'),
    selected:all('.choices button').findIndex(b => b.disabled) + 1, logs
  };
  if (id === 'S06') return {hosts:['#app','#other'].map(s => [
    $(s+' input[type=search]')?.value ?? null, all(s+' li').length,
    ($(s+'[data-theme]') || $(s+' [data-theme]'))?.dataset.theme
  ])};
  const site = id === 'S03';
  const q = $(site ? '#app input[type=search]' : '#search input');
  const current = all(site ? '#app li' : '#search li');
  return {
    query:q?.value, focused:q === document.activeElement, same:q === ref,
    caret:[q?.selectionStart,q?.selectionEnd],
    count:text(site ? '#app [role=status]' : '#search p:nth-of-type(2)'),
    echo:text('#search p'), empty:all('#search p').some(p => p.textContent === '該当する都市はありません。'),
    rows:current.map(n => (site ? n.querySelector('strong') : n)?.textContent.trim()),
    sameRows:!!rows && current.length === rows.size && current.every(n => rows.get(n.querySelector('strong')?.textContent) === n),
    memo:ref && [ref.value,ref === document.activeElement,ref.selectionStart,ref.selectionEnd,ref.selectionDirection]
  };
}

export function matches(actual, expected) {
  return Object.keys(expected).every(k => JSON.stringify(actual[k]) === JSON.stringify(expected[k]));
}

export function edit([selector,value]) {
  const node = document.querySelector(selector);
  node.value = value;
  node.dispatchEvent(new Event('input', {bubbles:true}));
}

export function remember(selector) {
  window.observed.ref = document.querySelector(selector);
  window.observed.rows = new Map([...document.querySelectorAll('#app li')].map(row =>
    [row.querySelector('strong').textContent, row]));
}
