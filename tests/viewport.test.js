// The shared pan and zoom (src/better_ai/page/viewport.js) and the three pages that use it: show-better's canvas (its
// own tests are tests/show_canvas.test.js), the research board's map and the architecture page's figures. Elements are
// the stand-ins of tests/dom.js; events are fired as a browser fires them: the window's capture listeners, then the
// target and its ancestors, then the window, stopping where a handler stops them. Never a real browser. Run with
// `node --test tests/*.test.js`.
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const { read, stand, loadBoard } = require('./harness');
const { makeDocument, shellDocument, mixedDocument, panelOn } = require('./dom');

const plain = v => ({ s: v.s, tx: v.tx, ty: v.ty });  // a view from the page's own context, as a plain object
const close = (a, b, msg) => assert.ok(Math.abs(a - b) < 1e-6, `${msg}: ${a} is not ${b}`);

// A window that keeps its listeners, and fire(target, type, props) as a browser fires an event.
function browser() {
  const win = { listeners: [], addEventListener(type, fn, o) { this.listeners.push({ type, fn, capture: o === true || !!(o && o.capture) }); } };
  function fire(target, type, props = {}) {
    let stopped = false;
    const ev = Object.assign({ type, target, defaultPrevented: false, button: 0, buttons: type === 'pointerup' ? 0 : 1, pointerId: 1,
      pointerType: 'mouse', clientX: 0, clientY: 0, deltaY: 0, ctrlKey: false, metaKey: false, shiftKey: false,
      preventDefault() { ev.defaultPrevented = true; }, stopPropagation() { stopped = true; } }, props);
    win.listeners.filter(l => l.type === type && l.capture).forEach(l => l.fn(ev));
    for (let n = target; n && !stopped; n = n.parentNode) ((n.listeners && n.listeners[type]) || []).slice().forEach(f => f(ev));
    if (!stopped) win.listeners.filter(l => l.type === type && !l.capture).forEach(l => l.fn(ev));
    return ev;
  }
  return { win, fire };
}

// pageViewport run in a context whose window is WIN.
function viewportIn(win) {
  const context = { window: win, Math, Object, Array };
  vm.runInNewContext(read('page', 'viewport.js'), context);
  return context.pageViewport;
}

// An element of W x H px at (LEFT, TOP), with a child to press on.
function element(doc, W, H, left = 0, top = 0) {
  const el = doc.createElement('div');
  Object.assign(el, { clientWidth: W, clientHeight: H, rect: { left, top, right: left + W, bottom: top + H, width: W, height: H } });
  const child = doc.createElement('span');
  el.append(child); doc.body.append(el);
  return { el, child };
}

// A viewport on a 400 x 200 element at (10, 20), within scales 0.5 to 4, with three buttons; what it drew is kept.
function setup(more = {}) {
  const { win, fire } = browser(), doc = makeDocument(), { el, child } = element(doc, 400, 200, 10, 20);
  const buttons = ['in', 'out', 'fit'].map(z => { const b = doc.createElement('button'); b.dataset.z = z; doc.body.append(b); return b; });
  const drawn = [], moved = [], fits = [];
  const vp = viewportIn(win)(Object.assign({
    el, buttons, scales: () => [0.5, 4], draw: (v, anim) => drawn.push({ ...v, anim }), moved: () => moved.push(1), fit: () => fits.push(1),
  }, more));
  return { vp, el, child, fire, buttons, drawn, moved, fits, doc };
}
const under = (v, x, y) => [(x - v.tx) / v.s, (y - v.ty) / v.s];  // the content point at (x, y) px in the element

test('the wheel zooms by its factor about the pointer, within the scale limits, and the page does not scroll', () => {
  const { vp, el, fire, moved } = setup();
  const before = vp.view(), at = { clientX: 110, clientY: 70 };  // (100, 50) in the element
  const ev = fire(el, 'wheel', Object.assign({ deltaY: -100 }, at));
  assert.ok(ev.defaultPrevented);
  const after = vp.view();
  close(after.s, 1.1, 'wheel up zooms in by 1.1');
  close(under(after, 100, 50)[0], under(before, 100, 50)[0], 'pointer x kept');
  close(under(after, 100, 50)[1], under(before, 100, 50)[1], 'pointer y kept');
  assert.equal(moved.length, 1, 'a wheel zoom is the user moving the view');
  for (let i = 0; i < 40; i++) fire(el, 'wheel', Object.assign({ deltaY: -100 }, at));
  close(vp.view().s, 4, 'at most the largest scale');
  for (let i = 0; i < 80; i++) fire(el, 'wheel', Object.assign({ deltaY: 100 }, at));
  close(vp.view().s, 0.5, 'at least the least scale');
});

test('with wheelKey, a plain wheel scrolls the page and Ctrl or Cmd with the wheel zooms', () => {
  const { vp, el, fire } = setup({ wheelKey: true });
  const plain = fire(el, 'wheel', { deltaY: -100, clientX: 110, clientY: 70 });
  assert.ok(!plain.defaultPrevented, 'the page scrolls');
  close(vp.view().s, 1, 'no zoom');
  assert.ok(fire(el, 'wheel', { deltaY: -100, clientX: 110, clientY: 70, ctrlKey: true }).defaultPrevented);
  close(vp.view().s, 1.1, 'Ctrl and the wheel, as a trackpad pinch sends it');
  fire(el, 'wheel', { deltaY: -100, clientX: 110, clientY: 70, metaKey: true });
  close(vp.view().s, 1.21, 'Cmd and the wheel');
});

test('a drag past 4 px pans by the pointer\'s movement, and the click where it ends does not reach the page', () => {
  const { vp, el, child, fire } = setup();
  const clicks = [];
  child.addEventListener('click', e => clicks.push(e));
  fire(child, 'pointerdown', { clientX: 100, clientY: 100 });
  fire(child, 'pointermove', { clientX: 102, clientY: 101 });
  assert.deepEqual(plain(vp.view()), { s: 1, tx: 0, ty: 0 }, 'a 3 px move is still a click');
  fire(child, 'pointermove', { clientX: 150, clientY: 120 });
  assert.deepEqual(plain(vp.view()), { s: 1, tx: 50, ty: 20 });
  assert.ok(el.classList.contains('drag'), 'the element shows a pan is on');
  fire(child, 'pointerup', { clientX: 150, clientY: 120 });
  assert.ok(!el.classList.contains('drag'));
  const swallowed = fire(child, 'click', { clientX: 150, clientY: 120 });
  assert.ok(swallowed.defaultPrevented);
  assert.equal(clicks.length, 0, 'the click a browser fires where the drag ends');
  fire(child, 'click', { clientX: 150, clientY: 120 });
  assert.equal(clicks.length, 1, 'a later click is a click');
  fire(child, 'pointermove', { clientX: 300, clientY: 300 });
  assert.deepEqual(plain(vp.view()), { s: 1, tx: 50, ty: 20 }, 'no pan once released');
  // A press and release without a drag is a click.
  fire(child, 'pointerdown', { clientX: 10, clientY: 10 });
  fire(child, 'pointerup', { clientX: 10, clientY: 10 });
  fire(child, 'click', { clientX: 10, clientY: 10 });
  assert.equal(clicks.length, 2);
});

test('two fingers scale by their spread about their midpoint, within the limits; the finger left on pans', () => {
  const { vp, el, fire } = setup();
  const touch = id => ({ pointerId: id, pointerType: 'touch' });
  fire(el, 'pointerdown', Object.assign({ clientX: 110, clientY: 70 }, touch(1)));
  fire(el, 'pointerdown', Object.assign({ clientX: 210, clientY: 70 }, touch(2)));
  fire(el, 'pointermove', Object.assign({ clientX: 310, clientY: 70 }, touch(2)));
  const v = vp.view();
  close(v.s, 2, 'the fingers twice as far apart zoom twice');
  // The content point under the fingers' first midpoint, (150, 50) in the element, is under their new one, (200, 50).
  close(under(v, 200, 50)[0], 150, 'midpoint x'); close(under(v, 200, 50)[1], 50, 'midpoint y');
  fire(el, 'pointermove', Object.assign({ clientX: 5000, clientY: 70 }, touch(2)));
  close(vp.view().s, 4, 'at most the largest scale');
  fire(el, 'pointermove', Object.assign({ clientX: 110.01, clientY: 70 }, touch(2)));
  close(vp.view().s, 0.5, 'at least the least scale');
  fire(el, 'pointerup', Object.assign({ clientX: 110.01, clientY: 70 }, touch(2)));
  const left = vp.view();
  fire(el, 'pointermove', Object.assign({ clientX: 150, clientY: 90 }, touch(1)));
  close(vp.view().tx, left.tx + 40, 'the finger left on pans x'); close(vp.view().ty, left.ty + 20, 'and y');
  close(vp.view().s, left.s, 'without zooming');
});

test('Zoom in and Zoom out zoom by the button factor about the centre; Fit does the page\'s fit', () => {
  const { vp, buttons: [zin, zout, fit], drawn, fits } = setup({ step: 1.4 });
  zin.click();
  close(vp.view().s, 1.4, 'Zoom in');
  close(under(vp.view(), 200, 100)[0], 200, 'centre kept'); close(under(vp.view(), 200, 100)[1], 100, 'centre kept y');
  assert.equal(drawn.at(-1).anim, true, 'a button zoom may animate');
  zout.click();
  close(vp.view().s, 1, 'Zoom out');
  fit.click();
  assert.equal(fits.length, 1);
});

test('keep holds every move within the page\'s bounds, and grab hands a drag to the page', () => {
  const grabbed = [];
  const { vp, child, el, fire } = setup({
    keep: v => ({ s: v.s, tx: Math.min(0, v.tx), ty: Math.min(0, v.ty) }),
    grab: e => (e.target.dataset.grab ? { move: (dx, dy) => grabbed.push(['move', dx, dy]), end: (e2, dx, dy) => grabbed.push(['end', dx, dy]),
      back: () => grabbed.push(['back']) } : null),
  });
  fire(child, 'pointerdown', { clientX: 100, clientY: 100 });
  fire(child, 'pointermove', { clientX: 150, clientY: 80 });
  assert.deepEqual(plain(vp.view()), { s: 1, tx: 0, ty: -20 }, 'held at tx <= 0');
  fire(child, 'pointerup', { clientX: 150, clientY: 80 });
  child.dataset.grab = 'yes';
  fire(child, 'pointerdown', { clientX: 100, clientY: 100 });
  fire(child, 'pointermove', { clientX: 130, clientY: 100 });
  fire(child, 'pointerup', { clientX: 130, clientY: 100 });
  assert.deepEqual(grabbed, [['move', 30, 0], ['end', 30, 0]]);
  assert.deepEqual(plain(vp.view()), { s: 1, tx: 0, ty: -20 }, 'a grab does not pan');
  fire(child, 'pointerdown', { clientX: 100, clientY: 100 });
  fire(child, 'pointermove', { clientX: 130, clientY: 100 });
  fire(child, 'pointercancel', { clientX: 130, clientY: 100 });
  assert.deepEqual(grabbed.at(-1), ['back'], 'the browser took the pointer: no drop');
  assert.ok(el);
});

// ---------- The three pages use it ----------

test('the three pages pan and zoom through pageViewport only', () => {
  for (const [dir, file] of [['show', 'show.js'], ['research', 'board.js'], ['architect', 'page.js']]) {
    const code = read(dir, file);
    assert.match(code, /pageViewport\(/, file);
    assert.doesNotMatch(code, /addEventListener\(['"](wheel|pointermove)['"]/, file + ' keeps no wheel or pointer-move code of its own');
    assert.doesNotMatch(code, /pinch\s*=|pinchStep|Math\.hypot/, file + ' keeps no pinch of its own');
  }
});

test('the board map zooms and pans through the shared viewport: viewBox, limits, dots and name size', () => {
  const { win, fire } = browser(), doc = makeDocument();
  const wrap = doc.createElement('div'); wrap.className = 'zoomwrap'; doc.body.append(wrap);
  const svg = doc.createElement('svg'); svg.id = 'map'; svg.className = 'map'; wrap.append(svg);
  Object.assign(svg, { clientWidth: 800, clientHeight: 400, rect: { left: 0, top: 0, right: 800, bottom: 400, width: 800, height: 400 } });
  const content = doc.createElement('g'); content.id = 'content'; svg.append(content);
  // The questions' dots span x 100..300 and y 100..200; the drawing with its names is 0..400 by 0..200.
  content.getBBox = () => ({ x: 0, y: 0, width: 368, height: 168 });
  const dots = [[100, 100], [300, 200]].map(([cx, cy]) => { const c = doc.createElement('circle'); c.className = 'dot'; c.setAttribute('cx', cx); c.setAttribute('cy', cy); return c; });
  const buttons = ['in', 'out', 'fit'].map(z => { const b = doc.createElement('button'); b.dataset.z = z; doc.body.append(b); return b; });
  const props = {};
  svg.style.setProperty = (k, v) => { props[k] = v; };
  const document = new Proxy(stand(), { get: (t, k) => ({
    getElementById: id => doc.getElementById(id) || stand(),
    querySelector: sel => doc.querySelector(sel) || stand(),
    querySelectorAll: sel => (sel === '#content circle.dot' ? dots : sel === '[data-z]' ? buttons : doc.querySelectorAll(sel)),
  })[k] || t[k] });
  const board = loadBoard('{fit}', { document, pageViewport: viewportIn(win) });
  board.fit();
  const box = () => svg.getAttribute('viewBox').split(' ').map(Number);
  // Fitted: 368 + 2 * 16 by 168 + 2 * 16 = 400 x 200 map units in 800 x 400 px, 2 px per unit, its middle (184, 84)
  // moved down to (184, 100), over the dots.
  assert.deepEqual(box(), [-16, 0, 400, 200]);
  close(props['--z'], 0.5, 'names: half a map unit per screen px');
  fire(svg, 'wheel', { deltaY: -100, clientX: 400, clientY: 200 });
  close(box()[2], 400 / 1.15, 'the wheel zooms by 1.15');
  close(box()[0] + box()[2] / 2, 184, 'about the pointer, the middle of the view');
  buttons[0].click();
  close(box()[2], 400 / 1.15 / 1.4, 'Zoom in by 1.4');
  for (let i = 0; i < 20; i++) buttons[0].click();
  close(box()[2], 400 / 6, 'at most 6 times the fitted scale');
  for (let i = 0; i < 20; i++) buttons[1].click();
  close(box()[2], 400 * 1.5, 'at least 1/1.5 of it');
  assert.ok(!svg.classList.contains('close'));
  buttons[2].click();
  assert.deepEqual(box(), [-16, 0, 400, 200], 'Fit');
  // Over a question's dot or name, the wheel still zooms; only a press there is the question's own.
  const q = doc.createElement('g'); q.className = 'q'; content.append(q);
  fire(q, 'wheel', { deltaY: -100, clientX: 400, clientY: 200 });
  close(box()[2], 400 / 1.15, 'the wheel over a question zooms');
  buttons[2].click();
  // A drag far to the left stops with the middle of the view over the rightmost dot.
  fire(svg, 'pointerdown', { clientX: 400, clientY: 200 });
  fire(svg, 'pointermove', { clientX: -4000, clientY: 200 });
  close(box()[0] + box()[2] / 2, 300, 'the view centre stays over the dots');
  fire(svg, 'pointerup', { clientX: -4000, clientY: 200 });
});

// The architecture page with one Containers drawing, on the stand-in shell, with a window that keeps its listeners.
function architect(more = {}) {
  const { win, fire } = browser();
  const doc = shellDocument(), view = doc.createElement('main');
  view.className = 'view';
  view.innerHTML = read('architect', 'page.html');
  doc.body.append(view);
  const pop = doc.createElement('div'); doc.body.append(pop);
  pop.className = 'pop'; pop.hidden = true;
  pop.innerHTML = '<p class="target"></p><textarea aria-label="Comment"></textarea><div class="row2"><button type="button" class="btn ok">Send</button>' +
    '<button type="button" class="btn btn--quiet cancel">Cancel</button><button type="button" class="btn btn--quiet remove" hidden>Delete</button></div>';
  const svg = '<svg viewBox="0 0 400 200" id="drawing"><g data-id="api" id="n-api"><rect width="10" height="10"></rect></g></svg>';
  const data = { title: 'Design', versions: [], alternatives: [], perspectives: [], reviews: [], rerun: [], overlays: [], requirements: [],
    accepted: [], errors: [], since: [], change_labels: {}, removed: [], findings: [], containers: { before: svg }, flows: [], decisions: [], spec: [],
    parts: { api: { key: 'api', ids: ['n-api'], label: 'API', view: 'containers' } }, ...more };
  const carried = doc.createElement('script'); carried.id = 'page-data'; carried.textContent = JSON.stringify(data); doc.body.append(carried);
  const p = panelOn(null, null, { document: doc, config: { agent: 'architect', capabilities: ['pins', 'accept', 'confirm', 'approve'] }, globals: {
    setInterval: () => 0, addEventListener: () => {}, window: win, innerWidth: 1440, innerHeight: 900, getComputedStyle: () => stand(),
    location: { hash: '', pathname: '/', search: '', protocol: 'file:', reload() {} }, navigator: stand(), URLSearchParams,
    fetch: () => new Promise(() => {}) } });
  const ctx = p.context;
  ctx.document = mixedDocument(doc);
  const real = ctx.pageConversation;
  ctx.pageConversation = o => real(Object.assign({}, o, { served: false, stream: false }));
  vm.runInContext(read('page', 'viewport.js'), ctx);
  vm.runInContext(read('architect', 'page.js'), ctx);
  const pane = doc.querySelector('.fig .pane');
  Object.assign(pane, { clientWidth: 400, clientHeight: 200, rect: { left: 0, top: 0, right: 400, bottom: 200, width: 400, height: 200 } });
  const drawing = doc.getElementById('drawing');
  const view_ = () => {
    const m = /translate\(([-\d.e]+)px, ([-\d.e]+)px\) scale\(([-\d.e]+)\)/.exec(drawing.style.transform || 'translate(0px, 0px) scale(1)');
    return { tx: +m[1], ty: +m[2], s: +m[3] };
  };
  const zoom = name => [...doc.querySelectorAll('.fig .zoombar button')].find(b => (b.getAttribute('aria-label') || b.textContent) === name);
  return { doc, pane, drawing, fire, view: view_, zoom, part: doc.getElementById('n-api') };
}

test('an architecture drawing zooms with Ctrl or Cmd and the wheel between 1 and 8 times, has zoom buttons, and pans', async () => {
  const a = architect();
  await new Promise(resolve => setImmediate(resolve));
  assert.ok(a.pane, 'the drawing sits in a pane');
  assert.deepEqual(['Zoom out', 'Zoom in', 'Fit'].map(n => !!a.zoom(n)), [true, true, true]);
  assert.ok(!a.fire(a.part, 'wheel', { deltaY: -100, clientX: 100, clientY: 50 }).defaultPrevented, 'a plain wheel scrolls the page');
  assert.deepEqual(a.view(), { tx: 0, ty: 0, s: 1 });
  assert.ok(a.fire(a.part, 'wheel', { deltaY: -100, clientX: 100, clientY: 50, ctrlKey: true }).defaultPrevented);
  const v = a.view();
  close(v.s, 1.1, 'zoomed by 1.1'); close(v.tx, -10, 'about the pointer x'); close(v.ty, -5, 'about the pointer y');
  a.zoom('Zoom out').click(); a.zoom('Zoom out').click();
  assert.deepEqual(a.view(), { tx: 0, ty: 0, s: 1 }, 'never smaller than the whole drawing');
  for (let i = 0; i < 20; i++) a.zoom('Zoom in').click();
  close(a.view().s, 8, 'at most 8 times');
  a.zoom('Fit').click();
  assert.deepEqual(a.view(), { tx: 0, ty: 0, s: 1 }, 'Fit');
  a.zoom('Zoom in').click();  // 1.25 about the centre: tx = 200 - 200 * 1.25 = -50
  a.fire(a.part, 'pointerdown', { clientX: 100, clientY: 100 });
  a.fire(a.part, 'pointermove', { clientX: 120, clientY: 100 });
  close(a.view().tx, -30, 'a drag pans');
  a.fire(a.part, 'pointermove', { clientX: 400, clientY: 100 });
  close(a.view().tx, 0, 'the drawing\'s edge stays at the pane\'s edge');
});

test('on an architecture drawing, a click on a part opens a comment, and the click that ends a pan does not', async () => {
  const a = architect();
  await new Promise(resolve => setImmediate(resolve));
  const pop = a.doc.querySelector('.pop');
  assert.ok(pop && pop.hidden, 'no comment open');
  a.zoom('Zoom in').click();
  a.fire(a.part, 'pointerdown', { clientX: 100, clientY: 100 });
  a.fire(a.part, 'pointermove', { clientX: 130, clientY: 100 });
  a.fire(a.part, 'pointerup', { clientX: 130, clientY: 100 });
  a.fire(a.part, 'click', { clientX: 130, clientY: 100 });
  assert.ok(pop.hidden, 'the click that ends a pan opens nothing');
  a.fire(a.part, 'pointerdown', { clientX: 60, clientY: 60 });
  a.fire(a.part, 'pointerup', { clientX: 60, clientY: 60 });
  a.fire(a.part, 'click', { clientX: 60, clientY: 60 });
  assert.ok(!pop.hidden, 'a click without a drag opens a comment');
});

test('the findings control is hidden on Before beside a version after it, and shown on Before alone', async () => {
  const review = { reviews: [{ perspectives: ['security'] }], perspectives: [{ id: 'security', name: 'Security', applies: true, why: '', from: { type: 'built_in' } }] };
  const names = { before: 'Before', after: 'After' };
  const open = async ids => {
    const a = architect({ ...review, versions: ids.map(id => ({ id, name: names[id] })),
      containers: Object.fromEntries(ids.map(id => [id, '<svg id="' + (id === 'before' ? 'drawing' : 'other') + '"></svg>'])) });
    await new Promise(resolve => setImmediate(resolve));
    const control = [...a.doc.querySelectorAll('button')].find(b => b.textContent === 'Security').closest('.seg');
    const version = name => [...a.doc.querySelectorAll('button')].find(b => b.textContent === name);
    return { control, version };
  };
  const both = await open(['before', 'after']);
  assert.ok(!both.control.hidden, 'After has marks to show');
  both.version('Before').click();
  assert.ok(both.control.hidden, 'Before has none');
  both.version('After').click();
  assert.ok(!both.control.hidden);
  assert.ok(!(await open(['before'])).control.hidden, 'Before alone has them');
});
