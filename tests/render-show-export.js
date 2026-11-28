// Opens a file that show-better's `render` or `/export` wrote, as a browser opens it from disk: no server. Run by
// tests/test_show_canvas.py: `node tests/render-show-export.js page.html`. The file's body is put on the stand-in DOM of
// tests/dom.js and its own inline script (show.js, which reads the inline data) is run as it is in the file. It fails
// unless the page fits the whole canvas, draws every component of the data, opens one in place, and makes no request.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const { between } = require('./harness');
const { makeDocument } = require('./dom');

const W = 1000, H = 800;
const file = fs.readFileSync(process.argv[2], 'utf8');
const body = between(file, '<body', '</body>').replace(/^[^>]*>/, '');
const scripts = [...body.matchAll(/<script>([\s\S]*?)<\/script>/g)];
assert.equal(scripts.length, 1, 'one inline script: show.js');
const data = JSON.parse(between(body, '<script type="application/json" id="show-data">', '</script>'));

const doc = makeDocument(), calls = [];
doc.body.innerHTML = body.replace(scripts[0][0], '');
doc.body.className = 'static';
doc.listeners = {};
doc.addEventListener = (type, fn) => (doc.listeners[type] = doc.listeners[type] || []).push(fn);
doc.body.parentNode = doc;
doc.documentElement = { lang: '' };
const cv = doc.querySelector('.cv');
Object.assign(cv, { clientWidth: W, clientHeight: H, rect: { left: 0, top: 0, right: W, bottom: H, width: W, height: H } });
const win = { listeners: [], addEventListener(type, fn) { this.listeners.push({ type, fn }); }, removeEventListener() {}, scrollTo() {} };
const context = {
  document: doc, window: win, addEventListener: (t, f, o) => win.addEventListener(t, f, o), Date, JSON, Object, Math, String, Array,
  Number, isNaN, parseFloat, Promise, Error, RegExp, encodeURIComponent,
  setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, requestAnimationFrame: f => f(), CSS: { escape: s => s },
  innerWidth: 1440, innerHeight: 900, location: { hash: '', pathname: '/page.html', search: '', protocol: 'file:' },
  history: { replaceState() {} }, sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  navigator: {}, getComputedStyle: () => ({}),
  fetch: url => { calls.push(url); return new Promise(() => {}); },
};
vm.createContext(context);
vm.runInContext(scripts[0][1], context);

(async () => {
  for (let i = 0; i < 6; i++) await new Promise(resolve => setImmediate(resolve));
  const world = doc.querySelector('.world');
  const m = /translate\(([-\d.e]+)px,\s*([-\d.e]+)px\)\s*scale\(([-\d.e]+)\)/.exec(world.style.transform || '');
  assert.ok(m, 'the canvas is fitted: ' + world.style.transform);
  const fit = Math.min((W - 48) / data.size.w, (H - 48) / data.size.h);
  assert.ok(Math.abs(+m[3] - fit) < 1e-6, `fitted at ${fit}, not ${m[3]}`);
  const reps = doc.querySelectorAll('.rep');
  assert.equal(reps.length, data.components.length, 'every component drawn');
  for (const c of data.components) assert.equal(doc.querySelector('#r-' + c.id).style.left, c.x + 'px', c.id);
  const first = data.components[0];
  doc.querySelector('#r-' + first.id + ' .open').click();
  assert.ok(doc.querySelector('#r-' + first.id).classList.contains('sel'), 'opened in place');
  assert.deepEqual(calls, [], 'no request');
  console.log(`${reps.length} components drawn from the file, opened ${first.id}, no request`);
})().catch(error => { console.error(error.stack); process.exit(1); });
