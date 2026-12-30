// The details pop-up as the user meets it on the two pages that have one with a message box: the code-better dashboard
// (a task) and the research board (a question, an agent). Each page's own code and the shared page.js run on the
// stand-in shell (tests/dom.js); the tests act on the elements and read what the page shows and what it sent.
// Run with `node --test tests/*.test.js`.
const test = require('node:test');
const assert = require('node:assert/strict');
const { stand, loadBoard, read } = require('./harness');
const { shellDocument, mixedDocument, panelOn, text } = require('./dom');

// Two elements are the same one. Not assert.equal: its message for two stand-in elements walks the whole document.
const name = x => x && `<${x.tagName} class="${x.className}" id="${x.id}">`;
const same = (got, want) => assert.ok(got === want, `${name(got)} is not ${name(want)}`);

const NOW = Date.parse('2026-11-28T12:00:00Z') / 1000;
const at = h => new Date((NOW - h * 3600) * 1000).toISOString().slice(0, 19) + 'Z';

// The stand-in shell with the shared panel, and the document a page's own code sees: its listeners go on the body.
function shell(ids, extra = {}) {
  const doc = shellDocument();
  ids.forEach(([tag, id]) => { const x = doc.createElement(tag); x.id = id; doc.body.append(x); });
  const shared = panelOn(null, null, { document: doc, config: { agent: 'coordinator', capabilities: ['pins', 'decisions'] } });
  const mixed = mixedDocument(doc, ['pop', ...(extra.pageData ? [] : ['page-data'])]);
  const document = new Proxy(mixed, { get: (t, k) => (k === 'addEventListener' ? doc.body.addEventListener.bind(doc.body) : t[k]) });
  const c = shared.context;
  const env = {
    document, pageConversation: o => c.pageConversation(Object.assign({}, o, { served: false })),
    pageDecision: c.pageDecision, pageDecisionEvents: c.pageDecisionEvents, pageOpenDecisions: c.pageOpenDecisions,
    pageMarkdown: c.pageMarkdown, pageMarkdownText: c.pageMarkdownText, pageTime: c.pageTime, pageEscape: c.pageEscape,
    pageAgents: c.pageAgents, pagePopup: c.pagePopup, CSS: { escape: s => s },
  };
  return { doc, env, c };
}

// What both pages give a test: the pop-up and its parts, and the ways a user acts on it.
function controls(doc, conv, redraw) {
  const pop = () => doc.getElementById('pop');
  const box = () => pop().querySelector('textarea');
  const click = sel => { const x = doc.querySelector(sel); assert.ok(x, sel); x.click(); return x; };
  const submit = () => box().closest('form').dispatch('submit');
  const pressEnter = (extra = {}) => { const t = box(); t.form = { requestSubmit: submit }; return t.key('Enter', extra); };
  const comments = () => conv.log().filter(e => e.type === 'comment' && e.by === 'user' && e.text !== 'Check it.').map(e => [e.on, e.text]);
  return { doc, conv, redraw, pop, box, click, submit, pressEnter, comments };
}

function dashboard() {
  const { doc, env } = shell([['div', 'tables']]);
  const main = doc.createElement('main');
  main.className = 'view';
  main.rect = { left: 0, right: 700, width: 700, top: 50, bottom: 800, height: 750 };
  doc.body.append(main);
  Object.assign(env, { pageShowErrors: () => {}, pageHeading: () => {}, pageFetch: () => new Promise(() => {}), setInterval: () => {},
    addEventListener: () => {}, innerWidth: 1000, innerHeight: 800, getComputedStyle: stand() });
  const page = new Function(...Object.keys(env), read('code', 'dashboard.js') + '; return {render, conv, placePop};')(...Object.values(env));
  const data = (title, tasks) => ({ now: NOW, name: 'x', agents: [], git: {},
    tasks: tasks || [{ id: 'T1', task: title, mode: 'feature', status: 'todo' }],
    conversation: [
      { type: 'comment', id: 'c0', on: { kind: 'task', id: 'T1', title: 'T1 Export' }, text: 'Check it.', by: 'user', at: at(2) },
      { type: 'reply', id: 'r0', to: 'c0', text: 'Checked, fine.', by: 'coordinator', at: at(1) },
    ] });
  page.render(data('Export'));
  const p = controls(doc, page.conv, () => page.render(data('Export again')));
  p.open = () => p.click('[data-t="T1"]');
  p.opener = '.lab[data-t="T1"]';
  p.gone = () => page.render(data('', [{ id: 'T2', task: 'Other', status: 'todo' }]));
  p.label = 'Message about T1';
  p.on = { kind: 'task', id: 'T1', title: 'T1 Export' };
  p.modal = 'true';
  p.place = page.placePop;
  return p;
}

const question = (id, extra) => ({ id, status: 'in progress', owner: 'w2', title: id === 'Q-1' ? 'Page speed' : 'Other', priority: 'high',
  origin: { type: 'user' }, question: 'q?', summary: 'First.', ...extra });
const boardData = (summary, questions, on) => ({ now: NOW, brief: { title: 'Speed', status: 'running' }, logs: {}, sources: [], claims: [], decisions: [],
  questions: questions || [question('Q-1', { summary })],
  conversation: [
    { type: 'comment', id: 'c0', on, text: 'Check it.', by: 'user', at: at(2) },
    { type: 'reply', id: 'r0', to: 'c0', text: 'Checked, fine.', by: 'coordinator', at: at(1) },
  ] });

function board(kind = 'question', snapshot = null) {
  const { doc, env } = shell([['ul', 'agents']], { pageData: !!snapshot });
  if (snapshot) { const x = doc.createElement('script'); x.id = 'page-data'; x.textContent = JSON.stringify(snapshot); doc.body.append(x); }
  const row = doc.createElement('button');
  row.setAttribute('data-open', 'question:Q-1');
  doc.body.append(row);
  const map = doc.createElement('div'), content = doc.createElement('div');  // the map: its questions are drawn into it
  map.className = 'map'; content.id = 'content'; map.append(content); doc.body.append(map);
  const resized = [];
  env.addEventListener = (kind, act) => { if (kind === 'resize') resized.push(act); };
  const page = loadBoard('{render, conv, placePop}', env);
  const on = kind === 'question' ? { kind: 'question', id: 'Q-1', title: 'Page speed' } : { kind: 'agent', id: 'w2', title: 'w2' };
  page.render(snapshot || boardData('First.', null, on));
  const p = controls(doc, page.conv, () => page.render(boardData('Second.', [question('Q-1', { summary: 'Second.', title: 'Page speed now' })], on)));
  p.open = () => p.click(kind === 'question' ? '[data-open="question:Q-1"]' : '[data-a="w2"]');
  p.gone = () => page.render(boardData('', [question('Q-2')], on));
  p.opener = kind === 'question' ? '.map .q[data-q="Q-1"]' : '[data-a="w2"]';
  p.label = kind === 'question' ? 'Ask or comment on this question' : "Message about w2's work";
  p.on = on;
  p.modal = null;
  p.place = page.placePop;
  p.resize = () => resized.forEach(act => act());
  return p;
}

const PAGES = [['the dashboard', dashboard], ["the board's question", () => board('question')], ["the board's agent", () => board('agent')]];

for (const [name, load] of PAGES) {
  test(`${name}: the pop-up opens as a dialog named by its title, which takes the focus, with a labelled message box`, () => {
    const p = load();
    p.open();
    assert.equal(p.pop().getAttribute('role'), 'dialog');
    assert.equal(p.pop().getAttribute('aria-modal'), p.modal);
    const title = p.pop().querySelector('h3');
    same(p.doc.activeElement, title);
    assert.deepEqual([title.id, p.pop().getAttribute('aria-labelledby')], ['pop-title', 'pop-title']);
    assert.equal(p.box().getAttribute('aria-label'), p.label);
    assert.equal(p.box().getAttribute('placeholder'), p.label);
    assert.ok(p.box().closest('.sec').querySelector('ul.thread'), 'the box is in the Conversation section');
  });

  test(`${name}: Tab stays inside the pop-up`, () => {
    const p = load();
    p.open();
    const all = p.pop().querySelectorAll('button, textarea, [tabindex]'), first = all[0], last = all[all.length - 1];
    last.focus();
    assert.ok(last.key('Tab').defaultPrevented);
    same(p.doc.activeElement, first);
    assert.ok(first.key('Tab', { shiftKey: true }).defaultPrevented);
    same(p.doc.activeElement, last);
  });

  test(`${name}: Escape and the × close the pop-up and give the focus back to what opened it`, () => {
    for (const close of [p => p.box().key('Escape'), p => p.pop().querySelector('.x').click()]) {
      const p = load(), anchor = p.open();
      close(p);
      same(p.pop(), null);
      same(p.doc.activeElement, anchor);
    }
  });

  test(`${name}: a click outside closes the pop-up; a click inside it, on a form or on a thread's box does not`, () => {
    const p = load();
    p.open();
    p.pop().querySelector('.thread').click();
    p.box().click();
    p.doc.querySelector('#noteform').click();
    const why = p.doc.createElement('div');
    why.className = 'why';
    p.doc.body.append(why);
    why.click();
    why.key('Escape');  // Escape in a thread's box is that box's: it does not close the pop-up
    assert.ok(p.pop());
    p.doc.querySelector('#toast').click();
    same(p.pop(), null);
  });

  test(`${name}: what is typed, the focus and the scroll stay while the page redraws the pop-up`, () => {
    const p = load();
    p.open();
    const before = p.box();
    before.input('half a sentence');
    before.focus();
    p.pop().scrollTop = 40;
    p.redraw();
    assert.ok(p.box() !== before, 'the pop-up was drawn again');
    assert.equal(p.box().value, 'half a sentence');
    same(p.doc.activeElement, p.box());
    assert.equal(p.pop().scrollTop, 40);
  });

  test(`${name}: a redraw leaves the focus where it was when the box did not have it`, () => {
    const p = load();
    p.open();
    p.box().input('kept');
    const elsewhere = p.doc.querySelector('#note');
    elsewhere.focus();
    p.redraw();
    assert.equal(p.box().value, 'kept');
    same(p.doc.activeElement, elsewhere);
  });

  test(`${name}: the thread about the record is open inside the pop-up, and stays so over a redraw`, () => {
    const p = load();
    p.open();
    for (let i = 0; i < 2; i++) {
      const thread = p.pop().querySelector('ul.thread');
      assert.match(text(thread), /Check it\./);
      assert.match(text(thread), /Checked, fine\./);
      assert.equal(thread.querySelectorAll('.tacts button').length, 0);
      p.redraw();
    }
  });

  test(`${name}: Send and Enter send the message about the record shown, and empty the box`, () => {
    for (const send of [p => p.submit(), p => p.pressEnter()]) {
      const p = load();
      p.open();
      p.box().input('  Why?  ');
      assert.ok(send(p).defaultPrevented);
      assert.deepEqual(JSON.parse(JSON.stringify(p.comments())), [[p.on, 'Why?']]);
      assert.equal(p.box().value, '');
      assert.match(text(p.pop().querySelector('ul.thread')), /Why\?/);
    }
  });

  test(`${name}: Shift+Enter and an empty box send nothing`, () => {
    const p = load();
    p.open();
    p.box().input('two');
    assert.ok(!p.pressEnter({ shiftKey: true }).defaultPrevented);
    p.box().input('   ');
    p.submit();
    assert.deepEqual(p.comments(), []);
    same(p.doc.activeElement, p.box());
  });

  test(`${name}: the dialog keeps its name over a redraw`, () => {
    const p = load();
    p.open();
    p.redraw();
    assert.equal(p.pop().getAttribute('aria-labelledby'), 'pop-title');
    assert.equal(p.pop().querySelector('h3').id, 'pop-title');
  });

  test(`${name}: after a message, and once what opened it is drawn again, Escape gives the focus back there`, () => {
    const p = load(), opener = p.click(p.opener);
    p.box().input('Why?');
    p.submit();
    p.redraw();
    const now = p.doc.querySelector(p.opener);
    assert.ok(now && now !== opener, 'the opener was drawn again');
    p.box().key('Escape');
    same(p.pop(), null);
    same(p.doc.activeElement, now);
  });

  test(`${name}: the pop-up closes when its record is gone`, () => {
    if (name === "the board's agent") return;  // an agent's pop-up stays: it says the agent is not working
    const p = load();
    p.open();
    p.gone();
    same(p.pop(), null);
  });
}

test('the dashboard puts the scroll back after a redraw, also where new content would reset it', () => {
  const p = dashboard();
  p.open();
  const pop = p.pop(), written = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(pop), 'innerHTML');
  Object.defineProperty(pop, 'innerHTML', { get: written.get, set(v) { written.set.call(this, v); this.scrollTop = 0; } });
  pop.scrollTop = 40;
  p.redraw();
  assert.equal(p.pop().scrollTop, 40);
});

test('a board written by render has a pop-up with the conversation and no message box', () => {
  const data = boardData('First.', null, { kind: 'question', id: 'Q-1', title: 'Page speed' });
  const p = board('question', data);
  p.open();
  same(p.pop().querySelector('textarea'), null);
  same(p.pop().querySelector('form'), null);
  assert.match(text(p.pop().querySelector('ul.thread')), /Check it\./);
});

for (const [name, load] of PAGES) {
  test(`${name}: the pop-up stays in the window when what it was opened from has scrolled above it`, () => {
    const p = load();
    p.open();
    p.place({ closest: () => null, getBoundingClientRect: () => ({ left: 100, right: 200, width: 100, top: -300, bottom: -280, height: 20 }) });
    assert.ok(parseFloat(p.pop().style.top) >= 0, String(p.pop().style.top));
  });
}

test('the board: a question that has the focus keeps it when the map is drawn again', () => {
  const p = board(), dot = p.doc.querySelector(p.opener);
  dot.focus();
  p.redraw();
  const now = p.doc.querySelector(p.opener);
  assert.ok(now && now !== dot, 'the map was drawn again');
  same(p.doc.activeElement, now);
});

test('the board: an open pop-up is placed again when the window changes size', () => {
  const p = board();
  p.resize();  // with none open
  p.open();
  p.pop().style.top = '900px';
  p.resize();
  assert.notEqual(p.pop().style.top, '900px');
});
