{
  const state = observed[0], host = document.getElementById("search");
  const field = host.querySelector("input"), settled = [];
  const snap = () => settled.push([field.value, state.snapshot()[0], host.querySelectorAll("li").length, state.actions]);
  const edit = async (text, isComposing = false) => {
    typeValue.call(field, text);
    field.dispatchEvent(new InputEvent("input", {bubbles:true, isComposing}));
    await Promise.resolve();
  };
  snap();
  await edit("京");
  snap();
  snap(); // No committed change after cancelling an insertion.
  for (const final of ["", "", "大阪", "大阪"]) {
    await edit(final);
    snap();
    host.querySelector("button").click();
    await Promise.resolve();
    snap();
  }
  // Separate experiment: the Web handler also sees composing input events.
  const start = state.actions;
  await edit("おお", true);
  await edit("おおさか", true);
  const composing = [state.snapshot()[0], state.actions-start];
  nxUnmount("search");
  if (window.listeners || window.subscribers || nxRoots.size) throw Error("live connections");
  document.body.appendChild(document.createComment("DOM metrics " + JSON.stringify({settled,composing})));
  window.finished = true;
}
