import data from './data.json' with { type: 'json' };

const page = document.body.dataset.page;
function element(parent, tag, text = '') {
  const node = document.createElement(tag);
  node.textContent = text;
  parent.append(node);
  return node;
}

function city() {
  const root = element(document.body, 'main');
  root.id = 'search';
  const input = element(element(root, 'label', '都市名 '), 'input');
  const query = element(root, 'p');
  const count = element(root, 'p');
  const result = element(root, 'div');
  function update() {
    const rows = data.cities.filter(name => name.includes(input.value));
    query.textContent = '検索語「' + input.value + '」';
    count.textContent = '検索結果 ' + rows.length + ' 件';
    result.replaceChildren();
    if (rows.length) {
      const list = element(result, 'ul');
      rows.forEach(name => element(list, 'li', name));
    } else element(result, 'p', '該当する都市はありません。');
  }
  element(root, 'button', '検索条件をクリア').onclick = () => { input.value = ''; update(); };
  input.oninput = update;
  update();
}

function forms() {
  const root = element(document.body, 'main');
  root.id = 'profile';
  root.innerHTML = `<form>
    <label>氏名 <input required minlength="2" maxlength="50"></label>
    <label>都道府県 <select required>
      <option value="">選択してください</option><option value="13">東京都</option><option value="27">大阪府</option>
    </select></label>
    <label><input type="checkbox">有効</label>
    <p>氏名を2〜50文字で入力し、都道府県を選択してください。</p>
    <button type="submit">保存</button>
    <button type="button">リセット</button><button type="button">読み込み</button>
    </form><p>保存済み </p><label>メモ <textarea>初期値</textarea></label>`;
  const form = root.querySelector('form');
  const [name, city, active, save, reset, load] = form.elements;
  function validate() {
    const n = [...name.value].length;
    save.disabled = n < 2 || n > 50 || !city.value;
    form.querySelector('p').hidden = !save.disabled;
  }
  form.oninput = e => { if (!e.isComposing) validate(); };
  form.onchange = validate;
  form.onsubmit = e => {
    e.preventDefault();
    if (save.disabled) return;
    form.nextElementSibling.textContent = '保存済み ' + name.value;
    console.log(city.value);
    if (active.checked) console.log('enabled');
  };
  reset.onclick = () => { form.reset(); validate(); };
  load.onclick = () => { name.value = '東京'; city.value = '13'; active.checked = true; validate(); };
  validate();
}

function state(value) {
  const listeners = new Set();
  return {
    subscribe(fn) {
      listeners.add(fn);
      fn(value);
      return () => listeners.delete(fn);
    },
    toggle() {
      value = 3 - value;
      for (const fn of listeners) fn(value);
    }
  };
}
const theme = state(1);
const example = state(1);
let sequence = 0;

function home(main) {
  const owner = ++sequence;
  const input = element(element(main, 'label', '検索語 '), 'input');
  input.type = 'search';
  const clear = element(main, 'button', 'クリア');
  const count = element(main, 'p');
  count.role = 'status';
  const list = element(main, 'ul');
  const rows = new Map();
  function update() {
    const words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
    const hits = [], rest = [];
    for (const [title, summary] of data.articles) {
      if (!words.every(w => [title, summary].some(s => s.toLowerCase().includes(w)))) {
        rows.get(title)?.remove();
        rows.delete(title);
        continue;
      }
      if (!rows.has(title)) {
        const row = element(list, 'li');
        element(row, 'strong', title);
        element(row, 'span', summary);
        element(row, 'input').setAttribute('aria-label', '行メモ');
        rows.set(title, row);
      }
      (title.toLowerCase().includes(words[0] ?? '') ? hits : rest).push(rows.get(title));
    }
    [...hits, ...rest].forEach((row, index) => {
      const before = list.children[index];
      if (row !== before) {
        if (list.moveBefore) list.moveBefore(row, before);
        else if (row.contains(document.activeElement)) {
          const anchor = row.nextSibling;
          while (list.children[index] !== row) list.insertBefore(list.children[index], anchor);
        } else list.insertBefore(row, before);
      }
    });
    count.textContent = '検索結果 ' + rows.size + ' 件';
  }
  input.oninput = update;
  clear.onclick = () => { input.value = ''; update(); };
  update();
  const choices = element(main, 'div');
  choices.className = 'choices';
  const buttons = ['基本構文', 'クラス'].map(label => element(choices, 'button', label));
  for (const b of buttons) b.onclick = example.toggle;
  return example.subscribe(id => {
    if (page === 'lifetime') console.log(1000 + owner * 10 + id);
    buttons.forEach((button, i) => button.disabled = id === i + 1);
  });
}

function host(id) {
  const root = element(document.body, 'div');
  root.id = id;
  const header = element(root, 'header');
  const nav = element(header, 'nav');
  const show = element(nav, 'button', 'ホーム');
  const hide = element(nav, 'button', '紹介');
  const toggle = element(header, 'button');
  theme.subscribe(id => {
    root.dataset.theme = id === 1 ? 'dark' : 'light';
    toggle.textContent = id === 1 ? 'ライトに変更' : 'ダークに変更';
  });
  toggle.onclick = theme.toggle;
  if (page === 'lifetime') {
    const advance = element(header, 'button', '次へ');
    advance.id = 'advance';
    advance.onclick = example.toggle;
    const witness = element(header, 'span');
    witness.id = 'witness';
    example.subscribe(id => witness.textContent = String(id));
  }
  const main = element(root, 'main');
  let unsubscribe = home(main);
  hide.onclick = () => {
    unsubscribe?.();
    main.textContent = 'このサンプルについて';
    unsubscribe = null;
  };
  show.onclick = () => {
    if (!unsubscribe) {
      main.replaceChildren();
      unsubscribe = home(main);
    }
  };
}

if (page === 'store') city();
else if (page === 'forms') forms();
else {
  host('app');
  if (page === 'hosts') host('other');
}
