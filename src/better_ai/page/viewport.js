// The shared pan and zoom, for any page that shows a drawing larger than its room: show-better's canvas, the research
// board's map and the architecture page's figures. The wheel zooms about the pointer, a drag pans, two fingers pinch
// and the zoom buttons zoom about the centre, all within the page's limits. The page draws the view: the viewport only
// says where it is. A view {s, tx, ty} puts the content point (x, y) at (tx + x * s, ty + y * s) px from the top left
// corner of the element the viewport acts on.
//
// pageViewport(o), where o holds:
//   el            the element the wheel, the pointer and the buttons act on
//   draw(v, anim) draws the view v; anim is true for a button's zoom, which the page may animate
//   scales()      the least and the most scale, [least, most]
//   keep(v)       optional: the view moved back within the page's bounds
//   wheel, step   the zoom factor of one wheel step (1.1) and of one button press (1.25)
//   wheelKey      true: the wheel zooms only with Ctrl or Cmd, as a trackpad pinch sends it; else the page scrolls
//   buttons       the [data-z="in" | "out" | "fit"] buttons
//   fit()         what Fit does
//   skip(e)       true for a press or a wheel the viewport leaves to the page
//   grab(e)       a press the page drags itself: {move(dx, dy, e), end(e, dx, dy), back()}, or null to pan
//   moved()       called when the user moves the view
// It returns {view(), set(v, anim), zoomAt(f, x, y, anim), panBy(dx, dy), fitRect(x, y, w, h, rw, rh, anim), size()}.
// set and fitRect are the page's own moves; zoomAt and panBy are the user's, and call moved.
function pageViewport(o) {
  var DRAG = 4;  // screen px a press moves before it is a drag, so a click stays a click
  var el = o.el, view = { s: 1, tx: 0, ty: 0 };
  var wheel = o.wheel || 1.1, step = o.step || 1.25;
  var pts = {}, drag = null, pinch = null, released = null;

  // The element's size, unrounded, so the point under the pointer stays exactly under it.
  function size() { var r = el.getBoundingClientRect(); return { W: r.width || el.clientWidth || 1, H: r.height || el.clientHeight || 1 }; }
  function origin() { var r = el.getBoundingClientRect(); return { x: r.left || 0, y: r.top || 0 }; }
  function clamp(s) { var lim = o.scales(); return Math.max(lim[0], Math.min(lim[1], s)); }
  function set(v, anim) {
    view = o.keep ? o.keep({ s: v.s, tx: v.tx, ty: v.ty }) : { s: v.s, tx: v.tx, ty: v.ty };
    o.draw(view, !!anim);
  }
  function user() { if (o.moved) o.moved(); }
  // Zoom by F about the point (x, y), in px from the element's top left corner.
  function zoomAt(f, x, y, anim) {
    var s = clamp(view.s * f);
    f = s / view.s;
    set({ s: s, tx: x - (x - view.tx) * f, ty: y - (y - view.ty) * f }, anim);
    user();
  }
  function panBy(dx, dy) { set({ s: view.s, tx: view.tx + dx, ty: view.ty + dy }); user(); }
  // Fit the rectangle (x, y, w, h) into a room of rw x rh px, centred in the element.
  function fitRect(x, y, w, h, rw, rh, anim) {
    var d = size(), s = Math.min(rw / Math.max(1, w), rh / Math.max(1, h));
    set({ s: s, tx: (d.W - w * s) / 2 - x * s, ty: (d.H - h * s) / 2 - y * s }, anim);
  }

  // ---------- Pointer: one pointer pans, or drags what the page grabs; two pinch ----------
  // pointerup and pointercancel are caught on the window before anything else sees them, so a control that stops its
  // own pointerup cannot leave a drag running.
  function count() { return Object.keys(pts).length; }
  function mid() {
    var k = Object.keys(pts), a = pts[k[0]], b = pts[k[1]];
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) };
  }
  function startPan(x, y) { drag = { x: x, y: y, tx: view.tx, ty: view.ty, moved: false, grab: null }; }
  el.addEventListener('pointerdown', function (e) {
    if (e.pointerType === 'mouse' && e.button) return;
    if (o.skip && o.skip(e)) return;
    pts[e.pointerId] = { x: e.clientX, y: e.clientY };
    released = null;
    if (count() === 2) {
      if (drag && drag.grab) drag.grab.back();
      var m = mid(); pinch = { x: m.x, y: m.y, d: Math.max(1, m.d), s: view.s, tx: view.tx, ty: view.ty }; drag = null;
      return;
    }
    if (count() > 2) return;
    startPan(e.clientX, e.clientY);
    drag.grab = o.grab ? o.grab(e) : null;
  });
  window.addEventListener('pointermove', function (e) {
    if (pts[e.pointerId]) pts[e.pointerId] = { x: e.clientX, y: e.clientY };
    if (pinch && count() === 2) {
      var m = mid(), at = origin(), s = clamp(pinch.s * m.d / pinch.d), f = s / pinch.s;
      var px = pinch.x - at.x, py = pinch.y - at.y;
      set({ s: s, tx: (m.x - at.x) - (px - pinch.tx) * f, ty: (m.y - at.y) - (py - pinch.ty) * f });
      return user();
    }
    if (!drag || !pts[e.pointerId]) return;
    if (e.pointerType === 'mouse' && e.buttons === 0) return end(e);  // released outside the window
    var dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (Math.abs(dx) + Math.abs(dy) > DRAG) drag.moved = true;
    if (!drag.moved) return;
    if (drag.grab) return drag.grab.move(dx, dy, e);
    el.classList.add('drag');
    set({ s: view.s, tx: drag.tx + dx, ty: drag.ty + dy });
    user();
  });
  function end(e) {
    if (e && e.pointerId != null) delete pts[e.pointerId];
    if (pinch) {
      if (count() >= 2) return;
      pinch = null; drag = null;
      var k = Object.keys(pts);
      if (k.length === 1) startPan(pts[k[0]].x, pts[k[0]].y);  // the finger left on pans
      return;
    }
    var d = drag; drag = null;
    el.classList.remove('drag');
    if (!d || !d.moved) return;
    // The click a browser fires where a drag ends, on what it ends over, is no click: it is known by its place.
    released = { x: e.clientX, y: e.clientY };
    if (!d.grab) return;
    if (e.type === 'pointercancel') return d.grab.back();  // the browser took the pointer: no drop
    d.grab.end(e, e.clientX - d.x, e.clientY - d.y);
  }
  el.addEventListener('selectstart', function (e) { if (drag || pinch) e.preventDefault(); });  // a drag pans, it selects no text
  window.addEventListener('pointerup', end, true);
  window.addEventListener('pointercancel', end, true);
  window.addEventListener('click', function (e) {
    if (!released || !el.contains(e.target)) return;
    var r = released; released = null;
    if (Math.abs(e.clientX - r.x) < 1 && Math.abs(e.clientY - r.y) < 1) { e.preventDefault(); e.stopPropagation(); }
  }, true);

  // ---------- The wheel and the buttons ----------
  el.addEventListener('wheel', function (e) {
    if (o.skip && o.skip(e)) return;
    if (o.wheelKey && !e.ctrlKey && !e.metaKey) return;  // the page scrolls
    e.preventDefault();
    if (!e.deltaY) return;
    var at = origin();
    zoomAt(e.deltaY < 0 ? wheel : 1 / wheel, e.clientX - at.x, e.clientY - at.y, false);
  }, { passive: false });
  Array.prototype.forEach.call(o.buttons || [], function (b) {
    b.addEventListener('click', function () {
      var d = size();
      if (b.dataset.z === 'in') zoomAt(step, d.W / 2, d.H / 2, true);
      else if (b.dataset.z === 'out') zoomAt(1 / step, d.W / 2, d.H / 2, true);
      else if (o.fit) o.fit();
    });
  });

  return { view: function () { return { s: view.s, tx: view.tx, ty: view.ty }; }, set: set, zoomAt: zoomAt, panBy: panBy,
    fitRect: fitRect, size: size };
}
