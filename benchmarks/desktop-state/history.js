// Instrument this one browser session only. The installed module stays unchanged.
{
  const state = observed[0], host = document.getElementById("search");
  const root = nxRoots.get("search"), samples = [];
  const slot = name => root.children.find(s => s.host?.localName === "app-search-" + name);
  const input = slot("input"), summary = slot("summary");
  const box = () => host.querySelector("input");
  const button = s => s.host.querySelector("button");
  const edit = value => {
    typeValue.call(box(), value);
    box().dispatchEvent(new Event("input"));
  };
  const snap = phase => {
    samples.push({phase, snapshot:state.snapshot(), actions:state.actions, pending:nxPending.size,
      order:state.order.splice(0).map(v => v[0]), active:state.active.size, outputs:window.subscribers,
      value:box()?.value ?? null, labels:[...host.querySelectorAll("p")].map(p => p.textContent),
      rows:[...host.querySelectorAll("li")].map(row => row.textContent),
      hooks:window.trace.splice(0).filter(s => /^(input|summary|root) /.test(s))});
  };
  snap("mount");
  for (const word of ["京","東京","京都","京都","札幌"]) {
    edit(word);
    snap("sync");
    await Promise.resolve();
    snap("flush");
  }
  button(summary).click();
  await Promise.resolve();
  snap("summary output");
  const stale = button(summary), channel = window.channels[1];
  edit("京");
  nxDestroy(summary.current);
  stale.click();
  channel.next("stale");
  await Promise.resolve();
  snap("drop summary");
  host.lastElementChild.click();
  await Promise.resolve();
  button(input).click();
  await Promise.resolve();
  snap("input alone");
  nxCreate(summary);
  nxCreate(summary);
  stale.click();
  channel.next("stale");
  snap("restore summary");
  const old = box();
  nxDestroy(input.current);
  nxDestroy(input.current);
  old.dispatchEvent(new Event("input"));
  button(summary).click();
  await Promise.resolve();
  snap("summary alone");
  nxCreate(input);
  old.dispatchEvent(new Event("input"));
  snap("restore input");
  host.lastElementChild.click();
  await Promise.resolve();
  snap("clear");
  edit("京");
  nxUnmount("search");
  state.replay();
  await Promise.resolve();
  snap("closed");
  if (window.listeners || window.subscribers || nxRoots.size) throw Error("live connections after close");
  document.body.appendChild(document.createComment("DOM metrics " + JSON.stringify(samples,
    (_,v) => typeof v === "bigint" ? Number(v) : v)));
  window.finished = true;
}
