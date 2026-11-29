(function () {
  // show-better's board: the canvas of components, laid out by the server (page data, as /data serves it), that the
  // reader pans and zooms, opens one component of in place, and reads a value's source in. Served, it is the shared
  // shell with the page.js conversation, and the header holds Read, Comment, Arrange and Export. Exported, it is
  // page.html with the data inside (#show-data) and no page.js: no conversation, no modes, no Export, and no request.
  // All places are canvas units (1 unit = 1 CSS px at zoom 1): the world is moved and scaled by one transform.
  function el(tag, cls, text) { var x = document.createElement(tag); if (cls) x.className = cls; if (text != null) x.textContent = text; return x; }
  function esc(t) { return String(t == null ? '' : t).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }

  var served = !!document.getElementById('page-config');
  if (!served) document.body.classList.add('static');
  var PAD = 24;          // the margin around the whole map, in screen px
  var OPEN = 0.8;        // an open component fills this much of the view, so its neighbours show at the edges
  var READABLE = 12;     // an open component's smallest text is at least this many px, unless it fits the view whole
  var STEP = 1.25, WHEEL = 1.1, PAN = 80, DRAG = 4;
  var BOX = { w: 600, h: 400 };  // a new box's size, in canvas units, when the page data gives no box_min
  var LEAST = { w: 120, h: 80 };  // no box is resized below this, in canvas units
  var KEY = 'show-view:' + location.pathname;

  var cv = document.querySelector('.cv'), world = document.querySelector('.world'), stateLine = document.querySelector('.cvstate');
  var hintLine = document.querySelector('.tools .hint');
  var newBox = document.querySelector('.tools .newbox'), form = document.querySelector('.boxform');
  var note = form.querySelector('textarea'), noteErr = form.querySelector('.err');
  var pop = served ? document.querySelector('.pop') : null;
  var view = { s: 1, tx: 0, ty: 0 }, whole = true, size = { w: 1, h: 1 };
  var data = null, comps = {}, boxes = {}, opened = null, lastOpened = null, passageOf = null, passageFrom = null;
  // The source passage: the shared details pop-up (page.css .qpop), placed over the open component.
  var passage = el('div', 'qpop passage'); passage.hidden = true; passage.setAttribute('role', 'dialog');
  passage.setAttribute('aria-labelledby', 'passage-title');
  cv.append(passage);
  var mode = 'read', placing = false, draft = null, comments = null, conv = null, items = [], seq = 0;

  // ---------- The view: one transform for the whole world ----------
  function dims() { return { W: cv.clientWidth || 1, H: cv.clientHeight || 1 }; }
  function origin() { var r = cv.getBoundingClientRect(); return { x: r.left || 0, y: r.top || 0 }; }
  function apply(animate) {
    world.classList.toggle('anim', !!animate);
    world.style.transform = 'translate(' + view.tx + 'px, ' + view.ty + 'px) scale(' + view.s + ')';
    world.style.setProperty('--zoom', String(view.s));  // what keeps a box's corner handle the same size on screen
    if (passageOf) placePassage();
  }
  // Fit the rectangle (x, y, w, h) into a room of rw x rh screen px, centred in the view.
  function fit(x, y, w, h, rw, rh, animate) {
    var d = dims(), s = Math.min(rw / Math.max(1, w), rh / Math.max(1, h));
    view = { s: s, tx: (d.W - w * s) / 2 - x * s, ty: (d.H - h * s) / 2 - y * s };
    apply(animate);
  }
  function fitScale() { var d = dims(); return Math.min((d.W - 2 * PAD) / size.w, (d.H - 2 * PAD) / size.h); }
  function showWhole(animate) {
    var d = dims(), back = opened || lastOpened;
    closeComponent();
    fit(0, 0, size.w, size.h, d.W - 2 * PAD, d.H - 2 * PAD, animate);
    whole = true;
    return back;
  }
  // Zoom by F about the screen point (px, py) in the view.
  // Every zoom, by wheel, buttons or pinch, stays within a quarter of the whole map and four times its size.
  function clampScale(s) { return Math.max(fitScale() / 4, Math.min(4, s)); }
  function zoomAt(f, px, py, animate) {
    var s = clampScale(view.s * f);
    f = s / view.s;
    view = { s: s, tx: px - (px - view.tx) * f, ty: py - (py - view.ty) * f };
    whole = false;
    apply(animate);
  }
  // A place the user gives a component or a box, kept the page data's keep_in from the canvas's top and left, as the
  // server keeps it: what the page draws and sends is what a reload draws.
  function keep(v) { return Math.max((data && data.keep_in) || 0, v); }
  function toCanvas(clientX, clientY) {
    var o = origin();
    return { x: (clientX - o.x - view.tx) / view.s, y: (clientY - o.y - view.ty) / view.s };
  }

  // ---------- The canvas: groups, links, boxes and components, from the page data ----------
  function place(node, r) {
    node.style.left = r.x + 'px'; node.style.top = r.y + 'px'; node.style.width = r.w + 'px'; node.style.height = r.h + 'px';
  }
  function source(c) { var s = c.source || {}; return typeof s === 'string' ? { text: s } : s; }
  function sourceLine(c) { var s = source(c); return (s.text || '') + (s.section ? ', ' + s.section : ''); }
  function pointOf(id) { return comps[id] ? comps[id].point : id; }
  // What a component leads to, for a screen reader: "Leads to: <point>, <label>; …".
  function linksText(c) {
    var out = (c.links || []).map(function (l) {
      var p = String(pointOf(l.to) || '').replace(/[.?!…]$/, '');
      return l.label ? p + ', ' + l.label : p;
    });
    return out.length ? 'Leads to: ' + out.join('; ') + '.' : '';
  }
  function rep(id) { return document.getElementById('r-' + id); }
  function values(f) { return f.querySelectorAll('[data-value]'); }
  // In focus order: the component's own button (closed), its filter buttons, if any, its values (open), then Source.
  // Closed, the button is described by the component's text equivalent and the links it leads to.
  function figure(c) {
    var f = el('figure', 'rep'), body = el('div', 'body');
    f.id = 'r-' + c.id; f.dataset.id = c.id; f.setAttribute('tabindex', '-1'); f.setAttribute('aria-label', c.point);
    place(f, c);
    body.innerHTML = c.svg || '';
    var open = el('button', 'open'); open.type = 'button'; open.setAttribute('aria-label', c.point);
    f.append(open);
    filters(f, body);
    var src = el('button', 'src', 'Source: ' + sourceLine(c)); src.type = 'button';
    f.append(el('p', 'kind', c.name || ''), el('figcaption', 'point', c.point), body, src);
    var described = [];
    [['t-', String(c.text || '').replace(/\s+/g, ' ').trim()], ['l-', linksText(c)]].forEach(function (d) {
      if (!d[1]) return;
      var sr = el('p', 'sr', d[1]); sr.id = d[0] + c.id; f.append(sr); described.push(sr.id);
    });
    if (described.length) open.setAttribute('aria-describedby', described.join(' '));
    values(f).forEach(function (v) { v.setAttribute('tabindex', '-1'); });
    if (chipsOf(f).length) setUse(f, chipsOf(f)[0].getAttribute('data-use'));
    return f;
  }

  // ---------- A matrix's use-case filter: chips drawn with data-role="filter-use" ----------
  // Each chip gets a native button over it, named by its label, so the filter works from the keyboard and above the
  // component's own button. A use dims the rows whose data-tags lack it and recounts each option over the rows in view.
  function chipsOf(f, use) {
    return Array.prototype.filter.call(f.querySelectorAll('[data-role="filter-use"]'), function (n) { return use == null || n.getAttribute('data-use') === use; });
  }
  // The buttons go into F before the drawing (BODY, not yet in F), so they come before its values in focus order.
  function filters(f, body) {
    var seen = [];
    chipsOf(body).forEach(function (n) {
      var use = n.getAttribute('data-use');
      if (seen.indexOf(use) >= 0) return;
      seen.push(use);
      var label = chipsOf(body, use).map(function (x) { return x.textContent.trim(); }).filter(Boolean)[0] || use;
      var b = el('button', 'usebtn'); b.type = 'button'; b.dataset.use = use; b.setAttribute('aria-label', label);
      f.append(b);
    });
  }
  // Each chip's button over its drawn chip, in the component's own units (the world's scale taken out).
  function placeChips(f) {
    var box = f.getBoundingClientRect(), s = view.s || 1;
    f.querySelectorAll('.usebtn').forEach(function (b) {
      var rect = chipsOf(f, b.dataset.use).filter(function (n) { return n.tagName.toLowerCase() === 'rect'; })[0];
      var r = rect && rect.getBoundingClientRect();
      if (!r || !r.width) return;
      b.style.left = (r.left - box.left) / s + 'px'; b.style.top = (r.top - box.top) / s + 'px';
      b.style.width = r.width / s + 'px'; b.style.height = r.height / s + 'px';
    });
  }
  function tagsOf(row) { return String(row.getAttribute('data-tags') || '').split(/[\s,]+/).filter(Boolean); }
  function setUse(f, use) {
    var all = chipsOf(f)[0], first = all ? all.getAttribute('data-use') : 'all', shown = {};
    f.querySelectorAll('[data-role="filter-row"]').forEach(function (row) {
      var i = row.getAttribute('data-row'), on = use === first || tagsOf(row).indexOf(use) >= 0;
      shown[i] = on;
      f.querySelectorAll('[data-row="' + i + '"]').forEach(function (n) { n.classList.toggle('dim', !on); });
    });
    var inView = Object.keys(shown).filter(function (i) { return shown[i]; }).length;
    f.querySelectorAll('[data-role="filter-count"]').forEach(function (c) {
      var j = c.getAttribute('data-option'), yes = 0, partly = 0;
      f.querySelectorAll('[data-mark][data-option="' + j + '"]').forEach(function (m) {
        if (!shown[m.getAttribute('data-row')]) return;
        if (m.getAttribute('data-mark') === 'yes') yes++;
        else if (m.getAttribute('data-mark') === 'partly') partly++;
      });
      c.textContent = yes + ' yes, ' + partly + ' partly of ' + inView;
    });
    chipsOf(f).forEach(function (n) { n.classList.toggle('on', n.getAttribute('data-use') === use); });
    f.querySelectorAll('.usebtn').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.use === use)); });
  }
  function linksSvg(d) {
    var w = size.w, h = size.h;
    var out = '<svg class="links" width="' + w + '" height="' + h + '" viewBox="0 0 ' + w + ' ' + h + '" aria-hidden="true">' +
      '<defs><marker id="show-arrow" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">' +
      '<path d="M0 0L10 5L0 10z"/></marker></defs>';
    (d.links || []).forEach(function (l) {
      var pts = (l.path || []).map(function (p) { return (+p[0]) + ' ' + (+p[1]); });
      if (pts.length < 2) return;
      out += '<path class="link" d="M' + pts.join(' L') + '" marker-end="url(#show-arrow)"/>';
      if (l.label && l.label_at) out += '<text x="' + (+l.label_at[0]) + '" y="' + (+l.label_at[1]) + '">' + esc(l.label) + '</text>';
    });
    return out + '</svg>';
  }
  // A box: its note, Delete box, and in Arrange a corner handle; it takes focus in Arrange, where the arrows move it.
  function drawBox(b) {
    var node = el('div', 'box'); node.dataset.id = b.id; place(node, b);
    node.setAttribute('role', 'group'); node.setAttribute('aria-label', 'Box: ' + b.note);
    node.append(el('p', 'bkind', 'Box for the agent'), el('p', 'bnote', b.note));
    var del = el('button', 'btn btn--quiet btn--sm del', 'Delete box'); del.type = 'button';
    del.setAttribute('aria-label', 'Delete box: ' + b.note);
    var keys = el('p', 'sr', 'Arrows move the box, Shift and the arrows resize it, Alt moves by 100, Enter drops it.');
    keys.id = 'k-' + b.id; node.setAttribute('aria-describedby', keys.id);
    var grip = el('span', 'grip'); grip.setAttribute('aria-hidden', 'true');
    node.append(del, keys, grip);
    if (mode === 'arrange') node.setAttribute('tabindex', '0');
    world.append(node);
    boxes[b.id] = { box: b, node: node };
  }
  function removeBox(id) { if (boxes[id]) { boxes[id].node.remove(); delete boxes[id]; } }
  function build(d) {
    data = d; comps = {}; boxes = {}; opened = lastOpened = passageOf = null;
    size = { w: Math.max(1, (d.size && d.size.w) || 1), h: Math.max(1, (d.size && d.size.h) || 1) };
    world.replaceChildren();
    world.style.width = size.w + 'px'; world.style.height = size.h + 'px';
    (d.components || []).forEach(function (c) { comps[c.id] = c; });
    (d.groups || []).forEach(function (g) {
      var node = el('div', 'grp'); place(node, g); node.append(el('span', '', g.title)); world.append(node);
    });
    world.insertAdjacentHTML('beforeend', linksSvg(d));
    (d.boxes || []).forEach(drawBox);
    (d.components || []).forEach(function (c) { world.append(figure(c)); });
    Object.keys(comps).forEach(function (id) { if (rep(id)) placeChips(rep(id)); });
    var empty = !(d.components || []).length && !(d.boxes || []).length;
    stateLine.textContent = empty ? 'The agent is preparing the canvas.' : '';
    stateLine.hidden = !empty;
  }
  function fill(d) {
    document.documentElement.lang = d.lang || 'en';
    if (d.title) document.title = d.title;
    var title = document.getElementById('title'), goal = document.getElementById('goal');
    if (title) title.textContent = d.title || '';
    if (goal && d.question) { goal.classList.add('question'); goal.textContent = d.question; goal.hidden = false; }
  }

  // ---------- Read: open a component in place, and a value's source passage ----------
  // The smallest text of a component's drawing, in canvas units: a drawing is drawn at its own size in its cell (its
  // cell is sized from its frame), so 1 unit of its viewBox is 1 canvas unit.
  function smallestText(f) {
    var least = Infinity;
    f.querySelectorAll('.body [font-size]').forEach(function (n) {
      var size = parseFloat(n.getAttribute('font-size'));
      if (size > 0 && size < least) least = size;
    });
    return least;
  }
  // Open in place: fitted with its neighbours at the edges, unless at that scale its smallest text would be under
  // READABLE px and the component, read at READABLE px, is taller than the view. Then it opens at that scale, its top
  // at the top of the view, centred across (or at the left when wider), and the reader pans down to the rest. A wide,
  // short component opens fitted: nothing of it is cut.
  function openComponent(id, animate) {
    var c = comps[id], f = rep(id); if (!c || !f) return;
    var wasFocused = document.activeElement === f.querySelector('.open');
    if (opened && opened !== id) closeComponent();
    opened = lastOpened = id;
    f.classList.add('sel');
    f.querySelector('.open').hidden = true;
    values(f).forEach(function (v) {
      v.setAttribute('tabindex', '0'); v.setAttribute('role', 'button');
      v.setAttribute('aria-label', v.getAttribute('data-value') + ': show its source');
    });
    var d = dims(), fitted = Math.min(d.W * OPEN / Math.max(1, c.w), d.H * OPEN / Math.max(1, c.h));
    var readable = Math.ceil(READABLE / smallestText(f) * 1e4) / 1e4;  // rounded up: never under READABLE px
    if (fitted >= readable || c.h * readable <= d.H - 2 * PAD) {
      fit(c.x, c.y, c.w, c.h, d.W * OPEN, d.H * OPEN, animate);
    } else {
      var w = c.w * readable;
      view = { s: readable, tx: (w <= d.W - 2 * PAD ? (d.W - w) / 2 : PAD) - c.x * readable, ty: PAD - c.y * readable };
      apply(animate);
    }
    whole = false;
    hint(true);
    if (wasFocused) f.focus();
  }
  // The Esc hint: only while a component is open, and only on the served page.
  function hint(on) { if (hintLine) hintLine.hidden = !(on && served); }
  function closeComponent() {
    if (!opened) return;
    var f = rep(opened);
    hidePassage();
    if (f) {
      f.classList.remove('sel');
      f.querySelector('.open').hidden = false;
      values(f).forEach(function (v) { v.setAttribute('tabindex', '-1'); v.removeAttribute('role'); v.removeAttribute('aria-label'); });
    }
    opened = null;
    hint(false);
  }
  function section(label, nodes) {
    var sec = el('div', 'sec');
    sec.append(el('h4', 'section-h', label));
    nodes.forEach(function (n) { sec.append(n); });
    return sec;
  }
  function showSource(id, value) {
    var c = comps[id], s = source(c);
    var quote = (value && value.getAttribute('data-source')) || s.quote, said = value ? value.getAttribute('data-value') : null;
    passage.replaceChildren();
    var x = el('button', 'x', '×'); x.type = 'button'; x.setAttribute('aria-label', 'Close the source passage');
    var hd = el('div', 'hd'), h3 = el('h3', '', s.text || 'Source'), bd = el('div', 'bd');
    h3.id = 'passage-title'; h3.setAttribute('tabindex', '-1');
    hd.append(el('p', 'kind', said ? 'Source of ' + said : 'Source'), h3);
    if (s.section) hd.append(el('p', 'full', 'Section: ' + s.section));
    if (quote) bd.append(section('Passage', [el('blockquote', '', quote)]));
    if (s.url) {
      var a = el('a', '', 'Open the source');
      if (/^https?:\/\//i.test(s.url)) { a.setAttribute('href', s.url); a.setAttribute('target', '_blank'); a.setAttribute('rel', 'noopener'); }
      else a.textContent = s.url;
      var p = el('p'); p.append(a);
      bd.append(section('Report', [p]));
    }
    passage.append(x, hd);
    if (bd.children.length) passage.append(bd);
    passageFrom = document.activeElement !== document.body ? document.activeElement : null;
    passage.hidden = false;
    passageOf = id;
    placePassage();
    h3.focus();
  }
  // Over the lower part of the open component, inside the window.
  function placePassage() {
    var c = passageOf && comps[passageOf]; if (!c) return;
    var o = origin(), w = passage.offsetWidth || 0, h = passage.offsetHeight || 0;
    var left = o.x + view.tx + (c.x + c.w / 2) * view.s - w / 2, top = o.y + view.ty + (c.y + c.h) * view.s - h - PAD;
    passage.style.left = Math.max(PAD / 2, Math.min(left, innerWidth - w - PAD / 2)) + 'px';
    passage.style.top = Math.max(o.y + PAD / 2, Math.min(top, innerHeight - h - PAD / 2)) + 'px';  // under the header
  }
  function hidePassage() {
    if (!passageOf) return;
    passage.hidden = true;
    passageOf = null;
    var back = passageFrom; passageFrom = null;
    if (back && document.contains(back)) back.focus();
  }

  // ---------- Pointer: drag pans, or moves a component in Arrange; two fingers pinch; the wheel zooms ----------
  // pointerup and pointercancel are caught on the window before anything else sees them, so a control that stops its
  // own pointerup, such as a filter inside a drawing, cannot leave a drag running (S12).
  var pts = {}, drag = null, pinch = null, released = null;
  function count() { return Object.keys(pts).length; }
  function mid() {
    var k = Object.keys(pts), a = pts[k[0]], b = pts[k[1]];
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) };
  }
  cv.addEventListener('pointerdown', function (e) {
    if (e.pointerType === 'mouse' && e.button) return;
    if (form.contains(e.target) || passage.contains(e.target)) return;
    if (e.target.closest && (e.target.closest('.usebtn') || e.target.closest('[data-role="filter-use"]'))) return;  // a chip filters
    pts[e.pointerId] = { x: e.clientX, y: e.clientY };
    released = null;
    if (count() === 2) {
      if (drag && drag.rep) place(drag.rep.node, comps[drag.rep.id]);
      var m = mid(); pinch = { x: m.x, y: m.y, d: Math.max(1, m.d), s: view.s, tx: view.tx, ty: view.ty }; drag = null;
      return;
    }
    if (count() > 2) return;
    var f = mode === 'arrange' && e.target.closest ? e.target.closest('.rep') : null;
    var bx = mode === 'arrange' && !f && e.target.closest && !e.target.closest('.del') ? e.target.closest('.box') : null;
    if (bx && !boxes[bx.dataset.id]) bx = null;  // the draft of a new box stays put
    drag = { x: e.clientX, y: e.clientY, tx: view.tx, ty: view.ty, moved: false, rep: f ? { id: f.dataset.id, node: f } : null,
      box: bx ? { id: bx.dataset.id, node: bx, resize: !!e.target.closest('.grip') } : null };
  });
  window.addEventListener('pointermove', function (e) {
    if (pts[e.pointerId]) pts[e.pointerId] = { x: e.clientX, y: e.clientY };
    if (pinch && count() === 2) {
      var m = mid(), o = origin(), s = clampScale(pinch.s * m.d / pinch.d), f = s / pinch.s;
      var px = pinch.x - o.x, py = pinch.y - o.y;
      view = { s: s, tx: (m.x - o.x) - (px - pinch.tx) * f, ty: (m.y - o.y) - (py - pinch.ty) * f };
      whole = false;
      return apply(false);
    }
    if (!drag || !pts[e.pointerId]) return;
    if (e.pointerType === 'mouse' && e.buttons === 0) return end(e);  // released outside the window
    var dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (Math.abs(dx) + Math.abs(dy) > DRAG) drag.moved = true;
    if (!drag.moved) return;
    if (drag.rep) {
      var c = comps[drag.rep.id];
      lift(drag.rep.node);
      drag.rep.node.style.left = keep(c.x + dx / view.s) + 'px'; drag.rep.node.style.top = keep(c.y + dy / view.s) + 'px';
      return;
    }
    if (drag.box) return place(drag.box.node, boxAfter(drag.box, dx, dy));
    view.tx = drag.tx + dx; view.ty = drag.ty + dy; whole = false;
    apply(false);
  });
  // Where a box goes when the pointer has moved by (dx, dy) screen px: moved, or resized by its corner handle.
  function boxAfter(held, dx, dy) {
    var b = boxes[held.id].box;
    if (held.resize) return { x: b.x, y: b.y, w: Math.max(LEAST.w, Math.round(b.w + dx / view.s)), h: Math.max(LEAST.h, Math.round(b.h + dy / view.s)) };
    return { x: keep(Math.round(b.x + dx / view.s)), y: keep(Math.round(b.y + dy / view.s)), w: b.w, h: b.h };
  }
  function end(e) {
    if (e && e.pointerId != null) delete pts[e.pointerId];
    if (pinch) { if (count() < 2) pinch = null; drag = null; return; }
    var d = drag; drag = null;
    if (!d || !d.moved) return;
    // The click a browser fires where a drag ends, on what it ends over, is no click: it is known by its place.
    released = { x: e.clientX, y: e.clientY };
    if (d.box) {
      if (!boxes[d.box.id]) return;
      if (e.type === 'pointercancel') return place(d.box.node, boxes[d.box.id].box);
      return dropBox(d.box.id, boxAfter(d.box, e.clientX - d.x, e.clientY - d.y));
    }
    if (!d.rep) return;
    var c = comps[d.rep.id];
    if (e.type === 'pointercancel') return place(d.rep.node, c);  // the browser took the pointer: no drop
    drop(c.id, keep(Math.round(c.x + (e.clientX - d.x) / view.s)), keep(Math.round(c.y + (e.clientY - d.y) / view.s)));
  }
  // A component moved by the user: drawn above the others, and sent once; a refused move puts it back.
  function lift(node) {
    document.querySelectorAll('.rep.lifted').forEach(function (n) { if (n !== node) n.classList.remove('lifted'); });
    node.classList.add('lifted');
  }
  function drop(id, x, y) {
    var c = comps[id], node = rep(id), was = { x: c.x, y: c.y };
    if (keyMove && keyMove.id === id) keyMove = null;  // a keyboard move not dropped is stale once the component drops
    c.x = x; c.y = y;
    place(node, c); lift(node);
    send('move', { component: id, x: x, y: y }, 'Move of ' + short(c.point), null, function () {
      c.x = was.x; c.y = was.y; place(node, c);
    });
  }
  // A box moved or resized by the user (D24): sent once, as its new place and size; a refused change puts it back.
  function dropBox(id, r) {
    var held = boxes[id]; if (!held) return;
    var b = held.box, was = { x: b.x, y: b.y, w: b.w, h: b.h };
    if (keyBox && keyBox.id === id) keyBox = null;
    held.box = Object.assign({}, b, r);
    place(held.node, held.box);
    send('box_change', { to: id, x: r.x, y: r.y, w: r.w, h: r.h }, 'Change of box “' + short(b.note) + '”', function () {
      changed[id] = { x: r.x, y: r.y, w: r.w, h: r.h };
    }, function () {
      if (boxes[id]) { boxes[id].box = Object.assign({}, boxes[id].box, was); place(boxes[id].node, boxes[id].box); }
    });
  }
  window.addEventListener('pointerup', end, true);
  window.addEventListener('pointercancel', end, true);
  cv.addEventListener('wheel', function (e) {
    if (passage.contains(e.target) || form.contains(e.target)) return;  // they scroll themselves
    e.preventDefault();
    if (!e.deltaY) return;
    var o = origin();
    zoomAt(e.deltaY < 0 ? WHEEL : 1 / WHEEL, e.clientX - o.x, e.clientY - o.y, false);
  }, { passive: false });
  window.addEventListener('resize', function () { if (whole && data) showWhole(false); });
  function short(text) { text = String(text || ''); return text.length > 40 ? text.slice(0, 39) + '…' : text; }

  // ---------- Clicks: one listener for the whole canvas ----------
  cv.addEventListener('click', function (e) {
    var t = e.target;
    if (released && Math.abs(e.clientX - released.x) < 1 && Math.abs(e.clientY - released.y) < 1) {
      released = null; e.preventDefault(); e.stopPropagation(); return;
    }
    if (form.contains(t) || !t.closest) return;
    if (passage.contains(t)) { if (t.closest('.x')) hidePassage(); return; }
    var f = t.closest('.rep');
    if (comments && f && comments.click(e, function () { openPop(f, t, e.clientX, e.clientY); }, openEdit)) return;
    var chip = f && (t.closest('.usebtn') || t.closest('[data-role="filter-use"]'));
    if (chip) return setUse(f, chip.getAttribute('data-use'));
    if (mode === 'arrange') {
      var del = t.closest('.del');
      if (del) return deleteBox(del.closest('.box').dataset.id);
      if (placing) return startBox(e.clientX, e.clientY);
      return;
    }
    if (!f) return;
    var id = f.dataset.id;
    if (opened !== id) return openComponent(id, true);
    if (t.closest('.src')) return showSource(id, null);
    var v = t.closest('[data-value]');
    if (v) showSource(id, v);
  });

  // ---------- Keys: Esc returns, arrows pan, Enter on a value shows its source ----------
  function typing(t) { return !!t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName || '') || !!t.isContentEditable); }
  function popOpen() { return !!pop && !pop.hidden; }
  // The element, when it and every box around it is shown: a field hidden while it had focus is not being typed in.
  function shown(node) { for (var n = node; n && n.nodeType === 1; n = n.parentNode) if (n.hidden) return null; return node; }
  function escape(e) {
    if (popOpen()) { comments.close(); return; }
    if (keyMove) { putBack(); return; }
    if (keyBox) { putBoxBack(); return; }
    if (placing) { placing = false; newBox.setAttribute('aria-pressed', 'false'); cv.classList.remove('placing'); return; }
    if (!form.hidden) { cancelBox(); return; }
    if (typing(e.target)) return;
    if (passageOf) { hidePassage(); return; }
    var back = showWhole(true);
    if (back && rep(back)) rep(back).querySelector('.open').focus();
  }
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') return escape(e);
    var t = e.target;
    // A focused box in Arrange: before the check for Alt, which its keys use.
    if (mode === 'arrange' && t && t.classList && t.classList.contains('box') && boxes[t.dataset.id] && !e.metaKey && !e.ctrlKey &&
        keyArrangeBox(e, t.dataset.id)) return;
    if (typing(t) || popOpen() || e.metaKey || e.ctrlKey || e.altKey) return;
    var v = t && t.closest ? t.closest('[data-value]') : null;
    if (v && (e.key === 'Enter' || e.key === ' ')) {
      var f = v.closest('.rep');
      if (f && opened === f.dataset.id) { e.preventDefault(); showSource(f.dataset.id, v); }
      return;
    }
    if (placing && e.key === 'Enter') {  // New box from the keyboard: at the centre of the view
      e.preventDefault();
      var o = origin(), d = dims();
      return startBox(o.x + d.W / 2, o.y + d.H / 2);
    }
    if (t && t.closest && t.closest('.notes')) return;  // the conversation keeps its keys
    var handle = mode === 'arrange' && t && t.closest && t.closest('.open') ? t.closest('.rep') : null;
    if (handle && keyArrange(e, handle)) return;
    var step = { ArrowLeft: [PAN, 0], ArrowRight: [-PAN, 0], ArrowUp: [0, PAN], ArrowDown: [0, -PAN] }[e.key];
    if (!step) return;
    e.preventDefault();
    view.tx += step[0]; view.ty += step[1]; whole = false;
    apply(false);
  });

  // Arrange from the keyboard: on a focused component, the arrows move it by 20 units (Shift: 100), Enter drops it
  // (one move), Esc puts it back.
  var keyMove = null;
  function putBack() {
    if (!keyMove) return;
    var c = comps[keyMove.id]; if (c && rep(c.id)) place(rep(c.id), c);
    keyMove = null;
  }
  function keyArrange(e, f) {
    var id = f.dataset.id, c = comps[id], n = e.shiftKey ? 100 : 20;
    var step = { ArrowLeft: [-n, 0], ArrowRight: [n, 0], ArrowUp: [0, -n], ArrowDown: [0, n] }[e.key];
    if (step) {
      e.preventDefault();
      if (keyMove && keyMove.id !== id) putBack();
      if (!keyMove) keyMove = { id: id, x: c.x, y: c.y };
      keyMove.x = keep(keyMove.x + step[0]); keyMove.y = keep(keyMove.y + step[1]);
      place(f, { x: keyMove.x, y: keyMove.y, w: c.w, h: c.h }); lift(f);
      return true;
    }
    if (e.key === 'Enter' && keyMove && keyMove.id === id) {
      e.preventDefault();
      var to = keyMove; keyMove = null;
      drop(id, to.x, to.y);
      return true;
    }
    return false;
  }

  // Arrange a box from the keyboard (D24): on a focused box, the arrows move it by 20 units, Shift and the arrows resize
  // it, Alt makes the step 100; Enter drops it (one box_change), Esc puts it back.
  var keyBox = null;
  function putBoxBack() {
    if (!keyBox) return;
    var held = boxes[keyBox.id]; if (held) place(held.node, held.box);
    keyBox = null;
  }
  function keyArrangeBox(e, id) {
    var b = boxes[id].box, n = e.altKey ? 100 : 20;
    var step = { ArrowLeft: [-n, 0], ArrowRight: [n, 0], ArrowUp: [0, -n], ArrowDown: [0, n] }[e.key];
    if (step) {
      e.preventDefault();
      if (keyBox && keyBox.id !== id) putBoxBack();
      if (!keyBox) keyBox = { id: id, x: b.x, y: b.y, w: b.w, h: b.h };
      if (e.shiftKey) { keyBox.w = Math.max(LEAST.w, keyBox.w + step[0]); keyBox.h = Math.max(LEAST.h, keyBox.h + step[1]); }
      else { keyBox.x = keep(keyBox.x + step[0]); keyBox.y = keep(keyBox.y + step[1]); }
      place(boxes[id].node, keyBox);
      return true;
    }
    if (e.key === 'Enter' && keyBox && keyBox.id === id) {
      e.preventDefault();
      var to = keyBox; keyBox = null;
      dropBox(id, { x: to.x, y: to.y, w: to.w, h: to.h });
      return true;
    }
    return false;
  }

  // ---------- The tool row ----------
  document.querySelectorAll('.tools [data-z]').forEach(function (b) {
    b.addEventListener('click', function () {
      var d = dims();
      if (b.dataset.z === 'in') zoomAt(STEP, d.W / 2, d.H / 2, true);
      else if (b.dataset.z === 'out') zoomAt(1 / STEP, d.W / 2, d.H / 2, true);
      else { var back = showWhole(true); if (back && rep(back)) rep(back).querySelector('.open').focus(); }
    });
  });

  // ---------- Arrange: New box and Delete box (served only) ----------
  newBox.addEventListener('click', function () {
    placing = !placing;
    newBox.setAttribute('aria-pressed', String(placing));
    cv.classList.toggle('placing', placing);
  });
  // A new box centred where the user clicked, or at the centre of the view (from the keyboard), at least the smallest
  // box every kind fits (D24).
  function startBox(clientX, clientY) {
    var p = toCanvas(clientX, clientY), o = origin(), e = { clientX: clientX, clientY: clientY };
    placing = false; newBox.setAttribute('aria-pressed', 'false'); cv.classList.remove('placing');
    if (draft) draft.node.remove();
    var least = (data && data.box_min) || {}, w = Math.max(BOX.w, least.w || 0), h = Math.max(BOX.h, least.h || 0);
    draft = { x: keep(Math.round(p.x - w / 2)), y: keep(Math.round(p.y - h / 2)), w: w, h: h, node: el('div', 'box draft') };
    place(draft.node, draft);
    world.append(draft.node);
    var d = dims();
    form.style.left = Math.max(0, Math.min(e.clientX - o.x, d.W - 320)) + 'px';
    form.style.top = Math.max(0, Math.min(e.clientY - o.y, d.H - 220)) + 'px';
    note.value = ''; noteErr.hidden = true; noteErr.textContent = '';
    form.hidden = false;
    note.focus();
  }
  function cancelBox() {
    if (draft) draft.node.remove();
    draft = null; form.hidden = true;
    newBox.focus();
  }
  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var text = note.value.trim();
    if (!draft) return;
    if (!text) { noteErr.textContent = 'Write what the box should show.'; noteErr.hidden = false; note.focus(); return; }
    var b = { id: 'b-' + Date.now().toString(36), x: draft.x, y: draft.y, w: draft.w, h: draft.h, note: text };
    send('box', b, 'Box', function () { kept[b.id] = b; if (draft) draft.node.remove(); draft = null; form.hidden = true; note.value = ''; });
  });
  form.querySelector('.cancel').addEventListener('click', cancelBox);
  // The boxes this page sent and the server saved, and those it deleted: a refused send redraws from them (reset).
  var kept = {}, gone = {}, changed = {};
  function deleteBox(id) {
    var b = boxes[id];
    if (b) send('delete', { to: id }, 'Deletion of box “' + short(b.box.note) + '”', function () { delete kept[id]; gone[id] = true; });
  }

  // ---------- Modes (served only): Read, Comment, Arrange ----------
  function setMode(m) {
    mode = m;
    document.querySelectorAll('button[data-mode]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.mode === m)); });
    document.body.classList.toggle('commenting', m === 'comment');
    document.body.classList.toggle('arranging', m === 'arrange');
    putBack(); putBoxBack();
    Object.keys(boxes).forEach(function (id) {
      if (m === 'arrange') boxes[id].node.setAttribute('tabindex', '0'); else boxes[id].node.removeAttribute('tabindex');
    });
    newBox.hidden = m !== 'arrange';
    if (m !== 'arrange') { placing = false; newBox.setAttribute('aria-pressed', 'false'); cv.classList.remove('placing'); if (!form.hidden) cancelBox(); }
    if (m !== 'comment' && popOpen()) comments.close();
  }
  var ICONS = {
    read: 'M5 3l14 8-6 2-3 6z', comment: 'M4 4h16v12H9l-5 4z',
    arrange: 'M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3', export: 'M12 4v11M7 10l5 5 5-5M5 20h14'
  };
  function icon(name) { return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + ICONS[name] + '"/></svg>'; }
  function header() {
    var status = document.getElementById('status');
    if (!status) return;
    status.className = 'controls';
    status.innerHTML = '<div class="seg" role="group" aria-label="Mode">' +
      ['read', 'comment', 'arrange'].map(function (m) {
        return '<button type="button" class="ico" data-mode="' + m + '" aria-pressed="' + (m === 'read') + '">' + icon(m) +
          '<span>' + m.charAt(0).toUpperCase() + m.slice(1) + '</span></button>';
      }).join('') + '</div>' +
      '<button type="button" class="tool export">' + icon('export') + '<span>Export</span></button>';
    status.querySelectorAll('button[data-mode]').forEach(function (b) { b.addEventListener('click', function () { setMode(b.dataset.mode); }); });
    status.querySelector('.export').addEventListener('click', exportFile);
  }

  // ---------- Export: the server's standalone file (served only) ----------
  function fileName(r) {
    var said = r && r.headers && r.headers.get && r.headers.get('Content-Disposition');
    var m = said && /filename="?([^";]+)"?/.exec(said);
    if (m) return m[1];
    var title = (data && data.title) || document.title || 'canvas';
    return (title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 60) || 'canvas') + '.html';
  }
  function exportFile() {
    pageFetch('/export').then(function (r) {
      if (!r.ok) throw new Error('export');
      return r.text().then(function (html) { return { html: html, name: fileName(r) }; });
    }).then(function (got) {
      var a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([got.html], { type: 'text/html' }));
      a.download = got.name;
      document.body.append(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
      if (conv) conv.flash('Canvas downloaded as ' + got.name, 'ok');
    }, function (e) { if (conv && !(e && e.stale)) conv.flash('The canvas could not be exported: the page is closed.', 'error'); });
  }

  // ---------- Comments and the conversation (served only): page.js ----------
  function partOf(t) {
    if (t.closest('.point')) return 'point';
    if (t.closest('.kind')) return 'kind';
    if (t.closest('.src')) return 'source';
    if (t.closest('.body')) return 'drawing';
    return 'frame';
  }
  function round3(v) { return Math.round(v * 1000) / 1000; }
  function describe(f, target, x, y) {
    var c = comps[f.dataset.id], p = toCanvas(x, y), v = target.closest('[data-value]');
    var description = pageElementDescription(target, f, target.textContent, 160);
    description.value = v ? v.getAttribute('data-value') : null;
    return { component: c.id, part: partOf(target), target: description,
      spot: { fx: round3(Math.max(0, Math.min(1, (p.x - c.x) / c.w))), fy: round3(Math.max(0, Math.min(1, (p.y - c.y) / c.h))) } };
  }
  // Two lines: the component's point, small and muted, then the value or text clicked.
  function crumb(event) {
    var on = event.on || event, t = on.target || {}, said = t.value || t.text || '', box = el('span', 'crumb');
    box.append(el('span', 'path', pointOf(on.component) || ''),
      el('span', 'el', said ? '“' + said.slice(0, 90) + (said.length > 90 ? '…' : '') + '”' : 'the component'));
    return box;
  }
  function openPop(f, target, x, y) {
    comments.open(describe(f, target, x, y), null, document.activeElement !== document.body ? document.activeElement : null,
      function () { return pageCommentPosition(x, y, pop); });
  }
  function openEdit(it, from) {
    var r = from.getBoundingClientRect();
    comments.open({ item: it, component: it.component, part: it.part, target: it.target, spot: it.spot }, it, from,
      function () { return pageCommentPosition(r.left || 0, r.bottom || 0, pop); });
  }
  function byId(id) { return items.filter(function (x) { return x.id === id; })[0]; }
  function placePin(it, fresh) {
    var f = rep(it.component); if (!f) return;
    var pin = comments.placePin(f, it);
    pin.style.left = (it.spot.fx * 100) + '%'; pin.style.top = (it.spot.fy * 100) + '%';
    pin.title = 'Comment ' + it.n + ': click to open it';
    if (fresh) comments.flashPin(pin, 'flash');
  }
  // What the log says, on the canvas: pins, and the boxes and moves sent from this page. Boxes and moves already in the
  // log when the page loaded are in the page data, placed by the server: replayed, they change nothing.
  function applyEvent(e, fresh) {
    if (e.type === 'comment') {
      var it = byId(e.id), on = e.on || {};
      if (!it) { it = { id: e.id, n: e.n || seq + 1 }; seq = Math.max(seq, it.n); items.push(it); }
      Object.assign(it, { component: on.component, part: on.part, target: on.target || {}, spot: on.spot || { fx: 0.5, fy: 0.5 }, text: e.text || '' });
      placePin(it, fresh);
    } else if (e.type === 'box' && fresh) {
      if (!boxes[e.id]) drawBox(e);
    } else if (e.type === 'delete') {
      if (boxes[e.to]) removeBox(e.to);
      items = items.filter(function (x) { return x.id !== e.to; });
      Object.keys(comps).forEach(function (id) { var f = rep(id); if (f) comments.removePin(f, e.to); });
    }
  }
  // The server refused an event: start again from the page data, and the conversation replays the log.
  function reset() {
    items = []; seq = 0;
    document.querySelectorAll('.pin').forEach(function (p) { p.remove(); });
    Object.keys(boxes).forEach(removeBox);
    ((data && data.boxes) || []).concat(Object.keys(kept).map(function (id) { return kept[id]; }))
      .forEach(function (b) { if (!gone[b.id] && !boxes[b.id]) drawBox(Object.assign({}, b, changed[b.id] || {})); });
  }
  function reveal(e) {
    var on = e.on || e;
    openComponent(on.component, true);
    var pin = comments.findPin(rep(on.component), e.id);
    if (pin) comments.flashPin(pin, 'flash');
  }
  function boxItem(c) {
    var item = el('div', 'boxitem');
    item.append(el('p', 'body', 'New box: “' + (c.e.note || '') + '”'));
    return item;
  }
  function send(method, params, what, done, fail) { if (conv) conv.send(method, params, what, done, fail); }
  var conversing = false;
  function converse() {
    if (conversing) return;
    conversing = true;
    comments = pageElementComments({
      pop: pop, pinClass: 'pin', byId: byId, send: send, crumb: crumb,
      commenting: function () { return mode === 'comment'; },
      reopen: function (id) { conv.reopen(id); },
      nextNumber: function () { return seq + 1; },
      params: function (d, text) { return { on: { component: d.component, part: d.part, target: d.target, spot: d.spot }, text: text }; }
    });
    document.addEventListener('mousedown', function (e) {
      if (popOpen() && !pop.contains(e.target) && !(e.target.closest && e.target.closest('.rep'))) comments.close();
    });
    conv = pageConversation({
      served: true, name: 'page', apply: applyEvent, reset: reset, byId: byId, reveal: reveal, edit: openEdit, remove: comments.remove,
      showLabel: function (n) { return 'Show comment ' + n + ' on its component'; },
      crumb: crumb, commentBody: function (e) { return el('p', 'body', e.text); },
      kinds: { box: boxItem }, itemKinds: ['comment', 'note', 'box'],
      noteParams: function () { return opened ? { on: { component: opened } } : {}; },
      busy: function () { return popOpen() || !!note.value.trim() || typing(shown(document.activeElement)); },
      beforeReload: function () {
        sessionStorage.setItem(KEY, JSON.stringify({ s: view.s, tx: view.tx, ty: view.ty, whole: whole, mode: mode, open: opened }));
      },
      rendered: function (state) { comments.state(state); items.forEach(function (it) { placePin(it, false); }); }
    });
    conv.start();
  }

  // ---------- Start ----------
  // A new version from the agent reloads the page (page.js, once the user is not typing): the view, the mode and the
  // open component come back from before the reload.
  function restore() {
    var kept = null;
    try { kept = JSON.parse(sessionStorage.getItem(KEY) || 'null'); sessionStorage.removeItem(KEY); } catch (e) { kept = null; }
    if (served && kept && kept.mode) setMode(kept.mode);
    if (!kept || kept.whole || !(kept.s > 0)) return showWhole(false);
    if (kept.open && comps[kept.open]) { openComponent(kept.open, false); }
    view = { s: kept.s, tx: kept.tx, ty: kept.ty }; whole = false;
    apply(false);
  }
  function showErrors(errors) {
    var box = el('div', 'bad');
    box.append(el('p', '', 'The spec has errors. The agent fixes them; this page then loads the canvas.'));
    var ul = el('ul'); errors.forEach(function (line) { ul.append(el('li', '', line)); }); box.append(ul);
    cv.append(box);
  }
  function offline(on) { var strip = document.querySelector('.offline'); if (strip) strip.hidden = !on; }
  function load() {
    pageFetch('/data').then(function (r) { return r.json(); }).then(function (d) {
      offline(false);
      if (d.errors) { showErrors(d.errors); return converse(); }
      fill(d); build(d); restore(); converse();
    }, function (e) {
      if (e && e.stale) return;
      offline(true);
      setTimeout(load, 2000);
    });
  }
  if (served) { header(); load(); return; }
  var carried = document.getElementById('show-data'), inline = null;
  try { inline = JSON.parse(carried ? carried.textContent : 'null'); } catch (e) { inline = null; }
  if (!inline) { stateLine.textContent = 'This file holds no canvas.'; stateLine.hidden = false; return; }
  fill(inline); build(inline); showWhole(false);
})();
