export function ranked(rows, value) {
  const words = value.toLowerCase().split(/\s+/).filter(Boolean);
  const score = row => Number(row[0].toLowerCase().includes(words[0] ?? ''));
  return rows.filter(row => words.every(word => row.some(s => s.toLowerCase().includes(word))))
    .sort((a,b) => score(b) - score(a));
}

// Moving a keyed row can drop focus. Restore only if no other control took focus.
export function search(set, value) {
  const field = document.activeElement;
  if (field instanceof HTMLInputElement && field.closest('li')) {
    const {selectionStart, selectionEnd, selectionDirection} = field;
    requestAnimationFrame(() => {
      if (field.isConnected && document.activeElement === document.body) {
        field.focus({preventScroll:true});
        field.setSelectionRange(selectionStart, selectionEnd, selectionDirection);
      }
    });
  }
  set('query', value);
}

export function valid(s) {
  const n = [...s.name].length;
  return n >= 2 && n <= 50 && !!s.city;
}

export function save(event, s, set) {
  event.preventDefault();
  if (!valid(s)) return;
  set('saved', s.name);
  console.log(s.city);
  if (s.enabled) console.log('enabled');
}

export function load(set, example) {
  set('name', example ? '東京' : '');
  set('city', example ? '13' : '');
  set('enabled', example && true);
}
