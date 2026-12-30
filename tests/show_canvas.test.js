// show-better's board page (show.js on main.html): the canvas view, served in the shared shell with the real page.js,
// and as the exported file (page.html, no server). The page runs whole on the stand-in DOM of tests/dom.js; pointer
// events are fired here with a capture phase and stopPropagation, which the stand-in's own dispatch does not have, so a
// handler that stops an event is seen to stop it. The page data is tests/fixtures/show-canvas/page-data.json, in the
// shape of .architect/show-better-canvas/interfaces.md. Never a real browser. Run with `node --test tests/*.test.js`.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { read, between } = require('./harness');
const { makeDocument, text } = require('./dom');

const DATA = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'show-canvas', 'page-data.json'), 'utf8'));
const C1 = DATA.components[0];
const copy = x => JSON.parse(JSON.stringify(x));
const W = 1000, H = 800;  // the canvas view's size in every test
const settle = async () => { for (let i = 0; i < 6; i++) await new Promise(resolve => setImmediate(resolve)); };

const reply = (body, headers = {}) => Promise.resolve({
  status: 200, ok: true, json: () => Promise.resolve(body), text: () => Promise.resolve(typeof body === 'string' ? body : JSON.stringify(body)),
  headers: { get: k => (k.toLowerCase() in headers ? headers[k.toLowerCase()] : null) },
});

// The page: served (the shell with main.html and the real page.js) or exported (page.html with the data inside).
// ROUTES(url) answers a request, or gives undefined for one that never answers. STORE is the tab's sessionStorage.
function open({ data = DATA, served = true, routes = () => undefined, store = {} } = {}) {
  const doc = makeDocument(), calls = [], timers = [], made = [];
  let clock = 0;
  const main = read('show', 'main.html');
  // The banner as page/banner.py writes it, with the title and sub-title its caller gives.
  const banner = (title, subtitle) => '<header class="bar"><div class="ttl"><p class="skill">show-better</p>' +
    `<h1 id="title" dir="auto" title="${title}">${title}</h1><p class="subtitle" id="subtitle" dir="auto" title="${subtitle}">${subtitle}</p></div>` +
    '<div class="stats" id="status"></div></header>';
  let body;
  if (served) {
    body = between(read('page', 'shell.html'), '<body>', '</body>')
      .replace('%%BANNER%%', banner('Canvas', '')).replace('%%ICON%%', '').replace('%%MAIN%%', main).replace('%%ASIDE%%', '').replace(/%%AGENT%%/g, 'agent').replace(/%%TITLE%%/g, 'Canvas')
      .replace('%%EMPTY%%', 'Nothing yet.').replace('%%SCRIPTS%%', '')
      .replace('%%CONFIG%%', JSON.stringify({ agent: 'agent', title: 'Canvas', capabilities: ['pins', 'accept'] }));
  } else {
    // What /export fills page.html with; the script is run below, not parsed.
    body = between(read('show', 'page.html'), '<body', '</body>').replace(/^[^>]*>/, '')
      .replace('{{MAIN}}', main).replace(/\{\{TITLE\}\}/g, data.title || '').replace('{{SHOW_JS}}', '')
      .replace('{{DATA}}', JSON.stringify(data).replace(/</g, '\\u003c'));
  }
  doc.body.innerHTML = body;
  if (!served) doc.body.className = 'static';
  doc.listeners = {};
  doc.addEventListener = (type, fn) => (doc.listeners[type] = doc.listeners[type] || []).push(fn);
  doc.body.parentNode = doc;  // events bubble from the body to the document, as in a browser
  doc.documentElement = { lang: '' };
  const create = doc.createElement;
  doc.createElement = tag => { const x = create(tag); made.push(x); return x; };
  const cv = doc.querySelector('.cv');
  Object.assign(cv, { clientWidth: W, clientHeight: H, rect: { left: 0, top: 0, right: W, bottom: H, width: W, height: H } });
  const win = { listeners: [], addEventListener(type, fn, o) { this.listeners.push({ type, fn, capture: o === true || !!(o && o.capture) }); },
    removeEventListener() {}, scrollTo() {} };
  const blobs = [];
  const context = {
    document: doc, window: win, addEventListener: (t, f, o) => win.addEventListener(t, f, o), Date, JSON, Object, Math, String, Array,
    Number, isNaN, parseFloat, Promise, Error, RegExp, encodeURIComponent,
    setTimeout: (f, ms) => { timers.push({ f, at: clock + (ms || 0) }); return timers.length; },
    clearTimeout: id => { if (timers[id - 1]) timers[id - 1].f = null; },
    setInterval: () => 0, requestAnimationFrame: f => f(), CSS: { escape: s => s }, innerWidth: 1440, innerHeight: 900,
    location: { hash: '', pathname: '/', search: '', reload() { context.reloaded = true; } }, history: { replaceState() {} },
    sessionStorage: { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: k => { delete store[k]; } },
    navigator: {}, getComputedStyle: () => ({}),
    Blob: class { constructor(parts, o) { this.parts = parts; this.type = o && o.type; blobs.push(this); } },
    URL: { createObjectURL: () => 'blob:canvas', revokeObjectURL() {} },
    fetch: (url, init = {}) => {
      calls.push({ url, init });
      const routed = routes(url, init);
      if (routed !== undefined) return routed;
      if (url === '/data') return reply(copy(data));  // a fresh object, as from the network
      if (url === '/rpc') return reply({ jsonrpc: '2.0', id: 1, result: 'saved' });
      return new Promise(() => {});
    },
  };
  vm.createContext(context);
  let opts = null;
  if (served) {
    vm.runInContext(read('page', 'page.js'), context);
    const real = context.pageConversation;
    context.pageConversation = o => { opts = o; context.conv = real(o); return context.conv; };
  }
  vm.runInContext(read('page', 'viewport.js'), context);
  vm.runInContext(read('show', 'show.js'), context);
  const $ = sel => doc.querySelector(sel), $$ = sel => doc.querySelectorAll(sel);
  // An event as a browser fires it: the window's capture listeners, then the target and its ancestors, then the window,
  // stopping where a handler stops it.
  function fire(target, type, props = {}) {
    let stopped = false;
    const ev = Object.assign({ type, target, defaultPrevented: false, button: 0, buttons: type === 'pointerup' ? 0 : 1, pointerId: 1,
      pointerType: 'mouse', clientX: 0, clientY: 0, preventDefault() { ev.defaultPrevented = true; },
      stopPropagation() { stopped = true; }, stopImmediatePropagation() { stopped = true; } }, props);
    win.listeners.filter(l => l.type === type && l.capture).forEach(l => l.fn(ev));
    for (let n = target; n && !stopped; n = n.parentNode) ((n.listeners && n.listeners[type]) || []).slice().forEach(f => f(ev));
    if (!stopped) win.listeners.filter(l => l.type === type && !l.capture).forEach(l => l.fn(ev));
    return ev;
  }
  const tick = ms => {
    clock += ms;
    for (let due; (due = timers.find(t => t.f && t.at <= clock));) { const f = due.f; due.f = null; f(); }
  };
  const sent = () => calls.filter(c => c.url === '/rpc').map(c => JSON.parse(c.init.body));
  const world = () => $('.world');
  // The view: scale and translation, from the world's transform.
  const view = () => {
    const m = /translate\(([-\d.e]+)px,\s*([-\d.e]+)px\)\s*scale\(([-\d.e]+)\)/.exec(world().style.transform || '');
    assert.ok(m, 'the world has no transform: ' + world().style.transform);
    return { tx: +m[1], ty: +m[2], s: +m[3] };
  };
  // Where a canvas point is on the screen, at the current view.
  const screen = (x, y) => { const v = view(); return { clientX: v.tx + x * v.s, clientY: v.ty + y * v.s }; };
  const rep = id => $('#r-' + id);
  const key = (k, target = doc.activeElement || doc.body, more = {}) => fire(target, 'keydown', Object.assign({ key: k }, more));
  const name = b => b.getAttribute('aria-label') || text(b);
  return { doc, $, $$, fire, tick, calls, sent, view, screen, rep, key, name, cv, opts: () => opts, context, blobs, made, store };
}

const close = (a, b, msg) => assert.ok(Math.abs(a - b) < 1e-6, `${msg}: ${a} is not ${b}`);
const fitted = { s: Math.min((W - 48) / DATA.size.w, (H - 48) / DATA.size.h) };
fitted.tx = (W - DATA.size.w * fitted.s) / 2; fitted.ty = (H - DATA.size.h * fitted.s) / 2;
function assertWhole(p, msg) {
  const v = p.view();
  close(v.s, fitted.s, msg + ' scale'); close(v.tx, fitted.tx, msg + ' x'); close(v.ty, fitted.ty, msg + ' y');
}

// ---------- S11: fit on open, open in place, Esc, wheel, buttons, pinch, drag, arrow keys ----------

test('S11 the page opens on the whole canvas fitted to the view', async () => {
  const p = open();
  await settle();
  assertWhole(p, 'on open');
  assert.equal(p.$$('.rep').length, 4);
  assert.equal(p.rep('c1').style.left, C1.x + 'px');
  assert.equal(p.rep('c1').style.width, C1.w + 'px');
});

test('S11 a click on a component opens it in place, neighbours at the edges; Esc returns to the whole and focus to it', async () => {
  const p = open();
  await settle();
  const button = p.$('#r-c1 .open');
  button.focus();
  button.click();  // Enter on a native button is a click
  const v = p.view(), c = DATA.components[0];
  const left = v.tx + c.x * v.s, top = v.ty + c.y * v.s, right = left + c.w * v.s, bottom = top + c.h * v.s;
  assert.ok(left >= 0 && top >= 0 && right <= W && bottom <= H, 'the whole component is in view');
  assert.ok(W - (right - left) >= 0.1 * W && H - (bottom - top) >= 0.1 * H, 'room around it for its neighbours');
  assert.ok(Math.max((right - left) / W, (bottom - top) / H) >= 0.6, 'it fills most of the view');
  assert.ok(p.rep('c1').classList.contains('sel'));
  p.key('Escape');
  assertWhole(p, 'after Esc');
  assert.ok(!p.rep('c1').classList.contains('sel'));
  assert.equal(p.doc.activeElement, p.$('#r-c1 .open'), 'focus is back on the component');
});

test('S11 the wheel zooms about the pointer and Zoom in, Zoom out and Show whole map zoom about the centre', async () => {
  const p = open();
  await settle();
  const before = p.view(), at = { x: 500, y: 400 };
  const under = v => [(at.x - v.tx) / v.s, (at.y - v.ty) / v.s];
  const ev = p.fire(p.cv, 'wheel', { deltaY: -100, clientX: at.x, clientY: at.y });
  assert.ok(ev.defaultPrevented, 'the page does not scroll');
  const after = p.view();
  assert.ok(after.s > before.s, 'wheel up zooms in');
  close(under(after)[0], under(before)[0], 'pointer x'); close(under(after)[1], under(before)[1], 'pointer y');
  p.fire(p.cv, 'wheel', { deltaY: 100, clientX: at.x, clientY: at.y });
  close(p.view().s, before.s, 'wheel down zooms back out');

  const centre = v => [(W / 2 - v.tx) / v.s, (H / 2 - v.ty) / v.s];
  const zoom = n => p.$$('.tools button').find(b => p.name(b) === n);
  zoom('Zoom in').click();
  close(p.view().s / before.s, 1.25, 'Zoom in'); close(centre(p.view())[0], centre(before)[0], 'centre kept');
  zoom('Zoom out').click();
  close(p.view().s, before.s, 'Zoom out');
  zoom('Zoom in').click(); zoom('Zoom in').click();
  zoom('Show whole map').click();
  assertWhole(p, 'Show whole map');
});

test('S11 two fingers pinch to zoom, a drag pans, and the arrow keys pan', async () => {
  const p = open();
  await settle();
  const before = p.view(), touch = { pointerType: 'touch' };
  p.fire(p.cv, 'pointerdown', Object.assign({ pointerId: 1, clientX: 400, clientY: 400 }, touch));
  p.fire(p.cv, 'pointerdown', Object.assign({ pointerId: 2, clientX: 600, clientY: 400 }, touch));
  p.fire(p.cv, 'pointermove', Object.assign({ pointerId: 2, clientX: 800, clientY: 400 }, touch));
  const pinched = p.view();
  close(pinched.s / before.s, 2, 'the fingers twice as far apart zoom twice');
  // The canvas point under the fingers' first midpoint is under their new midpoint.
  close((600 - pinched.tx) / pinched.s, (500 - before.tx) / before.s, 'midpoint x');
  p.fire(p.cv, 'pointerup', Object.assign({ pointerId: 2, clientX: 800, clientY: 400 }, touch));
  p.fire(p.cv, 'pointerup', Object.assign({ pointerId: 1, clientX: 400, clientY: 400 }, touch));

  const start = p.view();
  p.fire(p.cv, 'pointerdown', { clientX: 100, clientY: 100 });
  p.fire(p.cv, 'pointermove', { clientX: 150, clientY: 120 });
  close(p.view().tx, start.tx + 50, 'drag x'); close(p.view().ty, start.ty + 20, 'drag y');
  p.fire(p.cv, 'pointerup', { clientX: 150, clientY: 120 });
  p.fire(p.cv, 'pointermove', { clientX: 300, clientY: 300 });
  close(p.view().tx, start.tx + 50, 'no pan once released');

  const keys = p.view();
  assert.ok(p.key('ArrowRight', p.doc.body).defaultPrevented);
  assert.ok(p.view().tx < keys.tx, 'ArrowRight shows more to the right');
  p.key('ArrowLeft', p.doc.body);
  close(p.view().tx, keys.tx, 'ArrowLeft back');
  p.key('ArrowDown', p.doc.body);
  assert.ok(p.view().ty < keys.ty, 'ArrowDown shows more below');
  // Typing in a field moves its caret, not the canvas.
  const box = p.$('#note'), here = p.view();
  box.focus();
  p.key('ArrowLeft', box);
  close(p.view().tx, here.tx, 'arrows in a field');
});

// ---------- S12: a release anywhere ends a drag ----------

test('S12 a release over a button inside a component that stops the event still ends the drag', async () => {
  const p = open();
  await settle();
  // A control inside a drawing, such as a matrix filter, that keeps its pointerup to itself.
  const filter = p.doc.createElement('button');
  filter.addEventListener('pointerup', e => e.stopPropagation());
  p.$('#r-c1 .body').append(filter);
  const start = p.view();
  p.fire(p.cv, 'pointerdown', { clientX: 100, clientY: 100 });
  p.fire(p.cv, 'pointermove', { clientX: 140, clientY: 100 });
  p.fire(filter, 'pointerup', { clientX: 140, clientY: 100 });
  // The next press is on the conversation, and drags there: the canvas stays where it was.
  p.fire(p.$('#note'), 'pointermove', { clientX: 400, clientY: 300, buttons: 1 });
  close(p.view().tx, start.tx + 40, 'the canvas is not stuck to the pointer');
  close(p.view().ty, start.ty, 'nor in y');
});

// ---------- S13, S34: native buttons and their names ----------

test('S13 each component is a native button named by its point, and lists its links in text', async () => {
  const p = open();
  await settle();
  for (const c of DATA.components) {
    const b = p.$('#r-' + c.id + ' .open');
    assert.equal(b.tagName, 'BUTTON', c.id);
    assert.equal(b.getAttribute('type'), 'button');
    assert.equal(b.getAttribute('aria-label'), c.point, c.id);
  }
  const said = id => p.$('#r-' + id + ' .open').getAttribute('aria-describedby').split(' ').map(x => text(p.doc.getElementById(x)));
  assert.ok(said('c1').includes('Leads to: Severe findings fell fastest, explains.'));
  assert.ok(said('c2').includes('Leads to: Round 4 is running now, leads to.'));
  assert.ok(!said('c3').some(x => x.startsWith('Leads to')), 'no links, nothing to list');
});

test('S13 a closed component describes itself with its text equivalent, for assistive technology', async () => {
  for (const served of [true, false]) {
    const p = open({ served });
    await settle();
    for (const c of DATA.components) {
      const ids = (p.$('#r-' + c.id + ' .open').getAttribute('aria-describedby') || '').split(' ').filter(Boolean);
      const texts = ids.map(x => p.doc.getElementById(x)).filter(Boolean).map(text);
      assert.ok(texts.includes(c.text.replace(/\s+/g, ' ').trim()), c.id + ': ' + JSON.stringify(texts));
    }
  }
});

test('S34 the header holds Read, Comment, Arrange and Export, the tool row Zoom out, Zoom in and Show whole map, all native buttons', async () => {
  const p = open();
  await settle();
  const header = p.$$('#status button').map(p.name);
  assert.deepEqual(header, ['Read', 'Comment', 'Arrange', 'Export']);
  p.$$('#status button').forEach(b => assert.equal(b.tagName, 'BUTTON'));
  const tools = p.$$('.tools button').filter(b => !b.hidden).map(p.name);
  assert.deepEqual(tools, ['Zoom out', 'Zoom in', 'Show whole map']);
  assert.equal(p.$('[data-mode="read"]').getAttribute('aria-pressed'), 'true');
});

test('the Esc hint shows only while a component is open, never in the first view or the export', async () => {
  const p = open();
  await settle();
  const hint = p.$('.tools .hint');
  assert.equal(text(hint), 'Press Esc to see them all again.');
  assert.equal(hint.hidden, true, 'not in the first view');
  p.$('#r-c1 .open').click();
  assert.equal(hint.hidden, false, 'shown while c1 is open');
  p.key('Escape');
  assert.equal(hint.hidden, true, 'gone once the whole shows again');
  p.$('#r-c2 .open').click();
  p.$$('.tools button').find(b => p.name(b) === 'Show whole map').click();
  assert.equal(hint.hidden, true, 'gone after Show whole map');
  const q = open({ served: false });
  await settle();
  assert.equal(q.$('.tools .hint').hidden, true, 'not in the export');
  q.$('#r-c1 .open').click();
  assert.equal(q.$('.tools .hint').hidden, true, 'not in the export, even open');
});

// ---------- S39: comments ----------

test('S39 a click on a part of a component in Comment mode sends a comment on {component, part, target, spot}', async () => {
  const p = open();
  await settle();
  p.$('[data-mode="comment"]').click();
  const value = p.$('#r-c1 .body text[data-value="Round 1: 14"]');
  p.fire(value, 'click', p.screen(C1.x + C1.w / 2, C1.y + C1.h / 2));  // the middle of c1
  assert.ok(!p.rep('c1').classList.contains('sel'), 'commenting does not open the component');
  const pop = p.$('.pop');
  assert.equal(pop.hidden, false);
  assert.match(text(pop.querySelector('.target')), /Findings fell from 14 to 6 in three rounds\./);
  pop.querySelector('textarea').value = 'show this by severity';
  pop.querySelector('.ok').click();
  await settle();
  const [comment] = p.sent().filter(m => m.method === 'comment');
  assert.ok(comment, 'a comment was sent');
  const on = comment.params.on;
  assert.deepEqual(Object.keys(on).sort(), ['component', 'part', 'spot', 'target']);
  assert.equal(on.component, 'c1');
  assert.equal(on.part, 'drawing');
  assert.equal(on.target.value, 'Round 1: 14');
  assert.equal(on.target.text, '14');
  assert.deepEqual(on.spot, { fx: 0.5, fy: 0.5 });
  assert.equal(comment.params.text, 'show this by severity');
  // The thread names the component's point and the value clicked.
  const crumb = text(p.opts().crumb({ type: 'comment', on }));
  assert.match(crumb, /Findings fell from 14 to 6 in three rounds/);
  assert.match(crumb, /14/);
  // Its pin sits on the spot.
  const pin = p.$('#r-c1 .pin');
  assert.ok(pin, 'a pin on the component');
  assert.equal(pin.style.left, '50%');
});

test('S39 a note says which component is open, or nothing when none is', async () => {
  const p = open();
  await settle();
  assert.deepEqual(JSON.parse(JSON.stringify(p.opts().noteParams())), {});
  p.$('#r-c2 .open').click();
  assert.deepEqual(JSON.parse(JSON.stringify(p.opts().noteParams())), { on: { component: 'c2' } });
});

// ---------- S14, S15: Arrange ----------

test('S14 a drag in Arrange sends one move event on drop, in canvas units, and none while dragging', async () => {
  const p = open();
  await settle();
  p.$('[data-mode="arrange"]').click();
  const v = p.view(), handle = p.$('#r-c1 .open');
  p.fire(handle, 'pointerdown', { clientX: 200, clientY: 200 });
  for (let i = 1; i <= 20; i++) p.fire(handle, 'pointermove', { clientX: 200 + i * 5, clientY: 200 + i * 2 });
  assert.equal(p.sent().length, 0, 'nothing is sent during the drag');
  close(p.view().tx, v.tx, 'the canvas does not pan while a component moves');
  p.fire(handle, 'pointerup', { clientX: 300, clientY: 240 });
  await settle();
  const moves = p.sent();
  assert.equal(moves.length, 1);
  assert.equal(moves[0].method, 'move');
  const x = Math.round(C1.x + 100 / v.s), y = Math.round(C1.y + 40 / v.s);
  assert.deepEqual(moves[0].params, { component: 'c1', x, y });
  assert.equal(p.rep('c1').style.left, x + 'px');
  assert.equal(p.rep('c1').style.top, y + 'px');
});

test('S15 New box places a box where the user clicks, with a note, and sends it; an empty note is refused on the page', async () => {
  const p = open();
  await settle();
  const newBox = p.$('.tools .newbox');
  assert.equal(newBox.hidden, true, 'only in Arrange');
  p.$('[data-mode="arrange"]').click();
  assert.equal(newBox.hidden, false);
  newBox.click();
  assert.equal(newBox.getAttribute('aria-pressed'), 'true');
  p.fire(p.$('.world'), 'click', p.screen(1400, 1000));
  const form = p.$('.boxform'), note = form.querySelector('textarea');
  assert.equal(form.hidden, false);
  assert.equal(p.doc.activeElement, note);
  p.fire(form, 'submit');
  assert.equal(p.sent().length, 0, 'an empty note is not sent');
  assert.equal(form.querySelector('.err').hidden, false);
  note.value = 'show cost against time here';
  p.fire(form, 'submit');
  await settle();
  const [box] = p.sent();
  assert.equal(box.method, 'box');
  assert.match(box.params.id, /^b-/);
  const least = DATA.box_min;  // D24: at least the smallest box every kind fits, centred where the user clicked
  assert.deepEqual(Object.assign({}, box.params, { id: 'x' }),
    { id: 'x', x: Math.round(1400 - least.w / 2), y: Math.round(1000 - least.h / 2), w: least.w, h: least.h, note: 'show cost against time here' });
  assert.equal(form.hidden, true);
  const drawn = p.$$('.box').find(b => b.dataset.id === box.params.id);
  assert.ok(drawn, 'the box is drawn');
  assert.match(text(drawn), /show cost against time here/);
});

test('S15 a box from the page data is drawn with its note, and Delete box sends a delete naming it', async () => {
  const p = open();
  await settle();
  const b1 = () => p.$$('.box').find(b => b.dataset.id === 'b1');
  assert.ok(b1());
  assert.match(text(b1()), /show cost against time here/);
  p.$('[data-mode="arrange"]').click();
  const del = b1().querySelector('.del');
  assert.equal(del.tagName, 'BUTTON');
  assert.equal(del.getAttribute('aria-label'), 'Delete box: show cost against time here');
  del.click();
  await settle();
  assert.deepEqual(p.sent().map(m => [m.method, m.params]), [['delete', { to: 'b1' }]]);
  assert.equal(b1(), undefined, 'the box is gone');
});

// ---------- S40: a new version keeps the view, and waits while the user types ----------

test('S40 a new version keeps the pan and zoom and the mode, and waits while a field has focus or text', async () => {
  const store = {};
  const p = open({ store });
  await settle();
  p.$$('.tools button').find(b => p.name(b) === 'Zoom in').click();
  p.fire(p.cv, 'pointerdown', { clientX: 100, clientY: 100 });
  p.fire(p.cv, 'pointermove', { clientX: 130, clientY: 90 });
  p.fire(p.cv, 'pointerup', { clientX: 130, clientY: 90 });
  p.$('[data-mode="comment"]').click();
  const kept = p.view();
  // Busy: the page waits.
  assert.equal(p.opts().busy(), false);
  p.$('#note').focus();
  assert.equal(p.opts().busy(), true, 'the message box has focus');
  p.$('#note').blur();
  p.$('.boxform textarea').value = 'half a note';
  assert.equal(p.opts().busy(), true, 'the box note holds text');
  p.$('.boxform textarea').value = '';
  p.$('#r-c1 .body text[data-value="Round 1: 14"]');
  p.fire(p.$('#r-c1 .body text[data-value="Round 1: 14"]'), 'click', p.screen(C1.x + C1.w / 2, C1.y + C1.h / 2));
  assert.equal(p.opts().busy(), true, 'a comment box is open');
  p.$('.pop .cancel').click();
  assert.equal(p.opts().busy(), false);
  p.opts().beforeReload();
  // The reload: the same tab, a new version of the data.
  const changed = copy(DATA);
  changed.components[0].point = 'Findings fell from 14 to 5 in three rounds.';
  const q = open({ store, data: changed });
  await settle();
  const v = q.view();
  close(v.s, kept.s, 'scale'); close(v.tx, kept.tx, 'x'); close(v.ty, kept.ty, 'y');
  assert.equal(q.$('#r-c1 .open').getAttribute('aria-label'), 'Findings fell from 14 to 5 in three rounds.');
  assert.equal(q.$('[data-mode="comment"]').getAttribute('aria-pressed'), 'true');
  // A later reload, with nothing kept, opens on the whole again.
  const r = open({ store, data: changed });
  await settle();
  assertWhole(r, 'a fresh load');
});

// ---------- Export ----------

test('Export fetches /export with the page token and saves the answer as one .html file', async () => {
  const page = '<!DOCTYPE html><html><body>the canvas</body></html>';
  for (const [headers, file] of [[{ 'content-disposition': 'attachment; filename="rounds.html"' }, 'rounds.html'], [{}, 'review-rounds.html']]) {
    const p = open({ routes: url => (url === '/export' ? reply(page, headers) : undefined) });
    await settle();
    p.$$('#status button').find(b => p.name(b) === 'Export').click();
    await settle();
    const call = p.calls.find(c => c.url === '/export');
    assert.ok(call, 'it asked for /export');
    assert.ok('X-Page-Token' in call.init.headers, 'with the page token');
    assert.deepEqual(p.blobs.map(b => b.parts.join('')), [page]);
    const a = p.made.find(x => x.tagName === 'A');
    assert.equal(a.download, file);
  }
});

test("A55 a refused export shows the server's reason, and only an unreachable server is called closed", async () => {
  const reason = 'show/demo: the canvas has errors, so it cannot be exported: spec.json:1: title: required';
  const refused = Promise.resolve({ status: 409, ok: false, text: () => Promise.resolve(reason + '\n'), headers: { get: () => null } });
  for (const [answer, says] of [[() => refused, 'The canvas could not be exported: ' + reason],
    [() => Promise.reject(new TypeError('fetch failed')), 'The canvas could not be exported: the page is closed.']]) {
    const p = open({ routes: url => (url === '/export' ? answer() : undefined) });
    await settle();
    p.$$('#status button').find(b => p.name(b) === 'Export').click();
    await settle();
    assert.equal(text(p.$('.toast')), says);
    assert.deepEqual(p.blobs, []);
  }
});

test('A62 a point or a link label that names <svg> is shown as text, and draws no element', async () => {
  const data = copy(DATA);
  data.components[0].point = 'About <svg>';
  data.links = [{ from: data.components[0].id, to: data.components[1].id, label: 'the <svg> element', path: [[0, 0], [9, 9]], label_at: [5, 5] }];
  for (const served of [true, false]) {
    const p = open({ data, served });
    await settle();
    assert.equal(text(p.$('#r-' + data.components[0].id + ' figcaption')), 'About <svg>');
    assert.equal(text(p.$('.links text')), 'the <svg> element');
    assert.equal(p.$$('.links svg').length, 0);
  }
});

// ---------- S41, S34, S33: the exported file ----------

test('S41 the exported file opens with no server: whole, open, Esc, wheel, pinch, drag and a passage, and no request', async () => {
  const p = open({ served: false });
  await settle();
  assert.ok(p.doc.body.classList.contains('static'));
  assert.equal(p.$('aside'), null, 'no conversation');
  const names = p.$$('button').map(p.name);
  for (const n of ['Read', 'Comment', 'Arrange', 'Export', 'New box']) assert.ok(!names.includes(n) || p.$$('button').find(b => p.name(b) === n).hidden, n);
  assert.equal(p.$('header'), null, 'no banner: the canvas only');
  assert.equal(p.$('.band'), null, 'no band');
  assertWhole(p, 'on open');
  p.$('#r-c1 .open').click();
  assert.ok(p.rep('c1').classList.contains('sel'));
  p.fire(p.$('#r-c1 .body text[data-value="Round 1: 14"]'), 'click', p.screen(C1.x + C1.w / 2, C1.y + C1.h / 2));
  const passage = p.$('.passage');
  assert.equal(passage.hidden, false);
  assert.match(text(passage), /Round 1 found 14 findings, round 3 found 6\./);
  p.key('Escape');  // the passage first
  assert.equal(passage.hidden, true);
  p.key('Escape');
  assertWhole(p, 'after Esc');
  p.fire(p.cv, 'wheel', { deltaY: -100, clientX: 500, clientY: 400 });
  p.fire(p.cv, 'pointerdown', { clientX: 100, clientY: 100 });
  p.fire(p.cv, 'pointermove', { clientX: 150, clientY: 100 });
  p.fire(p.cv, 'pointerup', { clientX: 150, clientY: 100 });
  p.fire(p.cv, 'pointerdown', { pointerId: 1, pointerType: 'touch', clientX: 400, clientY: 400 });
  p.fire(p.cv, 'pointerdown', { pointerId: 2, pointerType: 'touch', clientX: 600, clientY: 400 });
  const s = p.view().s;
  p.fire(p.cv, 'pointermove', { pointerId: 2, pointerType: 'touch', clientX: 800, clientY: 400 });
  close(p.view().s / s, 2, 'pinch');
  p.tick(60000);
  assert.deepEqual(p.calls, [], 'no request');
});

// ---------- S33: the source passage in place ----------

test('S33 in an open component, a click or Enter on a value, or a click on the source line, shows the source passage in place', async () => {
  const p = open();
  await settle();
  const passage = p.$('.passage');
  // Closed, a click opens the component, and shows no passage.
  p.$('#r-c1 .open').click();
  assert.equal(passage.hidden, true);
  const fourteen = p.$('#r-c1 .body text[data-value="Round 1: 14"]'), nine = p.$('#r-c1 .body text[data-value="Round 2: 9"]');
  assert.equal(fourteen.getAttribute('tabindex'), '0', 'values take the keyboard once open');
  assert.equal(fourteen.getAttribute('role'), 'button');
  fourteen.setAttribute('data-source', 'Round 1 found 14 findings.');  // no kind writes a passage of its own yet
  p.fire(fourteen, 'click', p.screen(C1.x + 460, C1.y + 50));
  assert.equal(passage.hidden, false);
  assert.match(text(passage), /14/);
  assert.match(text(passage), /Round 1 found 14 findings\./, 'the value\'s own passage');
  assert.match(text(passage), /Review log, rounds 1 to 3/);
  assert.match(text(passage), /Results/);
  assert.equal(passage.querySelector('a').getAttribute('href'), 'https://example.org/review-log');
  // It is the shared details pop-up: the band, a header with what it is and its title, labelled sections.
  assert.ok(passage.classList.contains('qpop'));
  assert.equal(passage.getAttribute('role'), 'dialog');
  assert.equal(text(p.doc.getElementById(passage.getAttribute('aria-labelledby'))), 'Review log, rounds 1 to 3');
  assert.equal(text(passage.querySelector('.hd .kind')), 'Source of Round 1: 14');
  assert.deepEqual(passage.querySelectorAll('.sec .section-h').map(text), ['Passage', 'Report']);
  assert.equal(p.doc.activeElement, passage.querySelector('h3'));
  fourteen.focus(); p.fire(fourteen, 'click', p.screen(C1.x + 460, C1.y + 50));
  p.key('Escape');
  assert.equal(passage.hidden, true);
  assert.equal(p.doc.activeElement, fourteen, 'focus back on the value');
  const ev = p.key('Enter', nine);
  assert.ok(ev.defaultPrevented);
  assert.equal(passage.hidden, false);
  assert.match(text(passage), /Round 1 found 14 findings, round 3 found 6\./, 'the component\'s quote for a value without its own');
  p.key('Escape');
  p.$('#r-c1 .src').click();
  assert.equal(passage.hidden, false);
  assert.match(text(passage), /Round 1 found 14 findings, round 3 found 6\./);
  // A source with no quote, section or link shows what it has.
  p.key('Escape'); p.key('Escape');
  p.$('#r-c2 .open').click();
  p.$('#r-c2 .src').click();
  assert.equal(text(p.$('.passage')).includes('Review log, severity counts'), true);
  assert.equal(p.$('.passage a'), null);
});

// ---------- S35: empty and offline ----------

test('S35 with no component yet the view says the agent is preparing the canvas', async () => {
  const empty = Object.assign(copy(DATA), { components: [], links: [], boxes: [], groups: [] });
  const p = open({ data: empty });
  await settle();
  const state = p.$('.cvstate');
  assert.equal(state.hidden, false);
  assert.equal(text(state), 'The agent is preparing the canvas.');
  assert.equal(p.$$('.rep').length, 0);
  const q = open();
  await settle();
  assert.equal(q.$('.cvstate').hidden, true);
});

test('S35 when the server stops answering, the shared offline notice shows and the canvas stays readable', async () => {
  const p = open({ routes: url => (url.startsWith('/events') ? Promise.reject(new Error('down')) : undefined) });
  await settle();
  const offline = p.$('.offline');
  assert.equal(offline.hidden, true, 'one failed poll is not enough');
  p.tick(2000);
  await settle();
  assert.equal(offline.hidden, false);
  assert.equal(p.$$('.rep').length, 4);
  p.$('#r-c1 .open').click();
  assert.ok(p.rep('c1').classList.contains('sel'));
});

test('S35 when /data does not answer, the offline notice shows and the page asks again', async () => {
  let up = false;
  const p = open({ routes: url => (url === '/data' && !up ? Promise.reject(new Error('down')) : undefined) });
  await settle();
  assert.equal(p.$('.offline').hidden, false);
  assert.equal(p.$$('.rep').length, 0);
  up = true;
  p.tick(2000);
  await settle();
  assert.equal(p.$$('.rep').length, 4);
  assert.equal(p.$('.offline').hidden, true);
});

test('a spec with errors shows them in the view, with the conversation', async () => {
  const p = open({ data: { errors: ['.show/x/spec.json:1: components[0].source: required'] } });
  await settle();
  assert.match(text(p.$('.cv')), /components\[0\]\.source: required/);
  assert.ok(p.opts(), 'the conversation starts');
});

// ---------- S9 (page part): the matrix's use-case filter ----------

// The matrix as the matrix scene draws it (tests/fixtures/show-canvas/matrix.svg, the real output of
// src/better_ai/show/components/matrix.py for the data in tests/test_show_integration.py, which checks it is current):
// chips with data-role="filter-use" and data-use (the first "all"), each row a transparent rect with
// data-role="filter-row", data-row and data-tags, each mark a <g> with data-mark, data-option and data-row, and a count
// per option with data-role="filter-count". Rows: 1 (versions, ci) yes/partly, 2 (versions) yes/unknown, 3 (ci) partly/yes.
const MATRIX_SVG = fs.readFileSync(path.join(__dirname, 'fixtures', 'show-canvas', 'matrix.svg'), 'utf8').trim();
function withMatrix() {
  const data = copy(DATA);
  data.components.push({ id: 'm1', kind: 'matrix', name: 'Comparison matrix, for choosing between options',
    point: 'Lantern meets the most requirements.', x: 1360, y: 600, w: 600, h: 600, moved: false, svg: MATRIX_SVG,
    text: '', source: { text: 'Made-up data', section: null, quote: null, url: null }, links: [] });
  return data;
}
const counts = p => p.$$('#r-m1 [data-role="filter-count"]').map(text);
const dimmed = p => [0, 1, 2].filter(i => p.$$('#r-m1 [data-row="' + i + '"]').every(n => n.classList.contains('dim')));

for (const served of [true, false]) {
  test('S9 a use chip dims the rows without that use and recounts each option over the rows in view (' + (served ? 'served' : 'export') + ')', async () => {
    const p = open({ data: withMatrix(), served });
    await settle();
    const chips = p.$$('#r-m1 .usebtn');
    assert.deepEqual(chips.map(b => [b.tagName, p.name(b)]), [['BUTTON', 'All'], ['BUTTON', 'Compare skill versions'], ['BUTTON', 'Run in CI']]);
    assert.deepEqual(chips.map(b => b.getAttribute('aria-pressed')), ['true', 'false', 'false']);
    const before = p.view();
    chips[1].click();  // Enter on the native button is the same click
    assert.deepEqual(dimmed(p), [2], 'the CI-only row is dimmed');
    assert.deepEqual(counts(p), ['2 yes, 0 partly of 2', '0 yes, 1 partly of 2']);
    assert.deepEqual(chips.map(b => b.getAttribute('aria-pressed')), ['false', 'true', 'false']);
    assert.ok(p.$('#r-m1 rect[data-use="versions"]').classList.contains('on'), 'the chip shows as pressed');
    assert.ok(!p.$('#r-m1 rect[data-use="all"]').classList.contains('on'));
    assert.ok(!p.rep('m1').classList.contains('sel'), 'a chip does not open the component');
    close(p.view().s, before.s, 'nor zoom');
    // A click on the drawn chip itself, in the open component, does the same, and shows no source passage.
    p.$('#r-m1 .open').click();
    p.fire(p.$('#r-m1 text[data-use="ci"]'), 'click', p.screen(1660, 640));
    assert.deepEqual(dimmed(p), [1]);
    assert.deepEqual(counts(p), ['1 yes, 1 partly of 2', '1 yes, 1 partly of 2']);
    assert.equal(p.$('.passage').hidden, true);
    chips[0].click();
    assert.deepEqual(dimmed(p), []);
    assert.deepEqual(counts(p), ['2 yes, 1 partly of 3', '1 yes, 1 partly of 3']);
    if (!served) assert.deepEqual(p.calls, [], 'no request in the export');
  });
}

test('A16 a use id with spaces or commas filters its rows like any other', async () => {
  const data = withMatrix(), m = data.components[data.components.length - 1];
  m.svg = m.svg.replace(/data-use="versions"/g, 'data-use="mobile app, web"')
    .replace(/data-tags="ci versions"/g, 'data-tags="ci mobile%20app%2C%20web"')
    .replace(/data-tags="versions"/g, 'data-tags="mobile%20app%2C%20web"');
  const p = open({ data });
  await settle();
  p.$$('#r-m1 .usebtn')[1].click();
  assert.deepEqual(dimmed(p), [2]);
  assert.deepEqual(counts(p), ['2 yes, 0 partly of 2', '0 yes, 1 partly of 2']);
});

test('S9 a press on a chip starts no pan or move, and a release over a chip still ends a pan', async () => {
  const p = open({ data: withMatrix() });
  await settle();
  const chip = p.$$('#r-m1 .usebtn')[1], start = p.view();
  p.fire(chip, 'pointerdown', { clientX: 200, clientY: 200 });
  p.fire(chip, 'pointermove', { clientX: 260, clientY: 230 });
  close(p.view().tx, start.tx, 'no pan from a chip');
  p.fire(chip, 'pointerup', { clientX: 260, clientY: 230 });
  p.$('[data-mode="arrange"]').click();
  p.fire(chip, 'pointerdown', { clientX: 200, clientY: 200 });
  for (let i = 1; i <= 5; i++) p.fire(chip, 'pointermove', { clientX: 200 + i * 10, clientY: 200 });
  p.fire(chip, 'pointerup', { clientX: 250, clientY: 200 });
  await settle();
  assert.deepEqual(p.sent(), [], 'no move from a chip');
  p.$('[data-mode="read"]').click();
  p.fire(p.cv, 'pointerdown', { clientX: 100, clientY: 100 });
  p.fire(p.cv, 'pointermove', { clientX: 140, clientY: 100 });
  chip.addEventListener('pointerup', e => e.stopPropagation());
  p.fire(chip, 'pointerup', { clientX: 140, clientY: 100 });
  p.fire(p.$('#note'), 'pointermove', { clientX: 400, clientY: 300, buttons: 1 });
  close(p.view().tx, start.tx + 40, 'the pan ended at the release');
});

// ---------- Follow-up: N1 to N9 ----------

const refuse = method => (url, init) => (url === '/rpc' && JSON.parse(init.body).method === method
  ? reply({ jsonrpc: '2.0', id: 1, error: { code: -32602, message: 'refused' } }) : undefined);
const drag = (p, node, from, to, steps = 5) => {
  p.fire(node, 'pointerdown', { clientX: from[0], clientY: from[1] });
  for (let i = 1; i <= steps; i++) {
    p.fire(node, 'pointermove', { clientX: from[0] + (to[0] - from[0]) * i / steps, clientY: from[1] + (to[1] - from[1]) * i / steps });
  }
};

test('N1 the wheel over the source passage or the box form scrolls it and does not zoom; the passage stays under the header', async () => {
  const p = open();
  await settle();
  p.$('#r-c1 .open').click();
  p.$('#r-c1 .src').click();
  const passage = p.$('.passage'), at = p.view();
  const ev = p.fire(passage.querySelector('h3'), 'wheel', { deltaY: 100, clientX: 500, clientY: 600 });
  assert.equal(ev.defaultPrevented, false, 'the passage scrolls');
  close(p.view().s, at.s, 'no zoom over the passage');
  // The canvas starts under a 100px header: however the view pans, the passage stays below it.
  p.cv.rect = { left: 0, top: 100, right: W, bottom: H + 100, width: W, height: H };
  for (let i = 0; i < 20; i++) p.key('ArrowDown', p.doc.body);
  assert.equal(passage.hidden, false);
  assert.ok(parseFloat(passage.style.top) >= 100, 'top ' + passage.style.top + ' is under the header');
  const q = open();
  await settle();
  q.$('[data-mode="arrange"]').click();
  q.$('.tools .newbox').click();
  q.fire(q.$('.world'), 'click', q.screen(1400, 1000));
  const before = q.view(), wheel = q.fire(q.$('.boxform textarea'), 'wheel', { deltaY: -100, clientX: 500, clientY: 400 });
  assert.equal(wheel.defaultPrevented, false);
  close(q.view().s, before.s, 'no zoom over the box form');
});

test('N2 the arrow keys do not pan while focus is in the conversation column', async () => {
  const p = open();
  await settle();
  const button = p.$('.notes [data-filter="all"]'), at = p.view();
  button.focus();
  const ev = p.key('ArrowRight', button);
  assert.equal(ev.defaultPrevented, false);
  close(p.view().tx, at.tx, 'no pan');
});

test('N3 a refused move puts the component back, and a refused send keeps the boxes sent before it', async () => {
  const p = open({ routes: refuse('move') });
  await settle();
  p.$('[data-mode="arrange"]').click();
  p.$('.tools .newbox').click();
  p.fire(p.$('.world'), 'click', p.screen(1400, 1000));
  p.$('.boxform textarea').value = 'a box that was saved';
  p.fire(p.$('.boxform'), 'submit');
  await settle();
  const saved = p.sent()[0].params.id;
  const handle = p.$('#r-c1 .open');
  drag(p, handle, [200, 200], [300, 240]);
  p.fire(handle, 'pointerup', { clientX: 300, clientY: 240 });
  await settle();
  assert.equal(p.sent()[1].method, 'move');
  assert.equal(p.rep('c1').style.left, C1.x + 'px', 'back where it was');
  assert.equal(p.rep('c1').style.top, C1.y + 'px');
  assert.ok(p.$$('.box').find(b => b.dataset.id === saved), 'the saved box is still drawn');
  assert.ok(p.$$('.box').find(b => b.dataset.id === 'b1'), 'and the box from the page data');
  // A box the server refuses is not drawn.
  const q = open({ routes: refuse('box') });
  await settle();
  q.$('[data-mode="arrange"]').click();
  q.$('.tools .newbox').click();
  q.fire(q.$('.world'), 'click', q.screen(1400, 1000));
  q.$('.boxform textarea').value = 'refused';
  q.fire(q.$('.boxform'), 'submit');
  await settle();
  assert.deepEqual(q.$$('.box').filter(b => !b.classList.contains('draft')).map(b => b.dataset.id), ['b1']);
});

test('N4 pointercancel during an Arrange drag puts the component back and sends nothing', async () => {
  const p = open();
  await settle();
  p.$('[data-mode="arrange"]').click();
  const handle = p.$('#r-c1 .open');
  drag(p, handle, [200, 200], [300, 260]);
  assert.notEqual(p.rep('c1').style.left, C1.x + 'px');
  p.fire(handle, 'pointercancel', { clientX: 300, clientY: 260 });
  await settle();
  assert.equal(p.rep('c1').style.left, C1.x + 'px');
  assert.equal(p.rep('c1').style.top, C1.y + 'px');
  assert.deepEqual(p.sent(), []);
});

test('N5 pinch zoom is held to the same limits as the wheel and the buttons', async () => {
  const p = open();
  await settle();
  const touch = id => ({ pointerId: id, pointerType: 'touch' });
  p.fire(p.cv, 'pointerdown', Object.assign({ clientX: 499, clientY: 400 }, touch(1)));
  p.fire(p.cv, 'pointerdown', Object.assign({ clientX: 501, clientY: 400 }, touch(2)));
  p.fire(p.cv, 'pointermove', Object.assign({ clientX: 5000, clientY: 400 }, touch(2)));
  close(p.view().s, 4, 'at most four times');
  p.fire(p.cv, 'pointermove', Object.assign({ clientX: 499.001, clientY: 400 }, touch(2)));
  close(p.view().s, fitted.s / 4, 'at least a quarter of the whole map');
});

test('N6 a pan that ends over a component does not open it', async () => {
  const p = open();
  await settle();
  const over = p.screen(C1.x + C1.w / 2, C1.y + C1.h / 2), handle = p.$('#r-c1 .open');
  p.fire(p.cv, 'pointerdown', { clientX: over.clientX - 60, clientY: over.clientY });
  p.fire(p.cv, 'pointermove', { clientX: over.clientX, clientY: over.clientY });
  p.fire(handle, 'pointerup', over);
  p.fire(handle, 'click', over);  // the click a browser fires where the drag ends
  assert.ok(!p.rep('c1').classList.contains('sel'));
  p.fire(handle, 'click', { clientX: 5, clientY: 5 });  // a later click opens it
  assert.ok(p.rep('c1').classList.contains('sel'));
});

test('N9 the component being dragged, and the one just moved, is drawn above the others', async () => {
  const p = open();
  await settle();
  p.$('[data-mode="arrange"]').click();
  const one = p.$('#r-c1 .open'), two = p.$('#r-c2 .open');
  drag(p, one, [200, 200], [260, 200]);
  assert.ok(p.rep('c1').classList.contains('lifted'), 'while dragged');
  p.fire(one, 'pointerup', { clientX: 260, clientY: 200 });
  assert.ok(p.rep('c1').classList.contains('lifted'), 'just moved');
  drag(p, two, [500, 200], [560, 200]);
  p.fire(two, 'pointerup', { clientX: 560, clientY: 200 });
  assert.ok(p.rep('c2').classList.contains('lifted'));
  assert.ok(!p.rep('c1').classList.contains('lifted'), 'only the last one');
});

test('N8 in Arrange, the arrow keys move the focused component by 20 units (Shift: 100) and Enter drops it', async () => {
  const p = open();
  await settle();
  p.$('[data-mode="arrange"]').click();
  const handle = p.$('#r-c1 .open'), at = p.view();
  handle.focus();
  assert.ok(p.key('ArrowRight', handle).defaultPrevented);
  p.key('ArrowRight', handle);
  p.key('ArrowDown', handle, { shiftKey: true });
  close(p.view().tx, at.tx, 'the canvas does not pan');
  assert.equal(p.rep('c1').style.left, (C1.x + 40) + 'px');
  assert.equal(p.rep('c1').style.top, (C1.y + 100) + 'px');
  assert.deepEqual(p.sent(), [], 'nothing before the drop');
  assert.ok(p.key('Enter', handle).defaultPrevented);
  await settle();
  assert.deepEqual(p.sent().map(m => [m.method, m.params]), [['move', { component: 'c1', x: C1.x + 40, y: C1.y + 100 }]]);
  // Esc puts back a move not dropped.
  p.key('ArrowLeft', handle);
  p.key('Escape', handle);
  assert.equal(p.rep('c1').style.left, (C1.x + 40) + 'px');
  await settle();
  assert.equal(p.sent().length, 1);
});

test('N8 a mouse drop clears a keyboard move not dropped: Enter after it sends nothing and the component stays', async () => {
  const p = open();
  await settle();
  p.$('[data-mode="arrange"]').click();
  const handle = p.$('#r-c1 .open');
  handle.focus();
  p.key('ArrowRight', handle);
  drag(p, handle, [200, 200], [300, 260]);
  p.fire(handle, 'pointerup', { clientX: 300, clientY: 260 });
  await settle();
  const left = p.rep('c1').style.left, top = p.rep('c1').style.top;
  assert.equal(p.sent().length, 1);
  p.key('Enter', handle);
  p.key('Escape', handle);
  await settle();
  assert.equal(p.sent().length, 1, 'no second move');
  assert.deepEqual([p.rep('c1').style.left, p.rep('c1').style.top], [left, top], 'no jump back');
});

test('a component is its own stacking layer, so a lifted one covers the pins of those under it', () => {
  const css = read('show', 'show.css');
  const rule = css.match(/\n\.rep \{[^}]*\}/)[0];
  assert.match(rule, /z-index:\s*0/);
});

test('N8 New box from the keyboard: Enter places the box at the centre of the view', async () => {
  const p = open();
  await settle();
  p.$('[data-mode="arrange"]').click();
  const newBox = p.$('.tools .newbox');
  newBox.focus();
  newBox.click();  // Enter or Space on the button
  assert.equal(newBox.getAttribute('aria-pressed'), 'true');
  assert.ok(p.key('Enter', newBox).defaultPrevented, 'the Enter places the box, it does not press New box again');
  const form = p.$('.boxform');
  assert.equal(form.hidden, false);
  assert.equal(p.doc.activeElement, form.querySelector('textarea'));
  form.querySelector('textarea').value = 'cost against time';
  p.fire(form, 'submit');
  await settle();
  const v = p.view(), cx = (W / 2 - v.tx) / v.s, cy = (H / 2 - v.ty) / v.s;
  const [box] = p.sent();
  assert.equal(box.method, 'box');
  assert.equal(box.params.x, Math.round(cx - DATA.box_min.w / 2));
  assert.equal(box.params.y, Math.round(cy - DATA.box_min.h / 2));
  assert.deepEqual([box.params.w, box.params.h], [DATA.box_min.w, DATA.box_min.h]);
});

// ---------- D24: boxes that fit a kind, resized and moved in Arrange ----------

const boxNode = (p, id) => p.$$('.box').find(b => b.dataset.id === id);
const B1 = DATA.boxes[0];  // b1, as the page data places it
const px = n => n + 'px';

test('D24 in Arrange a drag on a box moves it and sends one box_change on drop, in canvas units', async () => {
  const p = open();
  await settle();
  p.$('[data-mode="arrange"]').click();
  const v = p.view(), b = boxNode(p, 'b1'), from = p.screen(B1.x + 140, B1.y + 200);
  drag(p, b, [from.clientX, from.clientY], [from.clientX + 100, from.clientY + 40], 20);
  assert.deepEqual(p.sent(), [], 'nothing is sent during the drag');
  close(p.view().tx, v.tx, 'the canvas does not pan while a box moves');
  p.fire(b, 'pointerup', { clientX: from.clientX + 100, clientY: from.clientY + 40 });
  await settle();
  const x = Math.round(B1.x + 100 / v.s), y = Math.round(B1.y + 40 / v.s);
  assert.deepEqual(p.sent().map(m => [m.method, m.params]), [['box_change', { to: 'b1', x, y, w: B1.w, h: B1.h }]]);
  assert.deepEqual([b.style.left, b.style.top, b.style.width, b.style.height], [px(x), px(y), px(B1.w), px(B1.h)]);
});

test('D24 in Arrange a box resizes by its corner handle, and sends one box_change on drop', async () => {
  const p = open();
  await settle();
  p.$('[data-mode="arrange"]').click();
  const v = p.view(), b = boxNode(p, 'b1'), grip = b.querySelector('.grip');
  assert.ok(grip, 'the box has a corner handle');
  const from = p.screen(B1.x + B1.w, B1.y + B1.h);
  drag(p, grip, [from.clientX, from.clientY], [from.clientX + 120, from.clientY + 200], 20);
  assert.deepEqual(p.sent(), [], 'nothing is sent while resizing');
  p.fire(grip, 'pointerup', { clientX: from.clientX + 120, clientY: from.clientY + 200 });
  await settle();
  const w = Math.round(B1.w + 120 / v.s), h = Math.round(B1.h + 200 / v.s);
  assert.deepEqual(p.sent().map(m => [m.method, m.params]), [['box_change', { to: 'b1', x: B1.x, y: B1.y, w, h }]]);
  assert.deepEqual([b.style.left, b.style.top, b.style.width, b.style.height], [px(B1.x), px(B1.y), px(w), px(h)]);
});

test('D24 a focused box moves with the arrows (Alt: 100) and resizes with Shift and the arrows; Enter drops, Esc puts back', async () => {
  const p = open();
  await settle();
  p.$('[data-mode="arrange"]').click();
  const b = boxNode(p, 'b1'), at = p.view();
  assert.equal(b.getAttribute('tabindex'), '0', 'a box takes focus in Arrange');
  b.focus();
  assert.ok(p.key('ArrowRight', b).defaultPrevented);
  p.key('ArrowDown', b, { altKey: true });
  p.key('ArrowRight', b, { shiftKey: true });
  p.key('ArrowDown', b, { shiftKey: true, altKey: true });
  close(p.view().tx, at.tx, 'the canvas does not pan'); close(p.view().ty, at.ty, 'nor in y');
  assert.deepEqual([b.style.left, b.style.top, b.style.width, b.style.height], [px(B1.x + 20), px(B1.y + 100), px(B1.w + 20), px(B1.h + 100)]);
  assert.deepEqual(p.sent(), [], 'nothing before the drop');
  assert.ok(p.key('Enter', b).defaultPrevented);
  await settle();
  assert.deepEqual(p.sent().map(m => [m.method, m.params]), [['box_change', { to: 'b1', x: B1.x + 20, y: B1.y + 100, w: B1.w + 20, h: B1.h + 100 }]]);
  p.key('ArrowLeft', b);
  p.key('ArrowUp', b, { shiftKey: true });
  p.key('Escape', b);
  assert.deepEqual([b.style.left, b.style.top, b.style.width, b.style.height], [px(B1.x + 20), px(B1.y + 100), px(B1.w + 20), px(B1.h + 100)], 'put back');
  await settle();
  assert.equal(p.sent().length, 1);
});

test('D24 a box is never resized below a usable size', async () => {
  const p = open();
  await settle();
  p.$('[data-mode="arrange"]').click();
  const b = boxNode(p, 'b1');
  b.focus();
  for (let i = 0; i < 10; i++) p.key('ArrowLeft', b, { shiftKey: true, altKey: true });
  assert.ok(parseFloat(b.style.width) > 0 && parseFloat(b.style.height) > 0);
  p.key('Enter', b);
  await settle();
  const [{ params }] = p.sent();
  assert.ok(params.w >= 1 && params.h >= 1, JSON.stringify(params));
});

test('D24 a refused box_change puts the box back', async () => {
  const p = open({ routes: refuse('box_change') });
  await settle();
  p.$('[data-mode="arrange"]').click();
  const b = boxNode(p, 'b1'), from = p.screen(B1.x + 140, B1.y + 200);
  drag(p, b, [from.clientX, from.clientY], [from.clientX + 100, from.clientY + 40]);
  p.fire(b, 'pointerup', { clientX: from.clientX + 100, clientY: from.clientY + 40 });
  await settle();
  assert.equal(p.sent()[0].method, 'box_change');
  const again = boxNode(p, 'b1');  // the page redraws its boxes from what the server holds
  assert.deepEqual([again.style.left, again.style.top, again.style.width], [px(B1.x), px(B1.y), px(B1.w)]);
});

test('D24 outside Arrange a drag on a box pans, and a box takes no focus', async () => {
  const p = open();
  await settle();
  const b = boxNode(p, 'b1'), at = p.view(), from = p.screen(B1.x + 140, B1.y + 200);
  assert.notEqual(b.getAttribute('tabindex'), '0');
  drag(p, b, [from.clientX, from.clientY], [from.clientX + 50, from.clientY]);
  p.fire(b, 'pointerup', { clientX: from.clientX + 50, clientY: from.clientY });
  await settle();
  close(p.view().tx, at.tx + 50, 'the canvas panned');
  assert.deepEqual(p.sent(), []);
  assert.equal(b.style.left, px(B1.x));
});

test('D24 a box drawn with New box and then moved is sent as a box, then a box_change naming it', async () => {
  const p = open();
  await settle();
  p.$('[data-mode="arrange"]').click();
  p.$('.tools .newbox').click();
  p.fire(p.$('.world'), 'click', p.screen(1000, 1200));
  p.$('.boxform textarea').value = 'cost against time';
  p.fire(p.$('.boxform'), 'submit');
  await settle();
  const [made] = p.sent(), b = boxNode(p, made.params.id);
  assert.ok(b, 'drawn');
  b.focus();
  p.key('ArrowRight', b);
  p.key('Enter', b);
  await settle();
  assert.deepEqual(p.sent()[1], Object.assign({}, p.sent()[1], { method: 'box_change' }));
  assert.deepEqual(p.sent()[1].params, { to: made.params.id, x: made.params.x + 20, y: made.params.y, w: made.params.w, h: made.params.h });
});

// ---------- A component taller than the window opens at a readable scale ----------

const TALL = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'show-canvas', 'tall-matrix.json'), 'utf8'));

for (const served of [true, false]) {
  test('a component taller than the window opens with its smallest text at 12px or more, top-aligned, and pans (' + (served ? 'served' : 'export') + ')', async () => {
    const p = open({ data: TALL, served });
    await settle();
    const c = TALL.components[0];
    p.$('#r-m1 .open').click();
    const v = p.view(), sizes = [...c.svg.matchAll(/font-size="([\d.]+)"/g)].map(m => +m[1]);
    assert.ok(sizes.length, 'the fixture has text');
    assert.ok(Math.min(...sizes) * v.s >= 12 - 1e-9, 'the smallest text is ' + Math.min(...sizes) * v.s + 'px');
    const top = v.ty + c.y * v.s, left = v.tx + c.x * v.s, right = left + c.w * v.s;
    assert.ok(top >= 0 && top <= 48, 'its top is at the top of the view: ' + top);
    assert.ok(left >= 0 && right <= W, 'its width is in view');
    assert.ok(top + c.h * v.s > H, 'the rest is below');
    p.key('ArrowDown', p.doc.body);
    assert.ok(p.view().ty < v.ty, 'the reader pans down to it');
  });
}

test('a component that fits the window opens fitted, as before', async () => {
  const p = open();
  await settle();
  p.$('#r-c1 .open').click();
  close(p.view().s, Math.min(W * 0.8 / C1.w, H * 0.8 / C1.h), 'fitted at 80% of the view');
});

// ---------- Focus order in a component ----------

const focusables = f => f.querySelectorAll('*').filter(n => (n.tagName === 'BUTTON' && !n.hidden) ||
  (n.getAttribute('tabindex') !== null && +n.getAttribute('tabindex') >= 0));

test('focus order: a component\'s open button comes before its Source; in an open matrix the filter buttons come before its cells', async () => {
  const p = open({ data: withMatrix() });
  await settle();
  for (const id of ['c1', 'm1']) {
    const order = focusables(p.rep(id));
    assert.ok(order.indexOf(p.$('#r-' + id + ' .open')) >= 0);
    assert.ok(order.indexOf(p.$('#r-' + id + ' .open')) < order.indexOf(p.$('#r-' + id + ' .src')), id);
  }
  p.$('#r-m1 .open').click();
  const inM = focusables(p.rep('m1'));
  const firstCell = inM.findIndex(n => n.getAttribute('data-value') !== null);
  const chips = p.$$('#r-m1 .usebtn').map(b => inM.indexOf(b));
  assert.ok(firstCell >= 0, 'the cells take focus once open');
  assert.equal(chips.length, 3);
  assert.ok(Math.max(...chips) < firstCell, 'chips ' + chips + ' before the first cell ' + firstCell);
});

// ---------- A comment's thread names the component's point ----------

test('a comment on a value names the component\'s point and the value in its thread', async () => {
  const p = open();
  await settle();
  p.$('[data-mode="comment"]').click();
  p.fire(p.$('#r-c1 .body text[data-value="Round 1: 14"]'), 'click', p.screen(C1.x + C1.w / 2, C1.y + C1.h / 2));
  p.$('.pop textarea').value = 'why 14?';
  p.$('.pop .ok').click();
  await settle();
  // The comment as the server keeps it, read back from the log by the page on its next load.
  const [sent] = p.sent();
  const logged = Object.assign({ type: 'comment', at: '2026-11-28T10:00:00Z', by: 'user' }, sent.params);
  const q = open({ routes: url => (url.startsWith('/events?after=0') ? reply({ events: [logged], total: 1 }) : undefined) });
  await settle();
  const row = () => q.$$('#thread li').find(li => /why 14\?/.test(text(li)));
  assert.ok(row(), 'the comment is in the thread');
  if (!row().querySelector('.tbody')) row().querySelector('.thead').click();
  const crumb = row().querySelector('.crumb');
  assert.ok(crumb, 'the message has its crumb');
  assert.equal(text(crumb.querySelector('.path')), DATA.components[0].point);
  assert.equal(text(crumb.querySelector('.el')), '“Round 1: 14”');
});

// ---------- At 800px nothing is clipped and the page never scrolls sideways ----------

test('at 800px the banner buttons are icons, the tool row wraps, and the view column cannot widen the page', () => {
  const css = read('show', 'show.css');
  const narrow = css.match(/@media \(max-width:\s*900px\)\s*\{([\s\S]*?)\n\}/);
  assert.ok(narrow, 'show.css has a rule for narrow windows');
  assert.match(narrow[1], /\.work\s*\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)/, 'the one column may shrink below its content');
  assert.match(read('page', 'page.css'), /\.bar \.controls > \.seg button\.ico > span, \.bar \.controls > \.tool > span/, 'the banner buttons show their icons only');
  assert.match(css, /\n\.tools\s*\{[^}]*flex-wrap:\s*wrap/, 'the tool row wraps');
  assert.match(css, /\n\.zoombar\s*\{[^}]*flex-wrap:\s*wrap/, 'and its buttons');
});

// ---------- Round 2: what the page sends at the canvas's top-left edge is what /data keeps (keep_in) ----------

test('a New box near the canvas origin, dragged far past it, is sent and drawn at keep_in or further in', async () => {
  const p = open();
  await settle();
  const keep = DATA.keep_in;
  assert.equal(keep, 12);
  p.$('[data-mode="arrange"]').click();
  p.$('.tools .newbox').click();
  p.fire(p.$('.world'), 'click', p.screen(30, 30));
  p.$('.boxform textarea').value = 'near the origin';
  p.fire(p.$('.boxform'), 'submit');
  await settle();
  const [made] = p.sent();
  assert.ok(made.params.x >= keep && made.params.y >= keep, JSON.stringify(made.params));
  const b = boxNode(p, made.params.id);
  assert.deepEqual([b.style.left, b.style.top], [px(made.params.x), px(made.params.y)], 'drawn where it is sent');
  const from = p.screen(made.params.x + 100, made.params.y + 100);
  drag(p, b, [from.clientX, from.clientY], [from.clientX - 2000, from.clientY - 2000]);
  p.fire(b, 'pointerup', { clientX: from.clientX - 2000, clientY: from.clientY - 2000 });
  await settle();
  const moved = p.sent()[1].params;
  assert.deepEqual([moved.x, moved.y], [keep, keep]);
  assert.deepEqual([b.style.left, b.style.top], [px(keep), px(keep)], 'drawn where it is kept');
  b.focus();
  p.key('ArrowLeft', b, { altKey: true });
  p.key('ArrowUp', b);
  assert.deepEqual([b.style.left, b.style.top], [px(keep), px(keep)], 'the arrows stop at keep_in');
});

test('a component dragged or moved by the arrows past the canvas origin is sent and drawn at keep_in or further in', async () => {
  const p = open();
  await settle();
  const keep = DATA.keep_in;
  p.$('[data-mode="arrange"]').click();
  const handle = p.$('#r-c1 .open'), from = p.screen(C1.x + 50, C1.y + 50);
  drag(p, handle, [from.clientX, from.clientY], [from.clientX - 2000, from.clientY - 2000]);
  p.fire(handle, 'pointerup', { clientX: from.clientX - 2000, clientY: from.clientY - 2000 });
  await settle();
  assert.deepEqual(p.sent()[0].params, { component: 'c1', x: keep, y: keep });
  assert.deepEqual([p.rep('c1').style.left, p.rep('c1').style.top], [px(keep), px(keep)]);
  handle.focus();
  p.key('ArrowLeft', handle, { shiftKey: true });
  p.key('ArrowUp', handle);
  p.key('Enter', handle);
  await settle();
  assert.deepEqual(p.sent()[1].params, { component: 'c1', x: keep, y: keep });
});

// ---------- Round 2: a short, wide component that fits opens fitted, nothing cut ----------

const EXAMPLE = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'show-canvas', 'example-matrix.json'), 'utf8'));

test('the matrix kind\'s documented example, short and wide, opens fitted with nothing cut', async () => {
  const p = open({ data: EXAMPLE });
  await settle();
  const c = EXAMPLE.components[0];
  p.$('#r-m1 .open').click();
  const v = p.view();
  close(v.s, Math.min(W * 0.8 / c.w, H * 0.8 / c.h), 'fitted at 80% of the view');
  const left = v.tx + c.x * v.s, top = v.ty + c.y * v.s;
  assert.ok(left >= 0 && top >= 0 && left + c.w * v.s <= W && top + c.h * v.s <= H, 'the whole component is in view');
});
