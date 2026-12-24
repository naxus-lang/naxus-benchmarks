// Record the same actions and checkpoint expectations for the product CLI.
import {scenario} from './scenarios.mjs';
import {readFileSync} from 'node:fs';
const specs = JSON.parse(readFileSync(new URL('scenarios.json',import.meta.url)));
const plans = {};
for (const [id,spec] of Object.entries(specs)) {
  const events = plans[id] = [];
  let number = 0;
  function open() {
    const session = number++;
    const record = (op,...args) => events.push({session,op,args});
    record('open');
    return Object.fromEntries(['click','fill','key','check','remember','evaluate','synthetic','compose','select','close']
      .map(op => [op,(...args) => { record(op,...args); }]));
  }
  await scenario({open},id,spec);
}
console.log(JSON.stringify(plans));
