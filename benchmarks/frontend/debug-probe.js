// Loaded in a disposable HTML copy, never in the application module.
// One non-focus-stealing control requests the next independent observation.
function attachProbe(id, requests) {
  install();
  const control = document.createElement('button');
  control.id = 'probe';
  control.textContent = '確認';
  control.style.cssText = 'position:fixed;bottom:0;right:0;z-index:9999';
  const proof = document.createElement('span');
  proof.id = 'proof';
  document.body.append(control, proof);
  control.onmousedown = e => e.preventDefault();
  let index = 0;
  control.onclick = async () => {
    const {op,args} = requests[index++];
    if (op === 'check') {
      let stable = 0;
      for (;;) {
        await new Promise(requestAnimationFrame);
        stable = matches(observe(id),args[1]) ? stable + 1 : 0;
        if (stable === 3) break;
      }
    } else if (op === 'remember') remember(args[0]);
    else if (op === 'synthetic') edit(args);
    else if (op === 'compose') {
      const field = document.querySelector(args[0]);
      field.focus();
      field.select();
    } else if (op === 'evaluate' && id === 'S03') {
      document.activeElement.setSelectionRange(1,4,'backward');
    } else if (op === 'evaluate' && id === 'S04') {
      document.querySelector('form').dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}));
    } else throw Error(op);
    proof.textContent = 'done' + index;
  };
}
