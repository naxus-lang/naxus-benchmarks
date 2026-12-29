// Browser test only. All state changes are handled by the generated module.
(async () => {
  const [search, left, right] = document.querySelectorAll("#split input");
  const clear = document.querySelector("#split button");
  const rows = () => [...document.querySelectorAll("#split li")];
  function check(condition, label) {
    if (!condition) throw new Error(label);
  }
  async function edit(field, value) {
    field.focus();
    field.value = value;
    field.dispatchEvent(new Event("input", {bubbles: true}));
    await Promise.resolve();
    check(document.activeElement === field && field.value === value, "focus or text");
  }
  function layout(width) {
    const panes = document.querySelector(".panes");
    panes.style.width = width + "px";
    const a = left.getBoundingClientRect(), b = right.getBoundingClientRect();
    check(getComputedStyle(panes).display === "flex" && b.x - a.right === 8 &&
          a.top === b.top && a.width === b.width, "split layout");
    for (const field of [search, left, right, clear]) {
      const box = field.getBoundingClientRect();
      check(document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2) === field,
            "hit target");
    }
  }
  const [first, second] = rows();
  check(first.textContent === "main.nx" && second.textContent.endsWith(".txt") &&
        left.value === "左" && right.value === "右", "initial state");
  layout(320);
  await edit(left, "左だけ編集");
  await edit(right, "右だけ編集");
  await edit(search, "日本語");
  check(rows().length === 1 && rows()[0] === second, "file identity");
  await edit(search, "なし");
  check(rows().length === 0, "empty list");
  clear.click();
  await Promise.resolve();
  check(search.value === "" && rows().length === 2 &&
        left.value === "左だけ編集" && right.value === "右だけ編集", "clear");
  layout(600);
})().catch(error => errors.push(String(error)));
