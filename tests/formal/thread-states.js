// page.js's fold on the logs tests/test_formal_code_threads.py made from the thread model's states:
//   node tests/formal/thread-states.js <logs.json>
// <logs.json> is { kinds, root, logs: [[event, ...], ...] }; prints, for each log, [state, step, closedByUser] of the
// thread whose id is `root`, as pageThreads reads it, or null when there is no such thread.
const fs = require('node:fs');
const { loadPage } = require('../harness');

const page = loadPage();
const input = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const out = input.logs.map(log => {
  const t = Array.from(page.pageThreads(log, input.kinds)).find(x => x.id === input.root);
  return t ? [t.state, t.step, t.closedByUser] : null;
});
process.stdout.write(JSON.stringify(out));
