/* QC dashboard core (shared by the CAB-aiSkills *-qc-evaluation skills): vanilla JS, no network, no libraries. Data in window.QCDATA. Domain modules register through QCX. */
var D = window.QCDATA, NS = 'http://www.w3.org/2000/svg';
var S = {}; D.samples.forEach(function (s) { S[s.id] = s; });
var VC = D.verdictColours, STC = D.statusColours;
var UI = D.ui || {}, CAT = UI.catKey || null;
/* QCX.indexing is true while the search index renders a page off-screen (detached, never shown): domain modules can skip side effects such as scrolling. */
var QCX = window.QCX = {pages: [], libraryTabs: [], sampleExtras: [], sampleBanners: [], indexing: false};
/* Search state (section "report-wide search" below). IDX.on: an off-screen index render is running (tables unpaged, all tabs drawn, no images). HL: terms highlighted on the shown page. */
var IDX = {state: 'none', on: false, entries: [], done: 0, total: 0, waiting: []};
var HL = {terms: null, re: null, pending: null, seq: 0};

/* ---------- helpers ---------- */
function $(sel, root) { return (root || document).querySelector(sel); }
function el(tag, attrs, kids) {
  var n = document.createElement(tag);
  if (attrs) for (var k in attrs) { if (k === 'class') n.className = attrs[k]; else if (k === 'html') n.innerHTML = attrs[k]; else if (k === 'text') n.textContent = attrs[k]; else if (k.indexOf('on') === 0) n.addEventListener(k.slice(2), attrs[k]); else if (IDX.on && k === 'src' && tag === 'img') continue; else if (attrs[k] !== null && attrs[k] !== undefined) n.setAttribute(k, attrs[k]); }
  (kids || []).forEach(function (c) { if (c !== null && c !== undefined) n.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
  return n;
}
function sv(tag, attrs, kids) {
  var n = document.createElementNS(NS, tag);
  if (attrs) for (var k in attrs) { if (k === 'text') n.textContent = attrs[k]; else n.setAttribute(k, attrs[k]); }
  (kids || []).forEach(function (c) { if (c) n.appendChild(c); });
  return n;
}
function esc(t) { return String(t === null || t === undefined ? '' : t).replace(/[&<>"]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; }); }
function dv(rule, v) { return isNum(v) && rule && rule.display ? v / rule.display.div : v; }
function dsfx(rule) { return rule && rule.display ? rule.display.suffix : ''; }
function isNum(v) { return typeof v === 'number' && isFinite(v); }
function fmt(v, d) { if (!isNum(v)) return '–'; var a = Math.abs(v); if (d === undefined) d = a >= 1000 ? 0 : a >= 100 ? 1 : a >= 10 ? 2 : 3; return v.toLocaleString(undefined, {minimumFractionDigits: 0, maximumFractionDigits: d}); }
function chip(label, colours) { var c = (colours || VC)[label] || '#8a94a3'; var dk = (c === '#56B4E9' || c === '#E69F00') ? ' dk' : ''; return '<span class="chip' + dk + '" style="background:' + c + '">' + esc(label) + '</span>'; }
function statusBadge(st) { return '<span class="status" style="background:' + (STC[st] || '#999') + '">' + st + '</span>'; }
function gradeBadge(g) { return '<span class="grade" title="' + esc(D.grades[g] || '') + '">' + g + '</span>'; }
function palette(n) { var base = ['#0072B2', '#E69F00', '#009E73', '#D55E00', '#CC79A7', '#56B4E9', '#8c6d00', '#444444']; var out = base.slice(0, Math.min(n, 8)); for (var i = 8; i < n; i++) out.push('hsl(' + ((i * 137.5) % 360).toFixed(0) + ',55%,45%)'); return out; }
function uniq(a) { var s = {}, o = []; a.forEach(function (x) { if (!s[x]) { s[x] = 1; o.push(x); } }); return o; }
function tip(html, ev) { var t = $('#tip'); if (html === null) { t.style.display = 'none'; return; } t.innerHTML = html; t.style.maxWidth = ''; t.style.display = 'block'; var need = 0; t.querySelectorAll('b').forEach(function (b) { need = Math.max(need, b.offsetWidth); }); if (need + 22 > 340) t.style.maxWidth = Math.min(need + 22, innerWidth - 24) + 'px'; var x = ev.clientX + 14, y = ev.clientY + 14; var w = t.offsetWidth, h = t.offsetHeight; if (x + w > innerWidth - 8) x = ev.clientX - w - 14; if (y + h > innerHeight - 8) y = ev.clientY - h - 14; t.style.left = x + 'px'; t.style.top = y + 'px'; }
function hover(node, htmlFn, onEnter, onLeave) {
  node.addEventListener('mousemove', function (ev) { tip(typeof htmlFn === 'function' ? htmlFn(ev) : htmlFn, ev); });
  node.addEventListener('mouseenter', function () { if (onEnter) onEnter(); });
  node.addEventListener('mouseleave', function () { tip(null); if (onLeave) onLeave(); });
}
function download(name, text, mime) { var a = el('a', {href: URL.createObjectURL(new Blob([text], {type: mime || 'text/plain'})), download: name}); document.body.appendChild(a); a.click(); setTimeout(function () { a.remove(); }, 100); }
function toCSV(rows) { return rows.map(function (r) { return r.map(function (c) { c = c === null || c === undefined ? '' : String(c); return /[",\n\t]/.test(c) ? '"' + c.replace(/"/g, '""') + '"' : c; }).join(','); }).join('\n'); }
function exportSVG(svg, name, png) {
  var clone = svg.cloneNode(true); clone.setAttribute('xmlns', NS);
  var txt = new XMLSerializer().serializeToString(clone);
  if (!png) { download(name + '.svg', txt, 'image/svg+xml'); return; }
  var w = +svg.getAttribute('width'), h = +svg.getAttribute('height'), img = new Image();
  img.onload = function () { var c = document.createElement('canvas'); c.width = w * 2; c.height = h * 2; var g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.scale(2, 2); g.drawImage(img, 0, 0); c.toBlob(function (b) { var a = el('a', {href: URL.createObjectURL(b), download: name + '.png'}); document.body.appendChild(a); a.click(); a.remove(); }); };
  img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(txt);
}
function figTools(getSvg, name) { return el('div', {class: 'figtools'}, [el('button', {class: 'btn sm', text: 'SVG', onclick: function () { exportSVG(getSvg(), name, false); }}), el('button', {class: 'btn sm', text: 'PNG', onclick: function () { exportSVG(getSvg(), name, true); }})]); }
function niceTicks(lo, hi, n) { if (lo === hi) { hi = lo + 1; } var span = hi - lo, step = Math.pow(10, Math.floor(Math.log10(span / n))), err = span / n / step; if (err >= 7.5) step *= 10; else if (err >= 3.5) step *= 5; else if (err >= 1.5) step *= 2; var t = [], v = Math.ceil(lo / step) * step; for (; v <= hi + step * 1e-6; v += step) t.push(+v.toFixed(10)); return t; }
function scaleLin(d0, d1, r0, r1) { return function (v) { return r0 + (v - d0) / (d1 - d0 || 1) * (r1 - r0); }; }

/* ---------- colour-by ---------- */
var COLORBY = {mode: 'verdict'};
function colorKey(s) { return COLORBY.mode === 'verdict' ? s.verdict : COLORBY.mode === 'group' ? s.group : (CAT ? s[CAT] : ''); }
var GROUPPAL = {}; palette(uniq(D.samples.map(function (s) { return s.group; })).length).forEach(function (c, i) { GROUPPAL[uniq(D.samples.map(function (s) { return s.group; }))[i]] = c; });
var PROTPAL = {}; if (CAT) uniq(D.samples.map(function (s) { return s[CAT]; })).forEach(function (p, i) { PROTPAL[p] = palette(8)[i]; });
function colorOf(s, mode) { mode = mode || COLORBY.mode; return mode === 'verdict' ? VC[s.verdict] : mode === 'group' ? GROUPPAL[s.group] : PROTPAL[s[CAT]]; }
function colorMap(mode) { return mode === 'verdict' ? VC : mode === 'group' ? GROUPPAL : PROTPAL; }
function colorKeys(mode) { return mode === 'verdict' ? D.verdictOrder.filter(function (v) { return D.samples.some(function (s) { return s.verdict === v; }); }) : Object.keys(colorMap(mode)); }
function colorSelect(onchange) {
  var sel = el('select', {onchange: function () { COLORBY.mode = sel.value; onchange(); }}, [el('option', {value: 'verdict', text: 'verdict'}), el('option', {value: 'group', text: 'replicate group'})].concat(CAT ? [el('option', {value: 'protocol', text: UI.catLabel || CAT})] : []));
  sel.value = COLORBY.mode; return el('label', {}, ['Colour by ', sel]);
}
function legend(mode, off, onchange) {
  var box = el('div', {class: 'legend'});
  colorKeys(mode).forEach(function (k) {
    var n = el('span', {class: 'k' + (off[k] ? ' off' : ''), onclick: function () { off[k] = !off[k]; onchange(); }}, [el('i', {style: 'background:' + colorMap(mode)[k]}), k]);
    box.appendChild(n);
  });
  return box;
}

/* ---------- tabs ---------- */
/* Panes render on first view. For the search index (IDX.on) every pane renders at once, synchronously. root.tabDefs / root.panes let the search open the tab that holds a match. */
function tabs(defs, initial) {
  var bar = el('div', {class: 'tabs'}), panes = el('div'), btns = {}, pn = {}, done = {};
  function show(id) { defs.forEach(function (d) { btns[d.id].classList.toggle('active', d.id === id); pn[d.id].classList.toggle('active', d.id === id); }); if (!done[id]) { done[id] = 1; var d0 = defs.filter(function (d) { return d.id === id; })[0]; d0.render(pn[id]); if (HL.re && !IDX.on) markText(pn[id], HL.re); } }
  defs.forEach(function (d) { btns[d.id] = el('button', {class: 'tab', text: d.label, onclick: function () { show(d.id); }}); pn[d.id] = el('div', {class: 'tabpane', 'data-tab': d.id}); bar.appendChild(btns[d.id]); panes.appendChild(pn[d.id]); });
  var root = el('div', {class: 'tabset'}, [bar, panes]); root.show = show; root.tabDefs = defs; root.panes = pn;
  if (IDX.on) defs.forEach(function (d) { done[d.id] = 1; d.render(pn[d.id]); }); else setTimeout(function () { show(initial || defs[0].id); }, 0);
  return root;
}

/* ---------- wide table with top scrollbar, sticky columns, sorting, filtering, paging ---------- */
function dataTable(cfg) {
  /* cfg: columns [{key,label,group,num,wrap,sticky,html:function(row)->string,sort:function(row)->value,cls:function(row)->string}], rows, pageSize, csvName, searchKeys */
  /* For the search index (IDX.on) a table shows all rows, so every row is searchable; root.revealRow turns a paged table to the first row with a search match. */
  var state = {sort: null, desc: false, page: 0, ps: IDX.on ? 0 : (cfg.pageSize || 25), q: '', hidden: {}};
  var root = el('div', {class: 'dtable'}), tool = el('div', {class: 'toolbar'}), topbar = el('div', {class: 'tscroll-top'}, [el('div')]), wrap = el('div', {class: 'tscroll'}), pager = el('div', {class: 'pager'});
  var search = el('input', {type: 'search', placeholder: 'Filter rows...', oninput: function () { state.q = search.value.toLowerCase(); state.page = 0; draw(); }});
  tool.appendChild(search);
  (cfg.toolbar || []).forEach(function (t) { tool.appendChild(t); });
  var groups = uniq(cfg.columns.map(function (c) { return c.group; }).filter(Boolean));
  if (groups.length > 1) {
    var seg = el('div', {class: 'seg', title: 'Show or hide column groups'});
    groups.forEach(function (g) { var b = el('button', {class: 'on', text: g, onclick: function () { state.hidden[g] = !state.hidden[g]; b.classList.toggle('on', !state.hidden[g]); draw(); }}); seg.appendChild(b); });
    tool.appendChild(el('label', {}, ['Columns ', seg]));
  }
  tool.appendChild(el('button', {class: 'btn sm', text: '◀', title: 'scroll left', onclick: function () { wrap.scrollLeft -= 360; }}));
  tool.appendChild(el('button', {class: 'btn sm', text: '▶', title: 'scroll right', onclick: function () { wrap.scrollLeft += 360; }}));
  if (cfg.csvName) tool.appendChild(el('button', {class: 'btn sm', text: 'CSV', onclick: function () { download(cfg.csvName + '.csv', toCSV([cfg.columns.map(function (c) { return c.label; })].concat(filtered().map(function (r) { return cfg.columns.map(function (c) { return c.csv ? c.csv(r) : (c.sort ? c.sort(r) : r[c.key]); }); }))), 'text/csv'); }}));
  var countEl = el('span', {class: 'muted'}); tool.appendChild(countEl);
  var syncing = false;
  topbar.addEventListener('scroll', function () { if (!syncing) { syncing = true; wrap.scrollLeft = topbar.scrollLeft; syncing = false; } });
  wrap.addEventListener('scroll', function () { if (!syncing) { syncing = true; topbar.scrollLeft = wrap.scrollLeft; syncing = false; } });
  function filtered() {
    var rows = cfg.rows.filter(function (r) { return (!cfg.filter || cfg.filter(r)) && (!state.q || (cfg.searchText ? cfg.searchText(r) : JSON.stringify(r)).toLowerCase().indexOf(state.q) >= 0); });
    if (state.sort) { var c = state.sort, f = c.sort || function (r) { return r[c.key]; }; rows = rows.slice().sort(function (a, b) { var x = f(a), y = f(b); var nx = isNum(x), ny = isNum(y); var r = (nx && ny) ? x - y : (nx ? -1 : ny ? 1 : String(x).localeCompare(String(y))); return state.desc ? -r : r; }); }
    return rows;
  }
  function shownCols() { return cfg.columns.filter(function (c) { return !c.group || !state.hidden[c.group]; }); }
  function cellHtml(c, r) { return c.html ? c.html(r) : esc(r[c.key] === undefined ? '' : r[c.key]); }
  function draw() {
    var cols = shownCols();
    var rows = filtered(), ps = state.ps === 0 ? rows.length || 1 : state.ps, pages = Math.max(1, Math.ceil(rows.length / ps)); if (state.page >= pages) state.page = pages - 1;
    var slice = rows.slice(state.page * ps, state.page * ps + ps);
    var t = el('table', {class: 'dt'}), thead = el('thead'), body = el('tbody');
    if (groups.length > 1) { var gr = el('tr'), i = 0; while (i < cols.length) { var g = cols[i].group || '', j = i; while (j < cols.length && (cols[j].group || '') === g) j++; var th = el('th', {class: 'grp' + (cols[i].sticky ? ' sticky' : ''), colspan: j - i, text: g}); gr.appendChild(th); i = j; } thead.appendChild(gr); }
    var hr = el('tr'), left = 0;
    cols.forEach(function (c, idx) {
      var cls = (c.sticky ? (idx === 0 ? ' sticky' : ' sticky2') : '') + (c.wrap ? ' wrap' : '') + (state.sort === c ? ' sorted' + (state.desc ? ' desc' : '') : '');
      var th = el('th', {class: cls.trim(), text: c.label, title: c.tip || 'Click to sort', onclick: function () { if (state.sort === c) state.desc = !state.desc; else { state.sort = c; state.desc = false; } draw(); }});
      if (c.sticky && idx > 0) th.style.left = left + 'px';
      c._idx = idx; hr.appendChild(th);
    });
    thead.appendChild(hr);
    slice.forEach(function (r) {
      var tr = el('tr', cfg.onRow ? {onclick: function () { cfg.onRow(r); }, style: 'cursor:pointer'} : {});
      cols.forEach(function (c, idx) {
        var cls = (c.num ? 'num ' : '') + (c.sticky ? (idx === 0 ? 'sticky ' : 'sticky2 ') : '') + (c.wrap ? 'wrap ' : '') + (c.cls ? c.cls(r) : '');
        var td = el('td', {class: cls.trim(), html: cellHtml(c, r)});
        tr.appendChild(td);
      });
      body.appendChild(tr);
    });
    t.appendChild(thead); t.appendChild(body); if (HL.re && !IDX.on) markText(t, HL.re); wrap.innerHTML = ''; wrap.appendChild(t);
    /* sticky offsets for second sticky column */
    var firstW = 0; var ths = t.querySelectorAll('thead tr:last-child th'); if (ths.length) { var acc = 0; for (var q = 0; q < ths.length; q++) { if (ths[q].classList.contains('sticky') || ths[q].classList.contains('sticky2')) { ths[q].style.left = acc + 'px'; t.querySelectorAll('tbody tr').forEach(function (tr0, ri) { if (tr0.children[q]) tr0.children[q].style.left = acc + 'px'; }); acc += ths[q].offsetWidth; } } }
    topbar.firstChild.style.width = t.scrollWidth + 'px'; topbar.style.display = t.scrollWidth > wrap.clientWidth + 2 ? 'block' : 'none';
    countEl.textContent = rows.length + ' of ' + cfg.rows.length + ' rows';
    pager.innerHTML = '';
    if (cfg.rows.length > 10) {
      var psSel = el('select', {onchange: function () { state.ps = +psSel.value; state.page = 0; draw(); }}, [10, 25, 50, 100, 0].map(function (n) { return el('option', {value: n, text: n === 0 ? 'all' : n}); })); psSel.value = state.ps;
      pager.appendChild(el('span', {text: 'Rows per page '})); pager.appendChild(psSel);
      pager.appendChild(el('button', {class: 'btn sm', text: '‹ prev', onclick: function () { if (state.page > 0) { state.page--; draw(); } }}));
      pager.appendChild(el('span', {text: 'page ' + (state.page + 1) + ' / ' + pages}));
      pager.appendChild(el('button', {class: 'btn sm', text: 'next ›', onclick: function () { if (state.page < pages - 1) { state.page++; draw(); } }}));
    }
  }
  /* terms: lower-case search terms. Turns to the page of the first (filtered, sorted) row whose shown text contains one of them; returns whether a row matched. */
  function revealRow(terms) {
    var rows = filtered(), cols = shownCols(), ps = state.ps === 0 ? rows.length || 1 : state.ps, scratch = document.createElement('div');
    for (var i = 0; i < rows.length; i++) {
      var txt = cols.map(function (c) { scratch.innerHTML = cellHtml(c, rows[i]); return textOf(scratch); }).join(' ').toLowerCase();
      if (terms.some(function (q) { return txt.indexOf(q) >= 0; })) { if (Math.floor(i / ps) !== state.page) { state.page = Math.floor(i / ps); draw(); } return true; }
    }
    return false;
  }
  root.appendChild(tool); root.appendChild(topbar); root.appendChild(wrap); root.appendChild(pager);
  root.redraw = draw; root.state = state; root.revealRow = revealRow; if (!IDX.on) setTimeout(draw, 0); draw();
  return root;
}

/* ---------- charts (SVG) ---------- */
var AX = '#5d6b7e', GR = '#e6eaf1';
function axes(svg, W, H, m, xs, ys, xt, yt, xlabel, ylabel) {
  xt.forEach(function (v) { var x = xs(v); svg.appendChild(sv('line', {x1: x, x2: x, y1: m.t, y2: H - m.b, stroke: GR})); svg.appendChild(sv('text', {x: x, y: H - m.b + 15, 'text-anchor': 'middle', 'font-size': 11, fill: AX, text: fmt(v)})); });
  yt.forEach(function (v) { var y = ys(v); svg.appendChild(sv('line', {x1: m.l, x2: W - m.r, y1: y, y2: y, stroke: GR})); svg.appendChild(sv('text', {x: m.l - 6, y: y + 4, 'text-anchor': 'end', 'font-size': 11, fill: AX, text: fmt(v)})); });
  svg.appendChild(sv('line', {x1: m.l, x2: W - m.r, y1: H - m.b, y2: H - m.b, stroke: AX})); svg.appendChild(sv('line', {x1: m.l, x2: m.l, y1: m.t, y2: H - m.b, stroke: AX}));
  if (xlabel) svg.appendChild(sv('text', {x: (m.l + W - m.r) / 2, y: H - 8, 'text-anchor': 'middle', 'font-size': 12, fill: '#33415a', text: xlabel}));
  if (ylabel) svg.appendChild(sv('text', {transform: 'rotate(-90)', x: -(m.t + H - m.b) / 2, y: 15, 'text-anchor': 'middle', 'font-size': 12, fill: '#33415a', text: ylabel}));
}
function newSvg(W, H) { var s = sv('svg', {viewBox: '0 0 ' + W + ' ' + H, width: W, height: H, 'font-family': 'Inter,Segoe UI,Helvetica,Arial,sans-serif'}); s.style.maxWidth = '100%'; s.style.height = 'auto'; s.appendChild(sv('rect', {x: 0, y: 0, width: W, height: H, fill: '#fff'})); return s; }
function sampleTip(s, extra) { return '<b>' + esc(s.name) + '</b> ' + chip(s.verdict) + '<br>' + esc(s.group) + (CAT && s[CAT] ? ' &middot; ' + esc(s[CAT]) : '') + (extra ? '<br>' + extra : ''); }

function lineChart(o) {
  var W = o.w || 860, H = o.h || 380, m = {l: 62, r: 18, t: 16, b: 46}, svg = newSvg(W, H);
  var xs0 = Infinity, xs1 = -Infinity, ys0 = Infinity, ys1 = -Infinity;
  o.series.forEach(function (s) { s.x.forEach(function (v, i) { if (isNum(v) && isNum(s.y[i])) { xs0 = Math.min(xs0, v); xs1 = Math.max(xs1, v); ys0 = Math.min(ys0, s.y[i]); ys1 = Math.max(ys1, s.y[i]); } }); });
  if (o.xdom) { xs0 = o.xdom[0]; xs1 = o.xdom[1]; } if (o.ydom) { ys0 = o.ydom[0]; ys1 = o.ydom[1]; } else { var pad = (ys1 - ys0) * 0.05 || 1; ys0 -= pad; ys1 += pad; }
  var xs = scaleLin(xs0, xs1, m.l, W - m.r), ys = scaleLin(ys0, ys1, H - m.b, m.t);
  axes(svg, W, H, m, xs, ys, niceTicks(xs0, xs1, 8), niceTicks(ys0, ys1, 6), o.xlabel, o.ylabel);
  (o.vlines || []).forEach(function (l) { svg.appendChild(sv('line', {x1: xs(l.x), x2: xs(l.x), y1: m.t, y2: H - m.b, stroke: l.color || '#aab4c4', 'stroke-dasharray': '4 3'})); if (l.label) svg.appendChild(sv('text', {x: xs(l.x) + 3, y: m.t + 10, 'font-size': 10, fill: AX, text: l.label})); });
  (o.hlines || []).forEach(function (l) { if (l.y < ys0 || l.y > ys1) return; svg.appendChild(sv('line', {x1: m.l, x2: W - m.r, y1: ys(l.y), y2: ys(l.y), stroke: l.color || '#aab4c4', 'stroke-dasharray': '4 3'})); if (l.label) svg.appendChild(sv('text', {x: W - m.r - 3, y: ys(l.y) - 3, 'text-anchor': 'end', 'font-size': 10, fill: AX, text: l.label})); });
  var paths = [];
  o.series.forEach(function (s) {
    var d = '', pen = false; s.x.forEach(function (v, i) { if (isNum(v) && isNum(s.y[i])) { d += (pen ? 'L' : 'M') + xs(v).toFixed(1) + ',' + ys(s.y[i]).toFixed(1); pen = true; } else pen = false; });
    var p = sv('path', {d: d, fill: 'none', stroke: s.color, 'stroke-width': s.width || 1.6, 'stroke-linejoin': 'round', opacity: s.hidden ? 0 : 0.95}); svg.appendChild(p); paths.push(p);
  });
  function dim(idx) { paths.forEach(function (p, i) { var s = o.series[i]; if (s.hidden) { p.setAttribute('opacity', 0); return; } p.setAttribute('opacity', idx === null ? 0.95 : (i === idx ? 1 : 0.12)); p.setAttribute('stroke-width', i === idx ? 3.2 : (s.width || 1.6)); }); }
  if (o.highlight) o.series.forEach(function (s, i) { if (s.id === o.highlight) { paths[i].setAttribute('stroke-width', 3.2); paths[i].parentNode.appendChild(paths[i]); } });
  var ov = sv('rect', {x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: 'transparent'}); svg.appendChild(ov);
  var cross = sv('line', {y1: m.t, y2: H - m.b, stroke: '#7a8aa3', opacity: 0}); svg.appendChild(cross);
  ov.addEventListener('mousemove', function (ev) {
    var r = svg.getBoundingClientRect(), k = W / r.width, px = (ev.clientX - r.left) * k, py = (ev.clientY - r.top) * k, xv = xs0 + (px - m.l) / (W - m.l - m.r) * (xs1 - xs0);
    var best = -1, bd = 1e9, bi = 0;
    o.series.forEach(function (s, i) { if (s.hidden) return; var j = 0, dx = 1e9; s.x.forEach(function (v, q) { var d0 = Math.abs(v - xv); if (isNum(s.y[q]) && d0 < dx) { dx = d0; j = q; } }); var d = Math.abs(ys(s.y[j]) - py); if (d < bd) { bd = d; best = i; bi = j; } });
    if (best >= 0 && bd < 40) { dim(best); var s = o.series[best]; cross.setAttribute('x1', xs(s.x[bi])); cross.setAttribute('x2', xs(s.x[bi])); cross.setAttribute('opacity', 0.7); tip((s.tip ? s.tip(bi) : '<b>' + esc(s.label) + '</b>') + '<br>' + esc(o.xlabel || 'x') + ' ' + fmt(s.x[bi]) + ' &middot; ' + esc(o.ylabel || 'y') + ' ' + fmt(s.y[bi]), ev); if (o.onSeries) o.onSeries(s); } else { dim(null); cross.setAttribute('opacity', 0); tip(null); }
  });
  ov.addEventListener('mouseleave', function () { dim(null); cross.setAttribute('opacity', 0); tip(null); });
  if (o.onClick) ov.addEventListener('click', function (ev) { var best = null, bd = 1e9; var r = svg.getBoundingClientRect(), k = W / r.width, px = (ev.clientX - r.left) * k, py = (ev.clientY - r.top) * k, xv = xs0 + (px - m.l) / (W - m.l - m.r) * (xs1 - xs0); o.series.forEach(function (s) { if (s.hidden) return; var j = 0, dx = 1e9; s.x.forEach(function (v, q) { var d0 = Math.abs(v - xv); if (d0 < dx) { dx = d0; j = q; } }); var d = Math.abs(ys(s.y[j]) - py); if (d < bd) { bd = d; best = s; } }); if (best && bd < 40) o.onClick(best); });
  return svg;
}

/* horizontal dot/bar explorer: one row per sample, reference lines for rule limits */
function barExplorer(metric, order, off, onClickSample) {
  var rows = D.samples.filter(function (s) { return !off[colorKey(s)]; }).map(function (s) { return {s: s, v: s.metrics[metric.key]}; });
  rows.sort(function (a, b) { if (order === 'name') return a.s.name.localeCompare(b.s.name); if (order === 'group') return a.s.group.localeCompare(b.s.group) || a.s.name.localeCompare(b.s.name); if (order === 'verdict') return D.verdictOrder.indexOf(a.s.verdict) - D.verdictOrder.indexOf(b.s.verdict); var x = isNum(a.v) ? a.v : -Infinity, y = isNum(b.v) ? b.v : -Infinity; return order === 'asc' ? x - y : y - x; });
  var rh = 20, LW = labW(rows.map(function (r) { return r.s.name; }), 11.5, 190), W = 690 + LW, m = {l: LW, r: 40, t: 24 + (limitLines(metric.key).length > 3 ? 11 * Math.min(limitLines(metric.key).length, 6) : 0), b: 38}, H = m.t + m.b + rh * rows.length, svg = newSvg(W, Math.max(H, 120));
  var vals = rows.map(function (r) { return r.v; }).filter(isNum), lines = limitLines(metric.key);
  var lo = Math.min.apply(null, vals.concat(lines.map(function (l) { return l.v; })).concat([0])), hi = Math.max.apply(null, vals.concat(lines.map(function (l) { return l.v; })));
  if (!isFinite(lo)) { lo = 0; hi = 1; } hi += (hi - lo) * 0.05 || 1; var xs = scaleLin(lo, hi, m.l, W - m.r);
  niceTicks(lo, hi, 7).forEach(function (v) { svg.appendChild(sv('line', {x1: xs(v), x2: xs(v), y1: m.t, y2: H - m.b, stroke: GR})); svg.appendChild(sv('text', {x: xs(v), y: H - m.b + 15, 'text-anchor': 'middle', 'font-size': 11, fill: AX, text: fmt(v)})); });
  svg.appendChild(sv('text', {x: (m.l + W - m.r) / 2, y: H - 6, 'text-anchor': 'middle', 'font-size': 12, fill: '#33415a', text: metric.label + (metric.unit ? ' (' + metric.unit + ')' : '')}));
  rows.forEach(function (r, i) {
    var y = m.t + i * rh + rh / 2, c = colorOf(r.s);
    if (i % 2 === 0) svg.appendChild(sv('rect', {x: 0, y: y - rh / 2, width: W, height: rh, fill: '#f8fafc'}));
    var lab = sv('text', {x: m.l - 8, y: y + 4, 'text-anchor': 'end', 'font-size': 11.5, fill: '#17202e', text: r.s.name}); lab.style.cursor = 'pointer'; lab.addEventListener('click', function () { onClickSample(r.s.id); }); svg.appendChild(lab);
    if (isNum(r.v)) { var g = sv('g'); g.appendChild(sv('rect', {x: xs(Math.min(0, lo)), y: y - 5, width: Math.max(1, xs(r.v) - xs(Math.min(0, lo))), height: 10, fill: c, opacity: 0.8, rx: 2})); g.appendChild(sv('circle', {cx: xs(r.v), cy: y, r: 5, fill: c, stroke: '#fff'})); hover(g, function () { return sampleTip(r.s, esc(metric.label) + ': <b>' + fmt(r.v) + '</b>'); }); g.style.cursor = 'pointer'; g.addEventListener('click', function () { onClickSample(r.s.id); }); svg.appendChild(g); }
    else svg.appendChild(sv('text', {x: m.l + 4, y: y + 4, 'font-size': 11, fill: '#a4adbb', text: 'n/a'}));
  });
  var lanesX = laneAssign(lines.map(function (l) { return {x: xs(l.v), w: (l.kind.length + fmt(l.v).length + (l.protocols ? l.protocols.length + 1 : 0) + 1) * 5.6}; }));
  lines.forEach(function (l) { svg.appendChild(sv('line', {x1: xs(l.v), x2: xs(l.v), y1: m.t - 6, y2: H - m.b, stroke: l.kind === 'fail' ? '#D55E00' : '#E69F00', 'stroke-width': 1.6, 'stroke-dasharray': '5 3'})); lineLabel(svg, xs(l.v), m.t - 9 - 11 * lanesX[lines.indexOf(l)], l.kind.toUpperCase() + ' ' + fmt(l.v) + (l.protocols ? ' ' + l.protocols : ''), l.kind); });
  return svg;
}
function limitLines(metricKey) {
  var out = [], seen = {};
  D.rules.forEach(function (r) { if (r.metric !== metricKey) return; Object.keys(r.lines).forEach(function (p) { ['warn', 'fail'].forEach(function (k) { var v = dv(r, r.lines[p][k]); if (isNum(v)) { var key = k + ':' + v; if (!seen[key]) { seen[key] = {v: v, kind: k, protocols: []}; out.push(seen[key]); } seen[key].protocols.push(p); } }); }); });
  out.forEach(function (l) { l.protocols = (D.lineKeys || []).length <= 1 || l.protocols.length >= D.lineKeys.length ? '' : '(' + l.protocols.join(',') + ')'; }); return out;
}

function scatterChart(xm, ym, off, onClickSample) {
  var W = 860, H = 460, m = {l: 66, r: 24, t: 16, b: 50}, svg = newSvg(W, H);
  var pts = D.samples.filter(function (s) { return !off[colorKey(s)] && isNum(s.metrics[xm.key]) && isNum(s.metrics[ym.key]); });
  var xv = pts.map(function (s) { return s.metrics[xm.key]; }), yv = pts.map(function (s) { return s.metrics[ym.key]; });
  var xl = limitLines(xm.key), yl = limitLines(ym.key);
  var x0 = Math.min.apply(null, xv.concat(xl.map(function (l) { return l.v; }))), x1 = Math.max.apply(null, xv.concat(xl.map(function (l) { return l.v; })));
  var y0 = Math.min.apply(null, yv.concat(yl.map(function (l) { return l.v; }))), y1 = Math.max.apply(null, yv.concat(yl.map(function (l) { return l.v; })));
  if (!pts.length) { svg.appendChild(sv('text', {x: W / 2, y: H / 2, 'text-anchor': 'middle', fill: '#a4adbb', text: 'No samples have both metrics.'})); return svg; }
  var px = (x1 - x0) * 0.06 || 1, py = (y1 - y0) * 0.06 || 1; x0 -= px; x1 += px; y0 -= py; y1 += py;
  var xs = scaleLin(x0, x1, m.l, W - m.r), ys = scaleLin(y0, y1, H - m.b, m.t);
  axes(svg, W, H, m, xs, ys, niceTicks(x0, x1, 8), niceTicks(y0, y1, 7), xm.label + (xm.unit ? ' (' + xm.unit + ')' : ''), ym.label + (ym.unit ? ' (' + ym.unit + ')' : ''));
  var lanesS = laneAssign(xl.map(function (l) { return {x: xs(l.v), w: (l.kind.length + fmt(l.v).length + (l.protocols ? l.protocols.length + 1 : 0) + 1) * 5.6}; }));
  xl.forEach(function (l, i) { svg.appendChild(sv('line', {x1: xs(l.v), x2: xs(l.v), y1: m.t, y2: H - m.b, stroke: l.kind === 'fail' ? '#D55E00' : '#E69F00', 'stroke-dasharray': '5 3'})); lineLabel(svg, xs(l.v), m.t + 10 + 11 * lanesS[i], fmt(l.v) + ' ' + l.kind.toUpperCase() + (l.protocols ? ' ' + l.protocols : ''), l.kind); });
  yl.forEach(function (l, i) { svg.appendChild(sv('line', {x1: m.l, x2: W - m.r, y1: ys(l.v), y2: ys(l.v), stroke: l.kind === 'fail' ? '#D55E00' : '#E69F00', 'stroke-dasharray': '5 3'})); lineLabel(svg, W - m.r - 4, ys(l.v) - 3 - 11 * (i % 2), fmt(l.v) + ' ' + l.kind.toUpperCase() + (l.protocols ? ' ' + l.protocols : ''), l.kind, 'end'); });
  var shapes = UI.cats || [];
  pts.forEach(function (s) {
    var x = xs(s.metrics[xm.key]), y = ys(s.metrics[ym.key]), c = colorOf(s), k = Math.max(0, shapes.indexOf(s[CAT])), n;
    if (k % 3 === 0) n = sv('circle', {cx: x, cy: y, r: 6.5}); else if (k % 3 === 1) n = sv('rect', {x: x - 6, y: y - 6, width: 12, height: 12}); else n = sv('polygon', {points: [x, y - 8, x + 7, y + 6, x - 7, y + 6].join(',')});
    n.setAttribute('fill', c); n.setAttribute('stroke', '#fff'); n.setAttribute('stroke-width', 1.5); n.style.cursor = 'pointer'; n.setAttribute('opacity', 0.9);
    hover(n, function () { return sampleTip(s, esc(xm.label) + ': <b>' + fmt(s.metrics[xm.key]) + '</b><br>' + esc(ym.label) + ': <b>' + fmt(s.metrics[ym.key]) + '</b>'); }); n.addEventListener('click', function () { onClickSample(s.id); }); svg.appendChild(n);
  });
  if (pts.length <= 60) repelLabels(svg, pts.map(function (s) { return {px: xs(s.metrics[xm.key]), py: ys(s.metrics[ym.key]), text: s.name}; }), {x0: m.l, x1: W - m.r, y0: m.t, y1: H - m.b});
  return svg;
}

function heatmap(o) {
  /* o: labels[], matrix[][], order[], vmin, vmax, strip[] colours, tip(i,j), onClickLabel, title */
  var n = o.order.length, cell = Math.max(11, Math.min(64, Math.floor(760 / n))), fsz = Math.min(11.5, cell - 1), Lmax = Math.max.apply(null, o.labels.map(function (l) { return l.length; })), ml = Math.ceil(14 + 0.6 * fsz * Lmax), mt = Math.ceil(20 + 0.53 * fsz * Lmax);
  var sw = 8, W = ml + sw + 6 + n * cell + 90, H = mt + sw + 6 + n * cell + 20, svg = newSvg(W, H);
  var vmin = o.vmin, vmax = o.vmax;
  function colour(v) { if (!isNum(v)) return '#eef1f6'; var t = Math.max(0, Math.min(1, (v - vmin) / (vmax - vmin || 1))); var st = [[68, 1, 84], [59, 82, 139], [33, 145, 140], [94, 201, 98], [253, 231, 37]], p = t * 4, i = Math.min(3, Math.floor(p)), f = p - i; return 'rgb(' + [0, 1, 2].map(function (k) { return Math.round(st[i][k] + (st[i + 1][k] - st[i][k]) * f); }).join(',') + ')'; }
  var ox = ml + sw + 6, oy = mt + sw + 6;
  o.order.forEach(function (ri, r) {
    o.order.forEach(function (ci, c) {
      var v = o.matrix[ri][ci], rect = sv('rect', {x: ox + c * cell, y: oy + r * cell, width: cell - 1, height: cell - 1, fill: ri === ci ? '#dfe5ee' : colour(v)});
      hover(rect, function () { return o.tip(ri, ci); }); svg.appendChild(rect);
      if (cell >= 36 && isNum(v) && ri !== ci) svg.appendChild(sv('text', {x: ox + c * cell + cell / 2, y: oy + r * cell + cell / 2 + 4, 'text-anchor': 'middle', 'font-size': 10, fill: (v - vmin) / (vmax - vmin || 1) > 0.6 ? '#101820' : '#fff', 'pointer-events': 'none', text: v.toFixed(3)}));
    });
    var t = sv('text', {x: ml - 4, y: oy + r * cell + cell / 2 + 4, 'text-anchor': 'end', 'font-size': Math.min(11.5, cell - 1), fill: '#17202e', text: o.labels[ri]}); if (o.onClickLabel) { t.style.cursor = 'pointer'; t.addEventListener('click', function () { o.onClickLabel(ri); }); } svg.appendChild(t);
    svg.appendChild(sv('rect', {x: ml, y: oy + r * cell, width: sw, height: cell - 1, fill: o.strip[ri]}));
    svg.appendChild(sv('rect', {x: ox + r * cell, y: mt, width: cell - 1, height: sw, fill: o.strip[ri]}));
    svg.appendChild(sv('text', {transform: 'translate(' + (ox + r * cell + cell / 2 + 4) + ',' + (mt - 4) + ') rotate(-60)', 'font-size': Math.min(11.5, cell - 1), fill: '#17202e', text: o.labels[ri]}));
  });
  var lx = ox + n * cell + 24, gid = 'g' + Math.floor(Math.random() * 1e6), defs = sv('defs'), lg = sv('linearGradient', {id: gid, x1: 0, y1: 1, x2: 0, y2: 0});
  [0, .25, .5, .75, 1].forEach(function (t) { lg.appendChild(sv('stop', {offset: t * 100 + '%', 'stop-color': colour(vmin + t * (vmax - vmin))})); }); defs.appendChild(lg); svg.appendChild(defs);
  var lh = Math.min(200, n * cell); svg.appendChild(sv('rect', {x: lx, y: oy, width: 14, height: lh, fill: 'url(#' + gid + ')'}));
  niceTicks(vmin, vmax, 4).forEach(function (v) { var y = oy + lh - (v - vmin) / (vmax - vmin || 1) * lh; svg.appendChild(sv('text', {x: lx + 18, y: y + 4, 'font-size': 10, fill: AX, text: v.toFixed(2)})); });
  return svg;
}

/* ---------- page helpers ---------- */
var MD = {}; D.metricDefs.forEach(function (m) { MD[m.key] = m; });
var RULE = {}; D.rules.forEach(function (r) { RULE[r.id] = r; });
var RULEBYMETRIC = {}; D.rules.forEach(function (r) { (RULEBYMETRIC[r.metric] = RULEBYMETRIC[r.metric] || []).push(r); });
var NAV = null;
function designValue(s, key) { var v = s[key], l = (D.valueLabels || {})[key]; if (key === 'role') return v === 'sample' || !v ? 'sample' : '<span class="pill">' + esc((l && l[v]) || v) + '</span>'; return esc((l && l[v]) || v === undefined || v === null ? ((l && l[v]) || '') : v); }
function designText(s) { return (UI.design || []).filter(function (d) { return d.key !== 'role'; }).map(function (d) { var l = (D.valueLabels || {})[d.key]; return (l && l[s[d.key]]) || s[d.key]; }).filter(function (x) { return x; }).map(esc).join(' &middot; '); }
function goSample(id) { location.hash = '#sample/' + encodeURIComponent(id); }
function card(title, cap, body, tools) { var c = el('div', {class: 'card'}); if (tools) c.appendChild(tools); if (title) c.appendChild(el('h3', {text: title})); if (cap) c.appendChild(el('p', {class: 'cap', html: cap})); if (body) c.appendChild(body); return c; }
function pageHead(t, lead) { return [el('h2', {class: 'title', text: t}), el('p', {class: 'lead', html: lead || ''})]; }
function svgBox(svg) { return el('div', {class: 'svgwrap'}, [svg]); }
/* Left margin (px) that fits the longest label in full at font size px (about 0.6 em per character), never below min. Labels are never truncated. */
function labW(texts, px, min) { var L = Math.max.apply(null, texts.map(function (t) { return String(t).length; }).concat([0])); return Math.max(min || 0, Math.ceil(16 + 0.6 * px * L)); }
function metricSelect(val, cb, only) { var sel = el('select', {onchange: function () { cb(sel.value); }}), cats = uniq(D.metricDefs.map(function (m) { return m.cat; })); cats.forEach(function (c) { var og = el('optgroup', {label: c}); D.metricDefs.filter(function (m) { return m.cat === c && (!only || only(m)); }).forEach(function (m) { og.appendChild(el('option', {value: m.key, text: m.label + (m.unit ? ' (' + m.unit + ')' : '')})); }); if (og.children.length) sel.appendChild(og); }); sel.value = val; return sel; }
function hasData(key) { return D.samples.some(function (s) { return isNum(s.metrics[key]); }); }
function median(a) { a = a.filter(isNum).sort(function (x, y) { return x - y; }); if (!a.length) return NaN; var h = a.length >> 1; return a.length % 2 ? a[h] : (a[h - 1] + a[h]) / 2; }
function verdictCounts() { var c = {}; D.verdictOrder.forEach(function (v) { c[v] = 0; }); D.samples.forEach(function (s) { c[s.verdict]++; }); return c; }
function sampleSearch(onPick, current) {
  var sel = el('select', {onchange: function () { onPick(sel.value); }}); D.samples.forEach(function (s) { sel.appendChild(el('option', {value: s.id, text: s.name + '  [' + s.verdict + ']'})); }); sel.value = current; return sel;
}

/* ---------- OVERVIEW ---------- */
function pageOverview(root) {
  root.appendChild(pageHead('Overview', 'Verdict summary, dataset-level findings and the samples that need attention. Click a tile to filter the sample table.').reduce(function (f, n) { f.appendChild(n); return f; }, document.createDocumentFragment()));
  var vc = verdictCounts(), tiles = el('div', {class: 'tiles'});
  tiles.appendChild(el('div', {class: 'tile', style: 'border-top-color:var(--navy)'}, [el('b', {text: D.samples.length}), el('span', {text: 'samples evaluated'})]));
  D.verdictOrder.slice().reverse().forEach(function (v) { if (!vc[v]) return; var t = el('div', {class: 'tile click', style: 'border-top-color:' + VC[v], onclick: function () { SAMPLEFILTER = v; location.hash = '#samples'; }}, [el('b', {text: vc[v]}), el('span', {html: chip(v)})]); tiles.appendChild(t); });
  var cg = D.groups.filter(function (g) { return g.verdict === 'CONCORDANT'; }).length, mg = D.groups.filter(function (g) { return g.verdict !== 'NO_REPLICATE'; }).length;
  tiles.appendChild(el('div', {class: 'tile', style: 'border-top-color:var(--accent)'}, [el('b', {text: cg + ' / ' + mg}), el('span', {text: 'replicate groups concordant'})]));
  var inv = D.inventory.tests, tot = 0, ok = 0; inv.forEach(function (t) { Object.keys(t.status).forEach(function (sid) { var st = t.status[sid]; if (st !== 'NOT_APPLICABLE') { tot++; if (st === 'AVAILABLE' || st === 'DERIVED') ok++; } }); });
  tiles.appendChild(el('div', {class: 'tile', style: 'border-top-color:#CC79A7'}, [el('b', {text: tot ? Math.round(100 * ok / tot) + '%' : '–'}), el('span', {text: 'QC evidence available or derived'})]));
  root.appendChild(tiles);
  /* findings */
  var fb = el('div'); D.findings.forEach(function (f) { var cls = /reversed|not judged|disagree/i.test(f.message) ? ' warn' : ''; fb.appendChild(el('div', {class: 'callout' + cls}, [el('b', {class: 'scope', text: f.scope}), f.message])); });
  root.appendChild(card('Dataset findings', 'Issues that no single sample shows. Read these before the per-sample flags.', fb));
  /* groups stacked */
  var gb = el('div'); var gmap = {}; D.samples.forEach(function (s) { (gmap[s.group] = gmap[s.group] || []).push(s); });
  Object.keys(gmap).forEach(function (g) {
    var row = el('div', {class: 'grouprow'}), bar = el('div', {class: 'sbar'}), cnt = {};
    gmap[g].forEach(function (s) { cnt[s.verdict] = (cnt[s.verdict] || 0) + 1; }); D.verdictOrder.forEach(function (v) { if (cnt[v]) bar.appendChild(el('i', {style: 'width:' + 100 * cnt[v] / gmap[g].length + '%;background:' + VC[v], title: cnt[v] + ' ' + v})); });
    var gi = D.groups.filter(function (x) { return x.group === g; })[0];
    row.appendChild(el('div', {html: '<b>' + esc(g) + '</b> <span class="muted">(' + gmap[g].length + ')</span>'})); row.appendChild(bar); row.appendChild(el('div', {html: gi ? chip(gi.verdict, D.groupColours) + (isNum(g.min_pairwise) ? ' <span class="muted">' + ((D.pairs || {}).short || 'r') + '=' + gi.min_pairwise.toFixed(3) + '</span>' : '') : ''})); gb.appendChild(row);
  });
  root.appendChild(card('Verdicts by replicate group', UI.groupCaption || 'Bar = share of samples per verdict; chip = replicate concordance.', el('div', {style: 'max-height:340px;overflow:auto'}, [gb])));
  /* attention */
  var need = D.samples.filter(function (s) { return s.issues.length; }).sort(function (a, b) { return D.verdictOrder.indexOf(a.verdict) - D.verdictOrder.indexOf(b.verdict) || b.nFail - a.nFail || b.nWarn - a.nWarn; });
  var box = el('div'), shown = 12;
  function drawNeed() {
    box.innerHTML = ''; if (!need.length) box.appendChild(el('div', {class: 'empty', text: 'No sample has a WARN or FAIL.'}));
    need.slice(0, shown).forEach(function (s, i) {
      var d = el('details', {class: 'issue'});
      d.appendChild(el('summary', {html: '<b>' + esc(s.name) + '</b> ' + chip(s.verdict) + ' <span class="muted">' + esc(s.group) + (CAT && s[CAT] ? ' &middot; ' + esc(s[CAT]) : '') + ' &middot; ' + s.nFail + ' fail, ' + s.nWarn + ' warn</span>'}));
      var ul = el('ul'); s.issues.forEach(function (r) { ul.appendChild(el('li', {html: statusBadge(r.status) + ' <b>' + esc(r.title) + '</b> ' + gradeBadge(r.grade) + ': ' + esc(r.message) + '<br><small>Decision aid: ' + esc(r.remedy) + '</small>'})); });
      var b = el('div', {class: 'body'}, [ul, el('button', {class: 'btn sm', text: 'Open full evidence', onclick: function () { goSample(s.id); }})]); d.appendChild(b); box.appendChild(d);
    });
    if (need.length > shown) box.appendChild(el('button', {class: 'btn', text: 'Show all ' + need.length + ' flagged samples', onclick: function () { shown = need.length; drawNeed(); }}));
  }
  drawNeed(); root.appendChild(card('Samples that need attention (' + need.length + ')', 'Worst first. A flag is a prompt to look, not a verdict on the experiment.', box));
  root.appendChild(card('Verdict meaning', null, el('div', {html: D.verdictOrder.slice().reverse().map(function (v) { return '<p style="margin:4px 0">' + chip(v) + ' ' + esc(D.verdictMeaning[v]) + '</p>'; }).join('')})));
}

/* ---------- SAMPLES ---------- */
var SAMPLEFILTER = null;
function pageSamples(root) {
  root.appendChild(pageHead('Samples', 'Every sample with its verdict and the metrics behind it. Cells are shaded when the rule for that metric warned or failed.').reduce(function (f, n) { f.appendChild(n); return f; }, document.createDocumentFragment()));
  var t = tabs([{id: 'table', label: 'Sample table', render: function (p) { p.appendChild(sampleTable()); }}, {id: 'matrix', label: 'QC matrix (samples × rules)', render: function (p) { p.appendChild(qcMatrix()); }}]); root.appendChild(t);
}
function sampleTable() {
  var cols = [{key: 'name', label: 'Sample', sticky: true, html: function (s) { return '<a href="#sample/' + encodeURIComponent(s.id) + '"><b>' + esc(s.name) + '</b></a>'; }, sort: function (s) { return s.name; }, csv: function (s) { return s.name; }},
    {key: 'verdict', label: 'Verdict', sticky: true, html: function (s) { return chip(s.verdict); }, sort: function (s) { return D.verdictOrder.indexOf(s.verdict); }, csv: function (s) { return s.verdict; }},
    {key: 'fw', label: 'Fail / Warn', num: true, tip: 'Rules that failed / warned: the reason for the verdict', html: function (s) { return '<b style="color:var(--poor)">' + s.nFail + '</b> / <b style="color:#9a6b00">' + s.nWarn + '</b>'; }, sort: function (s) { return s.nFail * 100 + s.nWarn; }, csv: function (s) { return s.nFail + '/' + s.nWarn; }},
    {key: 'group', label: 'Group', group: 'Design', html: function (s) { return esc(s.group); }}].concat((UI.design || []).map(function (d) { return {key: d.key, label: d.label, group: 'Design', html: function (s) { return designValue(s, d.key); }}; }));
  D.metricDefs.filter(function (m) { return !m.hideInTable && hasData(m.key); }).forEach(function (m) {
    cols.push({key: m.key, label: m.label + (m.unit ? ' (' + m.unit + ')' : ''), group: m.cat, num: true, tip: m.tip || m.label,
      html: function (s) { return isNum(s.metrics[m.key]) ? fmt(s.metrics[m.key], m.dec) : '<span class="na">–</span>'; }, sort: function (s) { return s.metrics[m.key]; },
      cls: function (s) { var rs = RULEBYMETRIC[m.key]; if (!rs) return ''; for (var i = 0; i < s.results.length; i++) { if (RULE[s.results[i].rule] && RULE[s.results[i].rule].metric === m.key && (s.results[i].status === 'WARN' || s.results[i].status === 'FAIL')) return 's-' + s.results[i].status; } return ''; }});
  });
  var vsel = el('select', {onchange: function () { SAMPLEFILTER = vsel.value || null; tbl.redraw(); }}, [el('option', {value: '', text: 'all verdicts'})].concat(D.verdictOrder.map(function (v) { return el('option', {value: v, text: v}); }))); vsel.value = SAMPLEFILTER || '';
  var gsel = el('select', {onchange: function () { tbl.state.gf = gsel.value; tbl.redraw(); }}, [el('option', {value: '', text: 'all groups'})].concat(uniq(D.samples.map(function (s) { return s.group; })).map(function (g) { return el('option', {value: g, text: g}); })));
  var tbl = dataTable({columns: cols, rows: D.samples, pageSize: 25, csvName: 'sample_table', searchText: function (s) { return [s.name, s.group, CAT ? s[CAT] : '', s.verdict, s.id].join(' '); }, filter: function (s) { return (!SAMPLEFILTER || s.verdict === SAMPLEFILTER) && (!tbl || !tbl.state.gf || s.group === tbl.state.gf); }, toolbar: [el('label', {}, ['Verdict ', vsel]), el('label', {}, ['Group ', gsel])]});
  return el('div', {}, [el('div', {class: 'scrollhint', text: 'Wide table: drag the scroll bars above or below it, or use the arrow buttons. Name and verdict stay in view. Column-group buttons hide whole blocks of columns.'}), tbl, columnGuide(cols)]);
}
function qcMatrix() {
  var rules = D.rules.filter(function (r) { return r.scope === 'sample' || r.scope === 'group'; }).filter(function (r) { return D.samples.some(function (s) { return s.results.some(function (x) { return x.rule === r.id; }); }); });
  var order = 'verdict', box = el('div', {class: 'svgwrap'}), holder = el('div');
  function draw() {
    var ss = D.samples.slice().sort(function (a, b) { return order === 'name' ? a.name.localeCompare(b.name) : order === 'group' ? a.group.localeCompare(b.group) || a.name.localeCompare(b.name) : D.verdictOrder.indexOf(a.verdict) - D.verdictOrder.indexOf(b.verdict) || b.nFail - a.nFail || b.nWarn - a.nWarn; });
    var cw = 26, rh = 20, ml = labW(ss.map(function (s) { return s.name; }), 11.5, 190), tl = 0.56 * 11 * Math.max.apply(null, rules.map(function (r) { return r.title.length; }).concat([10])), mt = Math.ceil(20 + 0.87 * tl), W = ml + rules.length * cw + Math.ceil(20 + 0.5 * tl), H = mt + ss.length * rh + 20, svg = newSvg(W, H);
    rules.forEach(function (r, j) { svg.appendChild(sv('text', {transform: 'translate(' + (ml + j * cw + cw / 2 + 4) + ',' + (mt - 6) + ') rotate(-60)', 'font-size': 11, fill: '#17202e', text: r.title})); });
    ss.forEach(function (s, i) {
      var y = mt + i * rh; var t = sv('text', {x: ml - 8, y: y + 14, 'text-anchor': 'end', 'font-size': 11.5, fill: '#17202e', text: s.name}); t.style.cursor = 'pointer'; t.addEventListener('click', function () { goSample(s.id); }); svg.appendChild(t);
      svg.appendChild(sv('rect', {x: ml - 6, y: y + 2, width: 4, height: rh - 4, fill: VC[s.verdict]}));
      rules.forEach(function (r, j) {
        var res = null; s.results.forEach(function (x) { if (x.rule === r.id) res = x; });
        var col = !res ? '#f4f6fa' : res.status === 'NA' ? (res.missing ? '#c9ced8' : '#f4f6fa') : STC[res.status]; var rc = sv('rect', {x: ml + j * cw, y: y + 2, width: cw - 2, height: rh - 4, rx: 3, fill: col, opacity: res && res.status === 'INFO' ? 0.5 : 1});
        hover(rc, function () { return '<b>' + esc(s.name) + '</b><br>' + esc(r.title) + '<br>' + (res ? statusBadge(res.status) + ' ' + esc(res.message) : 'not applicable') + (res ? '<br>grade ' + res.grade : ''); }); rc.style.cursor = 'pointer'; rc.addEventListener('click', function () { goSample(s.id); }); svg.appendChild(rc);
      });
    });
    box.innerHTML = ''; box.appendChild(svg); box.svg = svg;
  }
  var ord = el('select', {onchange: function () { order = ord.value; draw(); }}, [el('option', {value: 'verdict', text: 'verdict (worst first)'}), el('option', {value: 'group', text: 'replicate group'}), el('option', {value: 'name', text: 'name'})]);
  var leg = el('div', {class: 'legend', html: ['PASS', 'WARN', 'FAIL', 'INFO'].map(function (k) { return '<span class="k"><i style="background:' + STC[k] + '"></i>' + k + '</span>'; }).join('') + '<span class="k"><i style="background:#c9ced8"></i>core metric missing</span><span class="k"><i style="background:#f4f6fa;border:1px solid #dde3ec"></i>not applicable</span>'});
  holder.appendChild(el('div', {class: 'toolbar'}, [el('label', {}, ['Sort rows by ', ord]), leg, figTools(function () { return box.svg; }, 'qc_matrix')])); holder.appendChild(box); draw(); return card('QC matrix', 'One row per sample, one column per rule. Scales to many samples: scroll horizontally and vertically; click a row label or cell to open the sample.', holder);
}

/* ---------- SAMPLE DETAIL ---------- */
/* Fixed-scale bullet bar: the scale belongs to the rule (rule.axis in rules.json), never to the sample or the cohort. */
function scaleLn(rule, ln) { var o = {}; Object.keys(ln).forEach(function (k) { o[k] = ['warn', 'fail', 'low', 'high', 'critical'].indexOf(k) >= 0 ? dv(rule, ln[k]) : ln[k]; }); return o; }
function ruleAxis(rule, ln) {
  if (rule.axis && isNum(rule.axis[0]) && isNum(rule.axis[1])) return [dv(rule, rule.axis[0]), dv(rule, rule.axis[1])];
  var v = [ln.warn, ln.fail, ln.low, ln.high].filter(isNum); return [0, Math.max.apply(null, v) * 2 || 1];
}
function zonesOf(rule, ln) {
  ln = scaleLn(rule, ln); var ax = ruleAxis(rule, ln), lo = ax[0], hi = ax[1], w = ln.warn, f = ln.fail, z = [], G = '#bfe6d9', A = '#fdecc8', O = '#f7c9b0';
  if (rule.direction === 'range') { z = [[lo, ln.low, A, 'WARN'], [ln.low, ln.high, G, 'PASS'], [ln.high, hi, A, 'WARN']]; }
  else if (rule.direction === 'min') { if (isNum(f)) z.push([lo, f, O, 'FAIL']); if (isNum(w)) z.push([isNum(f) ? f : lo, w, A, 'WARN']); z.push([isNum(w) ? w : (isNum(f) ? f : lo), hi, G, 'PASS']); }
  else { z.push([lo, isNum(w) ? w : (isNum(f) ? f : hi), G, 'PASS']); if (isNum(w)) z.push([w, isNum(f) ? f : hi, A, 'WARN']); if (isNum(f)) z.push([f, hi, O, 'FAIL']); }
  return {ax: ax, z: z};
}
function bullet(res, rule, proto) {
  if (!rule || !isNum(res.value)) return '';
  var ln = (rule.lines[proto] || {}), lnS = scaleLn(rule, ln), sfx = dsfx(rule);
  if (rule.direction !== 'range' && !isNum(ln.warn) && !isNum(ln.fail)) return '';
  if (rule.direction === 'range' && !isNum(ln.low)) return '';
  var Z = zonesOf(rule, ln), lo = Z.ax[0], hi = Z.ax[1], W = 160, H = 30, v = dv(rule, res.value), X = function (t) { return Math.max(0, Math.min(1, (t - lo) / (hi - lo))) * W; };
  var parts = '', marks = {};
  Z.z.forEach(function (q) { var x0 = X(q[0]), x1 = X(q[1]); if (x1 > x0) parts += '<rect x="' + x0.toFixed(1) + '" y="2" width="' + (x1 - x0).toFixed(1) + '" height="10" fill="' + q[2] + '"/>'; });
  [lo, hi].concat([lnS.warn, lnS.fail, lnS.low, lnS.high].filter(isNum)).forEach(function (t) { marks[t] = 1; });
  var lastX = -99; Object.keys(marks).map(Number).sort(function (a, b) { return a - b; }).forEach(function (t) { var x = X(t); if (x - lastX < 17 && t !== hi) { parts += '<line x1="' + x.toFixed(1) + '" x2="' + x.toFixed(1) + '" y1="12" y2="15" stroke="#7a879c" stroke-width="1"/>'; return; } lastX = x; var anc = t === lo ? 'start' : t === hi ? 'end' : 'middle'; parts += '<line x1="' + x.toFixed(1) + '" x2="' + x.toFixed(1) + '" y1="12" y2="15" stroke="#7a879c" stroke-width="1"/><text x="' + x.toFixed(1) + '" y="26" font-size="9" fill="#5b6980" text-anchor="' + anc + '">' + fmt(t) + (t === hi || t === lo ? sfx : '') + '</text>'; });
  var out = v < lo || v > hi, x = X(v);
  parts += out ? '<path d="M' + (v > hi ? W : 0) + ' 7 l' + (v > hi ? -7 : 7) + ' -5 v10 z" fill="#17202e"/>' : '<rect x="' + (x - 2).toFixed(1) + '" y="0" width="4" height="14" fill="#17202e"/>';
  return '<svg class="bullet" width="' + W + '" height="' + H + '" role="img"><title>' + esc(rule.title) + ': ' + fmt(v) + (out ? ' (beyond the ' + (v > hi ? 'upper' : 'lower') + ' end of the fixed ' + fmt(lo) + '-' + fmt(hi) + ' scale)' : ' on the fixed scale ' + fmt(lo) + '-' + fmt(hi)) + '</title>' + parts + '</svg>';
}
window.__fmt = fmt;
function ruleInfoHtml(rule, proto, res) {
  var ln0 = (rule.lines[proto] || {}), Z = zonesOf(rule, ln0), ln = scaleLn(rule, ln0), f = ln.fail, w = ln.warn, d = rule.direction, rows = [], lg = ln.grades || {}, sx = dsfx(rule), fmt = function (x, y) { return (y === 'nosfx' ? window.__fmt(x) : window.__fmt(x, y)) + (isNum(x) && y !== 'nosfx' ? sx : ''); };
  function row(cls, lab, txt, g) { rows.push('<tr><td><span class="zdot ' + cls + '"></span>' + lab + '</td><td>' + txt + '</td><td>' + (g ? gradeBadge(g) : '') + '</td></tr>'); }
  if (d === 'min') { row('pass', 'PASS', isNum(w) ? '&ge; ' + fmt(w) : (isNum(f) ? '&ge; ' + fmt(f) : ''), ''); if (isNum(w)) row('warn', 'WARN', (isNum(f) ? fmt(f) + ' &le; value &lt; ' : 'value &lt; ') + fmt(w), lg.warn || rule.grade); if (isNum(f)) row('fail', 'FAIL', '&lt; ' + fmt(f), lg.fail || rule.grade); if (isNum(ln.critical)) row('fail', 'FAIL (critical)', '&lt; ' + fmt(ln.critical), lg.critical || rule.grade); }
  else if (d === 'max') { row('pass', 'PASS', '&le; ' + fmt(isNum(w) ? w : f), ''); if (isNum(w)) row('warn', 'WARN', fmt(w) + ' &lt; value' + (isNum(f) ? ' &le; ' + fmt(f) : ''), lg.warn || rule.grade); if (isNum(f)) row('fail', 'FAIL', '&gt; ' + fmt(f), lg.fail || rule.grade); if (isNum(ln.critical)) row('fail', 'FAIL (critical)', '&gt; ' + fmt(ln.critical), lg.critical || rule.grade); }
  else { row('pass', 'PASS', fmt(ln.low) + ' &le; value &le; ' + fmt(ln.high), ''); row('warn', 'WARN', 'outside that window', lg.warn || rule.grade); }
  var refs = (rule.refs || []).map(function (id) { var r = (D.refs || []).filter(function (q) { return q.id === id; })[0]; return r ? '<li>' + (r.url ? '<a href="' + esc(r.url) + '" target="_blank" rel="noopener">' + esc(r.title) + '</a>' : esc(r.title)) + '</li>' : ''; }).join('');
  var gl = {}; [rule.grade, lg.warn, lg.fail].forEach(function (g) { if (g) gl[g] = 1; });
  return '<h4>' + esc(rule.title) + '</h4><div class="pmeta">Metric <code>' + esc(rule.metric) + '</code> &middot; ' + (d === 'min' ? 'higher is better' : d === 'max' ? 'lower is better' : 'should stay inside a window') + (D.lineKeys && D.lineKeys.length > 1 ? ' &middot; ' + esc(UI.lineKeyLabel || 'protocol') + ' ' + esc(proto) : '') + '</div>'
    + '<table class="ptab"><tr><th>Zone</th><th>Value</th><th>Evidence</th></tr>' + rows.join('') + '</table>'
    + '<p><b>Bar scale:</b> fixed for this rule at ' + fmt(Z.ax[0], 'nosfx') + ' to ' + fmt(Z.ax[1]) + ' for every sample (not derived from the cohort). Values beyond an end are drawn as an arrow at that end.</p>'
    + (ln.note ? '<p><b>Protocol note:</b> ' + esc(ln.note) + '</p>' : '')
    + '<p><b>Basis of the limits:</b> ' + esc((res && res.source) || rule.source) + '</p>'
    + '<p><b>Evidence grades:</b></p><ul class="pgr">' + Object.keys(gl).map(function (g) { return '<li>' + gradeBadge(g) + ' ' + esc(D.grades[g] || '') + '</li>'; }).join('') + '</ul>'
    + (refs ? '<p><b>References:</b></p><ul>' + refs + '</ul>' : '') + (rule.remedy ? '<p><b>Decision aid:</b> ' + esc(rule.remedy) + '</p>' : '');
}
var POP = null;
function closePop() { if (POP) { POP.remove(); POP = null; } }
function openPop(btn, html) {
  closePop(); POP = el('div', {class: 'popover', role: 'dialog', html: '<button class="pclose" aria-label="Close">&times;</button>' + html}); document.body.appendChild(POP);
  POP.querySelector('.pclose').addEventListener('click', closePop);
  var r = btn.getBoundingClientRect(), w = POP.offsetWidth, h = POP.offsetHeight, x = Math.min(Math.max(8, r.right - w), innerWidth - w - 8), y = r.bottom + 6; if (y + h > innerHeight - 8) y = Math.max(8, r.top - h - 6);
  POP.style.left = x + 'px'; POP.style.top = y + 'px';
}
document.addEventListener('click', function (ev) {
  var b = ev.target.closest && ev.target.closest('.info[data-rule]');
  if (b) { ev.stopPropagation(); var sm = S[b.getAttribute('data-sid')], rule = RULE[b.getAttribute('data-rule')], res = sm && sm.results.filter(function (q) { return q.rule === rule.id; })[0]; if (rule && sm) openPop(b, ruleInfoHtml(rule, sm.lk, res || {})); return; }
  if (POP && !POP.contains(ev.target)) closePop();
});
document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape') closePop(); });
function pageSample(root, sid) {
  var s = S[sid] || D.samples[0]; sid = s.id; var idx = D.samples.indexOf(s);
  root.appendChild(pageHead('Sample evidence', 'Every rule applied to one sample with its value, cohort median, limit, evidence grade and decision aid.').reduce(function (f, n) { f.appendChild(n); return f; }, document.createDocumentFragment()));
  var sel = sampleSearch(function (v) { goSample(v); }, sid);
  root.appendChild(el('div', {class: 'toolbar'}, [el('label', {}, ['Sample ', sel]), el('button', {class: 'btn', text: '‹ previous', onclick: function () { goSample(D.samples[(idx + D.samples.length - 1) % D.samples.length].id); }}), el('button', {class: 'btn', text: 'next ›', onclick: function () { goSample(D.samples[(idx + 1) % D.samples.length].id); }})]));
  var head = el('div', {class: 'card'}, [el('div', {html: '<span style="font-size:20px;font-weight:700">' + esc(s.name) + '</span> &nbsp; ' + chip(s.verdict) + (s.included === 'no' ? ' <span class="pill">excluded downstream</span>' : '') + (s.role && s.role !== 'sample' ? ' <span class="pill">' + esc(((D.valueLabels || {}).role || {})[s.role] || s.role) + '</span>' : '')}), el('div', {class: 'muted', html: 'ID ' + esc(s.id) + ' &middot; group <b>' + esc(s.group) + '</b> &middot; ' + designText(s) + ' &middot; ' + s.nFail + ' fail, ' + s.nWarn + ' warn'}), el('p', {style: 'margin:8px 0 0', text: D.verdictMeaning[s.verdict]})]);
  root.appendChild(head);
  QCX.sampleBanners.forEach(function (f) { f(root, s); });
  var rows = s.results.map(function (r) { return {r: r, rule: RULE[r.rule]}; });
  var cols = [{key: 'title', label: 'Rule', sticky: true, wrap: true, html: function (x) { return '<b>' + esc(x.r.title) + '</b>' + (x.r.core ? ' <span class="pill">core</span>' : ''); }, sort: function (x) { return x.r.title; }},
    {key: 'status', label: 'Status', html: function (x) { return statusBadge(x.r.status); }, sort: function (x) { return ['FAIL', 'WARN', 'PASS', 'INFO', 'NA'].indexOf(x.r.status); }},
    {key: 'value', label: 'Value', num: true, html: function (x) { return isNum(x.r.value) ? '<b>' + fmt(dv(x.rule, x.r.value)) + '</b>' + dsfx(x.rule) : (typeof x.r.value === 'string' && x.r.value ? esc(x.r.value) : '<span class="na">–</span>'); }, sort: function (x) { return x.r.value; }},
    {key: 'cohort', label: 'Cohort median', num: true, html: function (x) { var m = x.rule ? median(D.samples.filter(function (z) { return ((z.role || 'sample') === (s.role || 'sample')); }).map(function (z) { return z.metrics[x.rule.metric]; })) : NaN; return fmt(m) + (isNum(m) && x.rule ? dsfx(x.rule) : ''); }},
    {key: 'limit', label: 'Limit', html: function (x) { return x.r.limit === null || x.r.limit === undefined ? '' : (isNum(x.r.limit) ? fmt(dv(x.rule, x.r.limit)) + dsfx(x.rule) : esc(x.r.limit)); }},
    {key: 'grade', label: 'Grade', html: function (x) { return gradeBadge(x.r.grade); }, sort: function (x) { return x.r.grade; }},
    {key: 'bar', label: 'Position vs limits', html: function (x) { return bullet(x.r, x.rule, s.lk); }},
    {key: 'msg', label: 'What it means', wrap: true, html: function (x) { return (x.rule ? '<button class="info" data-rule="' + esc(x.rule.id) + '" data-sid="' + esc(sid) + '" title="Limits, scale and sources for this rule" aria-label="Rule details">i</button> ' : '') + esc(x.r.message) + (x.r.remedy && (x.r.status === 'WARN' || x.r.status === 'FAIL') ? '<br><small class="muted">Decision aid: ' + esc(x.r.remedy) + '</small>' : ''); }}];
  root.appendChild(card('Rule scorecard', 'Bar: green = pass, amber = WARN zone, orange = FAIL zone, black tick = this sample. Each rule has one fixed scale (the same for every sample); the numbers under the bar are the scale ends and the limits. Click the i for the exact limits, evidence and sources.', dataTable({columns: cols, rows: rows, pageSize: 0, csvName: 'scorecard_' + sid, searchText: function (x) { return x.r.title + ' ' + x.r.status + ' ' + x.r.message; }})));
  if (s.notEval.length) root.appendChild(card('Not evaluated (metric missing)', null, el('p', {text: s.notEval.join('; ')})));
  var ev = D.inventory.tests.map(function (t) { return {t: t, st: t.status[sid]}; }).filter(function (x) { return x.st; });
  root.appendChild(card('Evidence for this sample', 'Which QC tests were available, derived or missing for this sample.', el('div', {html: ev.map(function (x) { return '<span class="pill" title="' + esc(x.t.title) + '">' + esc(x.t.id) + ': <b>' + x.st.replace(/_/g, ' ').toLowerCase() + '</b></span>'; }).join(' ')})));
  QCX.sampleExtras.forEach(function (f) { f(root, s); });
}

/* ---------- LIBRARY & COVERAGE ---------- */
function pageLibrary(root) {
  root.appendChild(pageHead(pageLabel('library'), UI.libraryLead || 'Compare samples on any metric, with the rule limits drawn in. All charts are interactive: hover for values, click a sample to open its evidence, toggle legend entries, export as SVG or PNG.').reduce(function (f, n) { f.appendChild(n); return f; }, document.createDocumentFragment()));
  root.appendChild(tabs([{id: 'explorer', label: 'Metric explorer', render: explorer}, {id: 'scatter', label: 'Scatter', render: function (p) { scatter(p); }}].concat(QCX.libraryTabs)));
}
function explorer(p) {
  var key = hasData(UI.defaultExplorer) ? UI.defaultExplorer : D.metricDefs[0].key, order = 'desc', off = {}, holder = el('div'), lg = el('div'), svgRef = null;
  function draw() { holder.innerHTML = ''; var svg = barExplorer(MD[key], order, off, goSample); svgRef = svg; holder.appendChild(svgBox(svg)); lg.innerHTML = ''; lg.appendChild(legend(COLORBY.mode, off, function () { off = off; draw(); drawLg(); })); }
  function drawLg() { lg.innerHTML = ''; lg.appendChild(legend(COLORBY.mode, off, function () { draw(); })); }
  var ms = metricSelect(key, function (v) { key = v; draw(); }, function (m) { return hasData(m.key); });
  var ord = el('select', {onchange: function () { order = ord.value; draw(); }}, [['desc', 'value (high first)'], ['asc', 'value (low first)'], ['name', 'name'], ['group', 'replicate group'], ['verdict', 'verdict']].map(function (o) { return el('option', {value: o[0], text: o[1]}); }));
  p.appendChild(card('Metric explorer', 'One row per sample. Dashed lines are the WARN (amber) and FAIL (orange) limits of the rule tied to the metric; protocol-specific limits are labelled.', el('div', {}, [el('div', {class: 'toolbar'}, [el('label', {}, ['Metric ', ms]), el('label', {}, ['Sort ', ord]), colorSelect(function () { off = {}; draw(); drawLg(); }), figTools(function () { return svgRef; }, 'metric_explorer')]), lg, holder]))); draw(); drawLg();
}
function scatter(p, xk0, yk0, title, cap) {
  var xk = hasData(xk0 || UI.defaultX) ? (xk0 || UI.defaultX) : D.metricDefs[0].key, yk = hasData(yk0 || UI.defaultY) ? (yk0 || UI.defaultY) : D.metricDefs[1].key, off = {}, holder = el('div'), lg = el('div'), ref = null;
  function draw() { holder.innerHTML = ''; ref = scatterChart(MD[xk], MD[yk], off, goSample); holder.appendChild(svgBox(ref)); lg.innerHTML = ''; lg.appendChild(legend(COLORBY.mode, off, draw)); lg.appendChild(el('div', {class: 'muted', style: 'font-size:12px;margin-top:4px', html: (UI.cats && UI.cats.length > 1) ? 'Marker shape = ' + esc(UI.catLabel || 'category') + ': ' + (UI.cats).map(function (q, i) { return ['●', '■', '▲'][i % 3] + ' ' + q; }).join(' &nbsp; ') : ''})); }
  var xs = metricSelect(xk, function (v) { xk = v; draw(); }, function (m) { return hasData(m.key); }), ys = metricSelect(yk, function (v) { yk = v; draw(); }, function (m) { return hasData(m.key); });
  p.appendChild(card(title || 'Scatter', cap || UI.scatterCaption || 'Any metric against any other. Dashed lines = rule limits.', el('div', {}, [el('div', {class: 'toolbar'}, [el('label', {}, ['X ', xs]), el('label', {}, ['Y ', ys]), colorSelect(function () { off = {}; draw(); }), figTools(function () { return ref; }, 'scatter')]), lg, holder]))); draw();
}
/* ---------- REPLICATES ---------- */
function pageReplicates(root) {
  if (QCX.replicates) { QCX.replicates(root); return; }
  var P = D.pairs || {ids: [], matrix: [], order: []}, PL = P.label || 'correlation', G0 = D.groups[0] || {};
  root.appendChild(pageHead(pageLabel('replicates'), UI.replicateLead || 'Concordance between samples. Cross-group pairs are shown for context but not judged.').reduce(function (f, n) { f.appendChild(n); return f; }, document.createDocumentFragment()));
  if (!P.ids.length) { root.appendChild(card('Replicates', null, el('div', {class: 'empty', text: UI.replicateEmpty || 'Concordance was not derived.'}))); return; }
  var ids = P.ids, labels = ids.map(function (i) { return S[i].name; }), clustered = false, holder = el('div'), ref = null, vals = [];
  P.matrix.forEach(function (r, i) { r.forEach(function (v, j) { if (i !== j && isNum(v)) vals.push(v); }); });
  function draw() {
    holder.innerHTML = ''; var order = clustered ? P.order : ids.map(function (_, i) { return i; }); if (!clustered) order = order.slice().sort(function (a, b) { return S[ids[a]].group.localeCompare(S[ids[b]].group) || labels[a].localeCompare(labels[b]); });
    var vmin = Math.min.apply(null, vals) - 0.02, vmax = Math.max.apply(null, vals) + 0.004;
    ref = heatmap({labels: labels, matrix: P.matrix, order: order, vmin: Math.max(0, vmin), vmax: Math.min(1, vmax), strip: ids.map(function (i) { return colorOf(S[i], COLORBY.mode === 'verdict' ? 'group' : COLORBY.mode); }), tip: function (i, j) { var a = S[ids[i]], b = S[ids[j]]; if (i === j) return '<b>' + esc(a.name) + '</b>'; return '<b>' + esc(a.name) + '</b> vs <b>' + esc(b.name) + '</b><br>' + esc(PL) + ' ' + fmt(P.matrix[i][j], 4) + (P.shared ? '<br>' + esc(P.sharedLabel || 'shared sites') + ' ' + fmt(P.shared[i][j], 0) : '') + '<br>' + (a.group === b.group ? 'same group' : 'different groups'); }, onClickLabel: function (i) { goSample(ids[i]); }});
    holder.appendChild(svgBox(ref));
  }
  var cb = el('input', {type: 'checkbox', onchange: function () { clustered = cb.checked; draw(); }});
  root.appendChild(card('Concordance heatmap', 'Rows and columns are ordered by replicate group; tick the box to order by hierarchical clustering instead (average linkage on 1 - ' + esc(PL) + '; it reorders samples only). Side strip colours = replicate group. Hover a cell for the value.', el('div', {}, [el('div', {class: 'toolbar'}, [el('label', {}, [cb, ' cluster samples']), figTools(function () { return ref; }, 'replicate_concordance')]), holder]))); draw();
  var hasMem = D.groups.some(function (g) { return g.members; }), hasOut = D.groups.some(function (g) { return g.outliers; }), hasType = D.groups.some(function (g) { return g.replicate_type; });
  var gcols = [{key: 'group', label: 'Group', sticky: true, html: function (g) { return '<b>' + esc(g.group) + '</b>'; }}, {key: 'n', label: 'Samples', num: true}];
  if (hasMem) gcols.push({key: 'members', label: 'Members', wrap: true, html: function (g) { return esc(g.members); }});
  gcols.push({key: 'min_pairwise', label: 'Worst pair (' + PL + ')', num: true, html: function (g) { return fmt(g.min_pairwise, 4); }, sort: function (g) { return g.min_pairwise; }}, {key: 'median_pairwise', label: 'Median pair (' + PL + ')', num: true, html: function (g) { return fmt(g.median_pairwise, 4); }, sort: function (g) { return g.median_pairwise; }});
  if (hasType) gcols.push({key: 'replicate_type', label: 'Replicate type', html: function (g) { return esc(g.replicate_type || ''); }});
  gcols.push({key: 'verdict', label: 'Verdict', html: function (g) { return chip(g.verdict, D.groupColours); }, sort: function (g) { return g.verdict; }});
  if (hasOut) gcols.push({key: 'outliers', label: 'Named outlier', html: function (g) { return esc(g.outliers || ''); }});
  gcols.push({key: 'note', label: 'Note', wrap: true, html: function (g) { return esc(g.note || ''); }});
  root.appendChild(card('Replicate groups', (isNum(G0.warn_line) ? 'Lines: WARN below ' + G0.warn_line + ', FAIL below ' + G0.fail_line + '. ' : '') + 'With two samples the atypical one is never named; with three or more an outlier is named only when the others agree.', dataTable({columns: gcols, rows: D.groups, pageSize: 25, csvName: 'replicate_groups', searchText: function (g) { return g.group + ' ' + (g.members || ''); }})));
  var within = el('input', {type: 'checkbox', onchange: function () { pt.redraw(); }}), prow = D.pairRows, hasMad = prow.some(function (r) { return isNum(r.mad); }), hasSh = prow.some(function (r) { return isNum(r.shared); });
  var pcols = [{key: 'a', label: 'Sample A', sticky: true, html: function (r) { return esc(r.a); }}, {key: 'b', label: 'Sample B', html: function (r) { return esc(r.b); }}, {key: 'same', label: 'Same group', html: function (r) { return r.same ? 'yes' : 'no'; }}, {key: 'r', label: PL, num: true, html: function (r) { return fmt(r.r, 4); }, sort: function (r) { return r.r; }, cls: function (r) { return r.same && isNum(r.r) && isNum(G0.warn_line) && r.r < G0.warn_line ? 's-WARN' : ''; }}];
  if (hasMad) pcols.push({key: 'mad', label: 'Mean |diff| (pp)', num: true, html: function (r) { return fmt(r.mad, 2); }, sort: function (r) { return r.mad; }});
  if (hasSh) pcols.push({key: 'shared', label: P.sharedLabel || 'Shared sites', num: true, html: function (r) { return fmt(r.shared, 0); }, sort: function (r) { return r.shared; }});
  var pt = dataTable({columns: pcols, rows: prow, pageSize: 25, csvName: 'replicate_pairs', filter: function (r) { return !within.checked || r.same; }, searchText: function (r) { return r.a + ' ' + r.b; }, toolbar: [el('label', {}, [within, ' within-group pairs only'])]});
  pt.state.sort = pcols[3]; pt.redraw(); root.appendChild(card('All sample pairs', 'Sorted worst-first. With many samples, filter to within-group pairs.', pt));
}


/* ---------- EVIDENCE INVENTORY ---------- */
var INVC = {AVAILABLE: '#009E73', DERIVED: '#56B4E9', DERIVED_FAILED: '#D55E00', MISSING_RUNNABLE: '#E69F00', MISSING_NEEDS_INPUT: '#D55E00', NOT_APPLICABLE: '#c9ced8', AVAILABLE_NOT_PARSED: '#CC79A7'};
function pageEvidence(root) {
  root.appendChild(pageHead('Evidence inventory', 'Which QC tests exist in the delivery, which this skill derived from delivered files, and which are missing, with the command or input that would fill each gap. Nothing missing is guessed.').reduce(function (f, n) { f.appendChild(n); return f; }, document.createDocumentFragment()));
  var leg = el('div', {class: 'legend', html: Object.keys(INVC).map(function (k) { return '<span class="k"><i style="background:' + INVC[k] + '"></i><b>' + k.replace(/_/g, ' ') + '</b> ' + esc(D.invMeaning[k] || '') + '</span>'; }).join('')});
  root.appendChild(card('Legend', null, leg));
  root.appendChild(tabs([{id: 'sum', label: 'By test', render: function (p) {
    var cols = [{key: 'title', label: 'QC test', sticky: true, wrap: true, html: function (t) { return '<b>' + esc(t.title) + '</b><br><small class="muted">' + esc(t.id) + '</small>'; }, sort: function (t) { return t.title; }},
      {key: 'bar', label: 'Samples by status', html: function (t) { var c = {}, n = 0; Object.keys(t.status).forEach(function (k) { c[t.status[k]] = (c[t.status[k]] || 0) + 1; n++; }); return '<div class="sbar" style="width:220px">' + Object.keys(c).map(function (k) { return '<i style="width:' + 100 * c[k] / n + '%;background:' + INVC[k] + '" title="' + c[k] + ' ' + k + '"></i>'; }).join('') + '</div><small class="muted">' + Object.keys(c).map(function (k) { return c[k] + ' ' + k.replace(/_/g, ' ').toLowerCase(); }).join(', ') + '</small>'; }, sort: function (t) { return Object.keys(t.status).filter(function (k) { return /MISSING/.test(t.status[k]); }).length; }},
      {key: 'fill', label: 'How to produce a missing test or re-run it', wrap: true, html: function (t) { return t.fill ? '<code style="font-size:11.5px;white-space:pre-wrap">' + esc(t.fill) + '</code>' : '<span class="na">available in the delivery</span>'; }}];
    p.appendChild(card('Tests', 'Sort by the number of missing samples to see the biggest evidence gaps first.', dataTable({columns: cols, rows: D.inventory.tests, pageSize: 0, csvName: 'evidence_inventory_by_test', searchText: function (t) { return t.title + ' ' + t.id + ' ' + t.fill; }})));
  }}, {id: 'mat', label: 'Samples × tests', render: function (p) {
    var cols = [{key: 'name', label: 'Sample', sticky: true, html: function (s) { return '<a href="#sample/' + encodeURIComponent(s.id) + '">' + esc(s.name) + '</a>'; }, sort: function (s) { return s.name; }}];
    D.inventory.tests.forEach(function (t) { cols.push({key: t.id, label: t.id, tip: t.title, html: function (s) { var st = t.status[s.id]; return st ? '<span class="chip' + (st === 'DERIVED' ? ' dk' : '') + '" style="background:' + INVC[st] + ';font-size:10.5px" title="' + esc(st) + '">' + st.replace(/_/g, ' ').toLowerCase() + '</span>' + (t.detail && t.detail[s.id] ? '<br><small class="muted">' + esc(t.detail[s.id]) + '</small>' : '') : ''; }, sort: function (s) { return t.status[s.id]; }}); });
    p.appendChild(card('Per-sample evidence', 'Wide table: scroll horizontally; the sample name stays in view.', dataTable({columns: cols, rows: D.samples, pageSize: 25, csvName: 'evidence_inventory_matrix', searchText: function (s) { return s.name + ' ' + s.group; }})));
  }}]));
}

/* ---------- METHODS ---------- */
function pageMethods(root) {
  root.appendChild(pageHead('Methods & thresholds', 'Every rule, limit and evidence grade the verdicts rest on. Limits differ by ' + esc(UI.lineKeyLabel || 'protocol') + ' where documented. Grade V is capped at WARN; grade I never changes a verdict.').reduce(function (f, n) { f.appendChild(n); return f; }, document.createDocumentFragment()));
  root.appendChild(card('Evidence grades', null, el('div', {html: Object.keys(D.grades).map(function (g) { return '<p style="margin:5px 0">' + gradeBadge(g) + ' ' + esc(D.grades[g]) + '</p>'; }).join('')})));
  root.appendChild(card('Verdict policy', null, el('div', {html: Object.keys(D.policy).map(function (k) { return '<p style="margin:5px 0">' + chip(k) + ' ' + esc(D.policy[k]) + '</p>'; }).join('')})));
  var gsel = el('select', {onchange: function () { rt.state.g = gsel.value; rt.redraw(); }}, [el('option', {value: '', text: 'all grades'})].concat(Object.keys(D.grades).map(function (g) { return el('option', {value: g, text: 'grade ' + g}); })));
  function lines(r) {
    var groups = {}, order = []; Object.keys(r.lines).forEach(function (p) { var l = r.lines[p], t = r.direction === 'range' ? l.low + '–' + l.high + '%' : [isNum(dv(r, l.warn)) ? 'warn ' + fmt(dv(r, l.warn)) + dsfx(r) : '', isNum(dv(r, l.fail)) ? 'fail ' + fmt(dv(r, l.fail)) + dsfx(r) : '', isNum(dv(r, l.critical)) ? 'critical ' + fmt(dv(r, l.critical)) + dsfx(r) : ''].filter(Boolean).join(', ') || 'informational'; if (!groups[t]) { groups[t] = []; order.push(t); } groups[t].push(p); });
    return order.map(function (t) { var ks = groups[t], all = ks.length === Object.keys(r.lines).length; return '<div>' + (all && order.length === 1 ? '' : '<span class="pill">' + esc(ks.join(', ')) + '</span> ') + esc(t) + '</div>'; }).join('');
  }
  var cols = [{key: 'title', label: 'Rule', sticky: true, wrap: true, html: function (r) { return '<b>' + esc(r.title) + '</b>' + (r.core ? ' <span class="pill">core</span>' : '') + '<br><small class="muted">' + esc(r.id) + ' &middot; ' + esc(r.metric) + '</small>'; }, sort: function (r) { return r.title; }}, {key: 'lines', label: 'Limits', html: lines}, {key: 'grade', label: 'Grade', html: function (r) { return gradeBadge(r.grade) + (r.lineGradeText ? ' <small class="muted">' + esc(r.lineGradeText) + '</small>' : ''); }, sort: function (r) { return r.grade; }}, {key: 'severity', label: 'Severity', html: function (r) { return esc(r.severity); }}, {key: 'applies', label: 'Applies to', html: function (r) { return r.applies ? [r.applies.protocol, r.applies.scope].filter(Boolean).map(function (a) { return esc(a.join(', ')); }).join('; ') : 'all samples'; }}, {key: 'source', label: 'Source and rationale', wrap: true, html: function (r) { return esc(r.source) + (r.remedy ? '<br><small class="muted">Decision aid: ' + esc(r.remedy) + '</small>' : ''); }}];
  var rt = dataTable({columns: cols, rows: D.rules, pageSize: 0, csvName: 'rules', filter: function (r) { return !rt || !rt.state.g || r.grade === rt.state.g || (r.lineGradeText || '').indexOf(rt.state.g) >= 0; }, searchText: function (r) { return r.title + ' ' + r.id + ' ' + r.source; }, toolbar: [el('label', {}, ['Evidence ', gsel])]});
  root.appendChild(card('Rule table', 'Wide table: scroll horizontally.', rt));
  if (D.methods && D.methods.methods) {
    var order = [], meth = D.methods; meth.methods.forEach(function (m) { (m.refs || []).forEach(function (k) { if (order.indexOf(k) < 0) order.push(k); }); });
    var body = el('div', {html: '<p class="muted">Each method is collapsed by default. The text is generic: it explains how a value is computed and how to read it, not the result of this dataset. References are numbered in order of first use.</p>' + meth.methods.map(function (m) { return '<details class="issue"><summary><b>' + esc(m.title) + '</b></summary><div class="body"><p><b>What it measures.</b> ' + esc(m.what) + '</p><p><b>How it is computed.</b> ' + esc(m.how) + '</p><p><b>Example (generic).</b> ' + esc(m.example) + '</p><p><b>Reading the value.</b> ' + esc(m.reading) + '</p><p><b>Limits.</b> ' + esc(m.limits) + '</p><p class="muted">Cited support: ' + ((m.refs || []).map(function (k) { return '[' + (order.indexOf(k) + 1) + ']'; }).join(' ') || 'none (laboratory convention)') + '</p></div></details>'; }).join('') + '<h4>Method references</h4><ol>' + order.map(function (k) { return '<li>' + esc(meth.references[k]) + '</li>'; }).join('') + '</ol>'});
    root.appendChild(card('Method details, interpretation and references', null, body));
  }
  root.appendChild(card('References', null, el('ul', {html: D.refs.map(function (r) { return '<li><b>' + esc(r.title) + '</b>' + (r.url ? ' <a href="' + esc(r.url) + '" target="_blank" rel="noopener">link</a>' : '') + '<br><small class="muted">' + esc(r.note) + '</small></li>'; }).join('')})));
  root.appendChild(card('Limitations and what was not checked', null, el('ul', {html: D.limitations.map(function (l) { return '<li>' + esc(l) + '</li>'; }).join('')})));
}

/* ---------- PROVENANCE ---------- */
function pageProvenance(root) {
  root.appendChild(pageHead('Provenance & files', 'Inputs, parameters, versions and the files written next to this report.').reduce(function (f, n) { f.appendChild(n); return f; }, document.createDocumentFragment()));
  function kv(o) { var d = el('div', {class: 'kv'}); Object.keys(o).forEach(function (k) { d.appendChild(el('div', {text: k})); d.appendChild(el('div', {text: o[k] === null ? 'none' : String(o[k])})); }); return d; }
  root.appendChild(card('Run', null, kv(D.provenance))); root.appendChild(card('Parameters', null, kv(D.params)));
  root.appendChild(card('Files next to this report', 'Relative links work when the report stays in its output folder.', el('ul', {html: D.files.map(function (f) { return '<li><a href="' + esc(f.path) + '">' + esc(f.path) + '</a> <span class="muted">' + esc(f.note) + '</span></li>'; }).join('')})));
}

/* ---------- router ---------- */
var PAGES = [];
function pageLabel(id) { return (UI.pageLabels || {})[id] || {overview: 'Overview', samples: 'Samples', sample: 'Sample evidence', library: 'Library & coverage', replicates: 'Replicates', evidence: 'Evidence inventory', methods: 'Methods & thresholds', provenance: 'Provenance & files'}[id]; }
function buildPages() {
  PAGES = [{group: 'Summary', id: 'overview', label: pageLabel('overview'), ico: '▦', render: pageOverview},
    {group: 'Samples', id: 'samples', label: pageLabel('samples'), ico: '☰', render: pageSamples, badge: D.samples.length},
    {group: 'Samples', id: 'sample', label: pageLabel('sample'), ico: '◎', render: null},
    {group: 'Quality', id: 'library', label: pageLabel('library'), ico: '▓', render: pageLibrary}];
  QCX.pages.forEach(function (p) { PAGES.push({group: 'Quality', id: p.id, label: p.label, ico: p.ico, render: p.render, badge: p.badge}); });
  PAGES.push({group: 'Quality', id: 'replicates', label: pageLabel('replicates'), ico: '≡', render: pageReplicates});
  if (D.inventory && D.inventory.tests && D.inventory.tests.length) PAGES.push({group: 'Evidence', id: 'evidence', label: pageLabel('evidence'), ico: '✓', render: pageEvidence});
  PAGES.push({group: 'Reference', id: 'methods', label: pageLabel('methods'), ico: '§', render: pageMethods}, {group: 'Reference', id: 'provenance', label: pageLabel('provenance'), ico: 'ⓘ', render: pageProvenance});
  PAGES.push({group: 'Reference', id: 'search', label: 'Search results', ico: '⌕', render: pageSearch, hidden: true});
}

function buildNav() {
  var side = $('#nav'); side.innerHTML = ''; var last = '';
  PAGES.forEach(function (p) { if (p.hidden) return; if (p.group !== last) { side.appendChild(el('div', {class: 'navgroup', text: p.group})); last = p.group; } var a = el('a', {class: 'navitem', href: '#' + p.id, 'data-id': p.id}, [el('span', {class: 'ico', text: p.ico}), p.label]); if (p.badge) a.appendChild(el('span', {class: 'badge', text: p.badge})); a.addEventListener('click', function () { $('aside.side').classList.remove('open'); }); side.appendChild(a); });
}
/* '#page/arg': arg is the sample ID for 'sample', the query for 'search', and passed to other pages as render(root, arg). A route
   started by a search result (HL.pending) keeps the search terms highlighted and reveals the section; any other route clears them. */
function route() {
  var h = location.hash.replace(/^#/, '') || 'overview', parts = h.split('/'), id = parts[0], arg = parts[1] ? decodeURIComponent(parts.slice(1).join('/')) : null, p = PAGES.filter(function (x) { return x.id === id; })[0] || PAGES[0];
  var hit = HL.pending; HL.pending = null; HL.seq++; HL.terms = hit ? hit.terms : null; HL.re = hit ? termRe(hit.terms) : null;
  document.querySelectorAll('.navitem').forEach(function (a) { a.classList.toggle('active', a.getAttribute('data-id') === p.id); });
  var main = $('#page'); main.innerHTML = ''; tip(null); window.scrollTo(0, 0);
  try { if (p.id === 'sample') pageSample(main, arg || D.samples[0].id); else p.render(main, arg); } catch (e) { main.appendChild(el('div', {class: 'callout bad'}, ['This page failed to render: ' + e.message])); if (window.console) console.error(e); }
  document.title = p.label + ' | ' + D.meta.title;
  if (hit) revealHit(hit);
}
window.addEventListener('hashchange', route);
document.addEventListener('DOMContentLoaded', function () {
  buildPages(); buildNav(); $('#hamb').addEventListener('click', function () { $('aside.side').classList.toggle('open'); });
  $('#btn-print').addEventListener('click', function () { window.print(); });
  installSearch();
  route();
});
window.QCDASH = {route: route, pages: function () { return PAGES; }, buildIndex: buildIndex, search: function (q) { return runSearch(q).hits; }, index: function () { return IDX; }};

/* ---------- report-wide search ---------- */
/* Like the search of a Sphinx site, offline and without libraries. The index is built once, on first use (focus of the search box
   or a '#search/...' link): every page (built-in pages, QCX.pages, one page per sample) is rendered into a detached element with
   IDX.on / QCX.indexing set, so tables show all rows, every tab is drawn and no image is decoded. Its text is stored by section:
   the loose text of a page or tab pane, each card (.card) and, recursively, each tab pane. A section is addressed by a path of
   steps ({t: tabset ordinal, id: tab id}, {c: card ordinal} or {l: 1} for loose text) that is valid again on the live page.
   Matching: case-insensitive substring; with several words a section must contain all of them. An exact sample name or ID puts that
   sample's page first. Opening a result routes to '#page' or '#sample/<id>', opens the tab, turns a paged table to the first
   matching row, opens a collapsed <details>, highlights every match on the page and scrolls the first match of the section into view. */
var SKIPSEL = 'svg,script,style,select,option,button,input,textarea,noscript,.toolbar,.pager,.tabs,.figtools,.tscroll-top,.scrollhint,.noindex';
var BLOCKTAG = /^(ADDRESS|ARTICLE|ASIDE|BLOCKQUOTE|BR|CAPTION|DD|DETAILS|DIV|DL|DT|FIGCAPTION|FIGURE|FOOTER|H[1-6]|HEADER|HR|IMG|LI|MAIN|NAV|OL|P|PRE|SECTION|SUMMARY|TABLE|TBODY|TD|TFOOT|TH|THEAD|TR|UL)$/;
var SEPSEL = '.scope,.chip,.pill,.status,.grade,.badge';
function frag(nodes) { return nodes.reduce(function (f, n) { f.appendChild(n); return f; }, document.createDocumentFragment()); }
/* Visible text of a node: controls, charts (SVG) and nested tab sets are skipped (and cards when skipCards); block elements and labels styled apart (chips, pills, callout scopes) are separated by a space. */
function textOf(root, skipCards) {
  var out = [];
  (function walk(n) {
    for (var c = n.firstChild; c; c = c.nextSibling) {
      if (c.nodeType === 3) out.push(c.nodeValue);
      else if (c.nodeType === 1) {
        if (c.matches(SKIPSEL) || c.classList.contains('tabset') || (skipCards && c.classList.contains('card'))) continue;
        var blk = BLOCKTAG.test(c.tagName) || c.matches(SEPSEL); if (blk) out.push(' '); walk(c); if (blk) out.push(' ');
      }
    }
  })(root);
  return out.join('').replace(/\s+/g, ' ').trim();
}
/* Outermost cards and the tab sets of one scope (page root or tab pane), in document order; panes of nested tab sets are other scopes. */
function scopeParts(scope) {
  var cards = [], sets = [];
  (function walk(n, inCard) {
    for (var c = n.firstElementChild; c; c = c.nextElementSibling) {
      if (c.namespaceURI === NS) continue;
      if (c.classList.contains('tabset')) { sets.push(c); continue; }
      var isCard = !inCard && c.classList.contains('card'); if (isCard) cards.push(c);
      walk(c, inCard || isCard);
    }
  })(scope, false);
  return {cards: cards, sets: sets};
}
function cardTitle(c) { for (var k = c.firstElementChild; k; k = k.nextElementSibling) if (/^H[2-4]$/.test(k.tagName)) return k.textContent.replace(/\s+/g, ' ').trim(); return ''; }
function indexScope(scope, path, tabsAt, task, out) {
  var parts = scopeParts(scope), loose = textOf(scope, true);
  function add(step, title, text) { out.push({page: task.id, arg: task.arg, label: task.label, order: task.order, path: path.concat([step]), tabs: tabsAt, title: title, text: text, low: text.toLowerCase()}); }
  if (loose) add({l: 1}, '', loose);
  parts.cards.forEach(function (c, i) { var t = textOf(c, false); if (t) add({c: i}, cardTitle(c) || (i === 0 ? 'Summary' : (t.length > 50 ? t.slice(0, 48) + '…' : t)), t); });
  parts.sets.forEach(function (s, j) { (s.tabDefs || []).forEach(function (d) { indexScope(s.panes[d.id], path.concat([{t: j, id: d.id}]), tabsAt.concat([d.label]), task, out); }); });
}
function indexTasks() {
  var tasks = [];
  PAGES.forEach(function (p) {
    if (p.hidden) return;
    if (p.id === 'sample') D.samples.forEach(function (s) { tasks.push({id: 'sample', arg: s.id, label: p.label + ': ' + s.name, sample: true}); });
    else if (p.render) tasks.push({id: p.id, arg: null, label: p.label, render: p.render});
  });
  tasks.forEach(function (t, i) { t.order = i; });
  return tasks;
}
function indexOne(task) {
  var root = el('div'), out = [];
  IDX.on = QCX.indexing = true;
  try { if (task.sample) pageSample(root, task.arg); else task.render(root, null); indexScope(root, [], [], task, out); }
  catch (e) { if (window.console) console.warn('search index: page "' + task.label + '" could not be rendered', e); }
  finally { IDX.on = QCX.indexing = false; }
  Array.prototype.push.apply(IDX.entries, out);
}
/* Builds the index in chunks of about 30 ms so the page stays responsive; onDone runs when it is complete (at once if it is). */
function buildIndex(onDone) {
  if (onDone) IDX.waiting.push(onDone);
  if (IDX.state === 'ready') { var w0 = IDX.waiting; IDX.waiting = []; w0.forEach(function (f) { f(); }); return; }
  if (IDX.state === 'building') return;
  var tasks = indexTasks(), i = 0; IDX.state = 'building'; IDX.total = tasks.length; IDX.done = 0; IDX.entries = [];
  (function step() {
    var t0 = Date.now();
    while (i < tasks.length && Date.now() - t0 < 30) { indexOne(tasks[i++]); IDX.done = i; }
    searchProgress();
    if (i < tasks.length) { setTimeout(step, 0); return; }
    IDX.state = 'ready'; var w = IDX.waiting; IDX.waiting = []; w.forEach(function (f) { f(); });
  })();
}
function searchTerms(q) { var out = []; String(q || '').toLowerCase().split(/\s+/).forEach(function (t) { if (t && out.indexOf(t) < 0) out.push(t); }); return out; }
function termRe(terms) { return new RegExp(terms.slice().sort(function (a, b) { return b.length - a.length; }).map(function (t) { return t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }).join('|'), 'gi'); }
/* Returns {terms, hits}: index entries (sections) that contain every term, in navigation order. Needs a query of two or more characters. */
function runSearch(q) {
  var terms = searchTerms(q), ql = terms.join(' ');
  if (ql.replace(/\s/g, '').length < 2) return {terms: terms, hits: []};
  var hits = IDX.entries.filter(function (e) { return terms.every(function (t) { return e.low.indexOf(t) >= 0; }); });
  var exact = D.samples.filter(function (s) { return String(s.id).toLowerCase() === ql || String(s.name).toLowerCase() === ql; })[0];
  if (exact) { var own = hits.filter(function (e) { return e.page === 'sample' && e.arg === exact.id; }); hits = own.concat(hits.filter(function (e) { return own.indexOf(e) < 0; })); }
  return {terms: terms, hits: hits};
}
function hlHtml(s, re) { var out = '', last = 0, m; re.lastIndex = 0; while ((m = re.exec(s))) { if (!m[0].length) { re.lastIndex++; continue; } out += esc(s.slice(last, m.index)) + '<mark>' + esc(m[0]) + '</mark>'; last = m.index + m[0].length; } return out + esc(s.slice(last)); }
/* About 200 characters of the section text around the first match, cut at spaces, matches marked. */
function snippet(text, terms, re) {
  var low = text.toLowerCase(), pos = -1;
  terms.forEach(function (t) { var p = low.indexOf(t); if (p >= 0 && (pos < 0 || p < pos)) pos = p; });
  var a = Math.max(0, pos - 70), b = Math.min(text.length, a + 200), sa = a > 0 ? text.indexOf(' ', a) : -1, sb = b < text.length ? text.lastIndexOf(' ', b) : -1;
  if (sa > 0 && sa < pos && sa - a < 20) a = sa + 1; if (sb > pos && b - sb < 20) b = sb;
  return (a > 0 ? '… ' : '') + hlHtml(text.slice(a, b), re) + (b < text.length ? ' …' : '');
}
function hitHref(e) { return '#' + e.page + (e.arg !== null && e.arg !== undefined ? '/' + encodeURIComponent(e.arg) : ''); }
function hitCrumb(e, withPage) { var c = (withPage ? [e.label] : []).concat(e.tabs); if (e.title) c.push(e.title); else if (!withPage) c.push('Page text'); return c.join(' › '); }
function hitLink(e, terms, re, withPage) {
  var a = el('a', {class: 'qitem', href: hitHref(e), html: '<span class="qcrumb">' + esc(hitCrumb(e, withPage)) + '</span><span class="qsnip">' + snippet(e.text, terms, re) + '</span>'});
  a.addEventListener('click', function (ev) { if (ev.button || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey) return; ev.preventDefault(); openHit(e, terms); });
  return a;
}
/* Route to the page of a hit; route() then reveals it. Setting the current hash fires no hashchange, so that case routes directly. */
function openHit(e, terms) {
  hidePanel(); if (QS.input) QS.input.blur();
  var pend = {path: e.path, terms: terms, q: terms.join(' ')}, h = hitHref(e); HL.pending = pend;
  if ((location.hash || '#overview') === h) route(); else { location.hash = h; setTimeout(function () { if (HL.pending === pend) route(); }, 150); }
}
function goSearchPage(q) { var h = '#search/' + encodeURIComponent(q); hidePanel(); if (location.hash === h) route(); else location.hash = h; }

/* Highlighting on the shown page: <mark class="qhl"> around every match in visible text (not in controls or charts). */
function markText(root, re) {
  var skip = SKIPSEL + ',mark.qhl,.hlbar,.qsearch', nodes = [], n, count = 0;
  var w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {acceptNode: function (x) { return x.nodeType === 1 ? (x.matches(skip) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_SKIP) : (x.nodeValue.trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP); }});
  while ((n = w.nextNode())) nodes.push(n);
  nodes.forEach(function (t) {
    var s = t.nodeValue, last = 0, m, f = null; re.lastIndex = 0;
    while ((m = re.exec(s))) { if (!m[0].length) { re.lastIndex++; continue; } f = f || document.createDocumentFragment(); if (m.index > last) f.appendChild(document.createTextNode(s.slice(last, m.index))); f.appendChild(el('mark', {class: 'qhl', text: m[0]})); last = m.index + m[0].length; count++; }
    if (f) { if (last < s.length) f.appendChild(document.createTextNode(s.slice(last))); t.parentNode.replaceChild(f, t); }
  });
  return count;
}
function unmarkText(root) { root.querySelectorAll('mark.qhl').forEach(function (m) { var p = m.parentNode; p.replaceChild(document.createTextNode(m.textContent), m); p.normalize(); }); }
function clearHighlight() { HL.terms = HL.re = null; HL.seq++; var page = $('#page'); unmarkText(page); var b = page.querySelector('.hlbar'); if (b) b.remove(); }
/* Scroll without the smooth scrolling of the stylesheet: a smooth scroll over a long page can be cut short by images that are still laying out. */
function jumpTo(node, center) { var de = document.documentElement, prev = de.style.scrollBehavior; de.style.scrollBehavior = 'auto'; try { node.scrollIntoView({block: center ? 'center' : 'start', inline: 'nearest'}); } finally { de.style.scrollBehavior = prev; } }
function revealHit(hit) {
  var page = $('#page'), seq = HL.seq, steps = hit.path.slice(), scope = page, cnt = el('span');
  page.insertBefore(el('div', {class: 'hlbar noindex'}, [el('span', {html: 'Matches for <b>' + esc(hit.q) + '</b> are highlighted'}), cnt, el('a', {href: '#search/' + encodeURIComponent(hit.q), text: 'all results'}), el('a', {href: '#', text: 'hide matches', onclick: function (ev) { ev.preventDefault(); clearHighlight(); }})]), page.firstChild);
  /* Two timer turns: the tab sets show their first tab on a zero timer and the tables then redraw once on another one. */
  function later(f) { setTimeout(function () { setTimeout(function () { if (seq === HL.seq && page.contains(scope)) f(); }, 0); }, 0); }
  function next() {
    var st = steps.shift();
    if (!st || st.l) { finish(scope, true); return; }
    var parts = scopeParts(scope);
    if (st.c !== undefined) { finish(parts.cards[st.c] || scope, !parts.cards[st.c]); return; }
    var set = parts.sets[st.t];
    if (!set || !set.panes || !set.panes[st.id]) { finish(scope, true); return; }
    set.show(st.id); scope = set.panes[st.id]; later(next);
  }
  /* A node belongs to the section: anywhere in a card; for loose text, not inside a card or tab set of the scope. */
  function owned(node, target, loose) { var c = node.parentNode.closest('.card,.tabset'); return !loose || !c || !target.contains(c); }
  function firstMark(target, loose) {
    var ms = target.querySelectorAll('mark.qhl');
    for (var i = 0; i < ms.length; i++) if (owned(ms[i], target, loose)) return ms[i];
    return ms[0] || null;
  }
  function finish(target, loose) {
    target.querySelectorAll('.dtable').forEach(function (t) { if (t.revealRow && owned(t, target, loose)) t.revealRow(hit.terms); });
    markText(page, HL.re);
    var n = page.querySelectorAll('mark.qhl').length; cnt.textContent = ' (' + n + ' on this page).';
    var y = null, go = function () {
      var m = firstMark(target, loose);
      if (m) { for (var d = m.parentElement; d; d = d.parentElement) if (d.tagName === 'DETAILS' && !d.open) d.open = true; page.querySelectorAll('mark.qhl.cur').forEach(function (x) { x.classList.remove('cur'); }); m.classList.add('cur'); jumpTo(m, true); }
      else jumpTo(target, false);
      y = window.scrollY;
    };
    go();
    /* Embedded images can still shift the layout while they decode: scroll once more unless the reader has scrolled meanwhile. */
    setTimeout(function () { if (seq === HL.seq && page.contains(target) && window.scrollY === y) go(); }, 700);
  }
  later(next);
}

/* Search box in the header with a results panel; Enter or "all results" opens the '#search/<query>' page. '/' focuses the box. */
var QS = {box: null, input: null, panel: null, items: [], active: -1, timer: null, waiting: false};
function installSearch() {
  var hdr = $('header.top'); if (!hdr) return;
  QS.input = el('input', {type: 'search', id: 'qsearch', placeholder: 'Search this report ( / )', 'aria-label': 'Search this report', autocomplete: 'off', spellcheck: 'false'});
  QS.panel = el('div', {class: 'qpanel', role: 'listbox', 'aria-label': 'Search results'}); QS.panel.hidden = true;
  QS.box = el('div', {class: 'qsearch noindex', role: 'search'}, [QS.input, QS.panel]);
  var pb = $('#btn-print'); if (pb && pb.parentNode === hdr) hdr.insertBefore(QS.box, pb); else hdr.appendChild(QS.box);
  QS.input.addEventListener('focus', function () { buildIndex(); if (QS.input.value.trim()) showPanel(); });
  QS.input.addEventListener('input', function () { clearTimeout(QS.timer); QS.timer = setTimeout(showPanel, 120); });
  QS.input.addEventListener('keydown', function (ev) {
    if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {
      if (QS.panel.hidden) { showPanel(); return; } if (!QS.items.length) return; ev.preventDefault();
      QS.active = ev.key === 'ArrowDown' ? Math.min(QS.items.length - 1, QS.active + 1) : Math.max(-1, QS.active - 1);
      QS.items.forEach(function (a, i) { a.classList.toggle('on', i === QS.active); }); if (QS.active >= 0) QS.items[QS.active].scrollIntoView({block: 'nearest'});
    } else if (ev.key === 'Enter') {
      ev.preventDefault(); var q = QS.input.value.trim();
      if (QS.active >= 0 && QS.items[QS.active]) QS.items[QS.active].click(); else if (q.replace(/\s/g, '').length >= 2) goSearchPage(q);
    } else if (ev.key === 'Escape') { if (!QS.panel.hidden) hidePanel(); else QS.input.blur(); }
  });
  document.addEventListener('mousedown', function (ev) { if (!QS.box.contains(ev.target)) hidePanel(); });
  document.addEventListener('keydown', function (ev) {
    var t = ev.target || {}; if (ev.key !== '/' || ev.ctrlKey || ev.metaKey || ev.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName || '') || t.isContentEditable) return;
    ev.preventDefault(); QS.input.focus(); QS.input.select();
  });
}
function hidePanel() { if (QS.panel) { QS.panel.hidden = true; QS.items = []; QS.active = -1; } }
function searchProgress() { var s = QS.panel && !QS.panel.hidden && QS.panel.querySelector('.qstatus.busy'); if (s) s.textContent = 'Indexing the pages of this report… ' + IDX.done + ' / ' + IDX.total; }
function countPages(hits) { var seen = {}; hits.forEach(function (e) { seen[hitHref(e)] = 1; }); return Object.keys(seen).length; }
function showPanel() {
  var q = QS.input.value.trim(); QS.panel.innerHTML = ''; QS.items = []; QS.active = -1;
  if (q.replace(/\s/g, '').length < 2) { QS.panel.hidden = true; return; }
  QS.panel.hidden = false; QS.panel.style.right = '';
  var left = QS.panel.getBoundingClientRect().left; if (left < 8) QS.panel.style.right = (left - 8) + 'px';  /* keep the panel inside a narrow window */
  if (IDX.state !== 'ready') {
    QS.panel.appendChild(el('div', {class: 'qstatus busy', text: 'Indexing the pages of this report… ' + IDX.done + ' / ' + (IDX.total || '?')}));
    if (!QS.waiting) { QS.waiting = true; buildIndex(function () { QS.waiting = false; if (!QS.panel.hidden) showPanel(); }); }
    return;
  }
  var r = runSearch(q), re = termRe(r.terms), max = 40;
  QS.panel.appendChild(el('div', {class: 'qstatus', html: r.hits.length ? '<b>' + r.hits.length + '</b> section' + (r.hits.length === 1 ? '' : 's') + ' on <b>' + countPages(r.hits) + '</b> page' + (countPages(r.hits) === 1 ? '' : 's') + '. Enter opens all results; arrows choose one.' : 'No page of this report contains <b>' + esc(q) + '</b>.'}));
  r.hits.slice(0, max).forEach(function (e) { var a = hitLink(e, r.terms, re, true); QS.items.push(a); QS.panel.appendChild(a); });
  if (r.hits.length) QS.panel.appendChild(el('a', {class: 'qall', href: '#search/' + encodeURIComponent(q), text: r.hits.length > max ? 'Show all ' + r.hits.length + ' results' : 'Show the results as a page', onclick: function (ev) { ev.preventDefault(); goSearchPage(q); }}));
}
function pageSearch(root, arg) {
  var q = (arg || '').trim();
  root.appendChild(frag(pageHead('Search results', 'Every page and section of this report that contains the search words: case-insensitive, anywhere in the text (tables in full, collapsed notes, all tabs); with several words a section must contain all of them. Click a result to open the page at that section with the matches highlighted.')));
  if (QS.input && q && QS.input.value.trim() !== q) QS.input.value = q;
  var box = el('div'); root.appendChild(box);
  if (q.replace(/\s/g, '').length < 2) { box.appendChild(card(null, null, el('div', {class: 'empty', text: 'Type at least two characters in the search box at the top (for example a sample name, a flowcell ID or a rule name) and press Enter.'}))); return; }
  box.appendChild(el('div', {class: 'empty', text: 'Indexing the pages of this report…'}));
  buildIndex(function () {
    if (!document.body.contains(box)) return; box.innerHTML = '';
    var r = runSearch(q), re = termRe(r.terms), groups = [], byKey = {};
    if (!r.hits.length) { box.appendChild(card(null, null, el('div', {class: 'empty', html: 'No page of this report contains <b>' + esc(q) + '</b>.'}))); return; }
    r.hits.forEach(function (e) { var k = hitHref(e); if (!byKey[k]) { byKey[k] = {label: e.label, href: k, hits: []}; groups.push(byKey[k]); } byKey[k].hits.push(e); });
    box.appendChild(el('p', {class: 'muted', html: '<b>' + r.hits.length + '</b> section' + (r.hits.length === 1 ? '' : 's') + ' on <b>' + groups.length + '</b> page' + (groups.length === 1 ? '' : 's') + ' contain <b>' + esc(q) + '</b>.'}));
    groups.forEach(function (g) { var list = el('div', {class: 'qres'}); g.hits.forEach(function (e) { list.appendChild(hitLink(e, r.terms, re, false)); }); box.appendChild(card(g.label + ' (' + g.hits.length + ')', null, list)); });
  });
}


/* ---------- shared chart: 100%-stacked horizontal bars, one row per sample ---------- */
/* o: rows [{s: sample, parts: [{label, v, color}]}], max (default 100), xlabel, legend [{label, color}] */
function stackedBars(o) {
  var rows = o.rows, rh = 20, LW = labW(rows.map(function (r) { return r.s.name; }), 11.5, 190), W = 690 + LW, m = {l: LW, r: 30, t: 14, b: 38}, H = m.t + m.b + rh * rows.length, svg = newSvg(W, Math.max(H, 100)), max = o.max || 100, xs = scaleLin(0, max, m.l, W - m.r);
  niceTicks(0, max, 5).forEach(function (v) { svg.appendChild(sv('line', {x1: xs(v), x2: xs(v), y1: m.t, y2: H - m.b, stroke: GR})); svg.appendChild(sv('text', {x: xs(v), y: H - m.b + 15, 'text-anchor': 'middle', 'font-size': 11, fill: AX, text: fmt(v)})); });
  svg.appendChild(sv('text', {x: (m.l + W - m.r) / 2, y: H - 6, 'text-anchor': 'middle', 'font-size': 12, fill: '#33415a', text: o.xlabel || ''}));
  rows.forEach(function (r, i) {
    var y = m.t + i * rh, acc = 0, lab = sv('text', {x: m.l - 8, y: y + 14, 'text-anchor': 'end', 'font-size': 11.5, fill: '#17202e', text: r.s.name});
    lab.style.cursor = 'pointer'; lab.addEventListener('click', function () { goSample(r.s.id); }); svg.appendChild(lab);
    r.parts.forEach(function (p) {
      if (!isNum(p.v) || p.v <= 0) return; var x0 = xs(acc), x1 = xs(Math.min(max, acc + p.v)); acc += p.v;
      var rc = sv('rect', {x: x0, y: y + 2, width: Math.max(0.5, x1 - x0), height: rh - 4, fill: p.color}); hover(rc, function () { return '<b>' + esc(r.s.name) + '</b><br>' + esc(p.label) + ': <b>' + fmt(p.v) + '</b>' + (o.unit || ''); }); rc.style.cursor = 'pointer'; rc.addEventListener('click', function () { goSample(r.s.id); }); svg.appendChild(rc);
    });
  });
  return svg;
}
function legendRow(items) { return el('div', {class: 'legend', html: items.map(function (k) { return '<span class="k"><i style="background:' + k.color + '"></i>' + esc(k.label) + '</span>'; }).join('')}); }

/* horizontal bars with reference lines. o: rows [{label, v, color, tip, onclick}], lines [{v, kind, label}], xlabel, lo, hi */
function hbars(o) {
  var rows = o.rows, rh = 22, LW = labW(rows.map(function (r) { return r.label; }), 11.5, 230), W = 650 + LW, m = {l: LW, r: 40, t: 26, b: 40}, H = m.t + m.b + rh * rows.length, svg = newSvg(W, Math.max(H, 110));
  var vals = rows.map(function (r) { return r.v; }).filter(isNum).concat((o.lines || []).map(function (l) { return l.v; })).concat([0]);
  var lo = isNum(o.lo) ? o.lo : Math.min.apply(null, vals), hi = isNum(o.hi) ? o.hi : Math.max.apply(null, vals); if (hi === lo) hi = lo + 1; var pad = (hi - lo) * 0.05; lo -= pad; hi += pad; var xs = scaleLin(lo, hi, m.l, W - m.r);
  niceTicks(lo, hi, 7).forEach(function (v) { svg.appendChild(sv('line', {x1: xs(v), x2: xs(v), y1: m.t, y2: H - m.b, stroke: GR})); svg.appendChild(sv('text', {x: xs(v), y: H - m.b + 15, 'text-anchor': 'middle', 'font-size': 11, fill: AX, text: fmt(v)})); });
  svg.appendChild(sv('line', {x1: xs(0), x2: xs(0), y1: m.t, y2: H - m.b, stroke: '#7a879c'}));
  svg.appendChild(sv('text', {x: (m.l + W - m.r) / 2, y: H - 6, 'text-anchor': 'middle', 'font-size': 12, fill: '#33415a', text: o.xlabel || ''}));
  rows.forEach(function (r, i) {
    var y = m.t + i * rh + rh / 2; if (i % 2 === 0) svg.appendChild(sv('rect', {x: 0, y: y - rh / 2, width: W, height: rh, fill: '#f8fafc'}));
    svg.appendChild(sv('text', {x: m.l - 8, y: y + 4, 'text-anchor': 'end', 'font-size': 11.5, fill: '#17202e', text: r.label}));
    if (!isNum(r.v)) { svg.appendChild(sv('text', {x: m.l + 4, y: y + 4, 'font-size': 11, fill: '#a4adbb', text: 'n/a'})); return; }
    var g = sv('g'); g.appendChild(sv('rect', {x: Math.min(xs(0), xs(r.v)), y: y - 6, width: Math.max(1, Math.abs(xs(r.v) - xs(0))), height: 12, fill: r.color, opacity: 0.85, rx: 2})); hover(g, function () { return r.tip; }); if (r.onclick) { g.style.cursor = 'pointer'; g.addEventListener('click', r.onclick); } svg.appendChild(g);
  });
  (o.lines || []).forEach(function (l) { var c = l.kind === 'fail' ? '#D55E00' : '#E69F00'; svg.appendChild(sv('line', {x1: xs(l.v), x2: xs(l.v), y1: m.t - 6, y2: H - m.b, stroke: c, 'stroke-width': 1.6, 'stroke-dasharray': '5 3'})); svg.appendChild(sv('text', {x: xs(l.v), y: m.t - 9, 'text-anchor': 'middle', 'font-size': 10, fill: l.kind === 'fail' ? '#D55E00' : '#9a6b00', text: l.label})); });
  return svg;
}

/* scatter of free points (e.g. PCA of one target). o: points [{x, y, label, color, shape, tip, onclick, hollow}], xlabel, ylabel, W, H */
function pointsChart(o) {
  var W = o.W || 760, H = o.H || 440, m = {l: 66, r: 24, t: 16, b: 50}, svg = newSvg(W, H), pts = o.points.filter(function (p) { return isNum(p.x) && isNum(p.y); });
  if (!pts.length) { svg.appendChild(sv('text', {x: W / 2, y: H / 2, 'text-anchor': 'middle', fill: '#a4adbb', text: 'No points to show.'})); return svg; }
  var xv = pts.map(function (p) { return p.x; }), yv = pts.map(function (p) { return p.y; }), x0 = Math.min.apply(null, xv), x1 = Math.max.apply(null, xv), y0 = Math.min.apply(null, yv), y1 = Math.max.apply(null, yv);
  var px = (x1 - x0) * 0.08 || 1, py = (y1 - y0) * 0.08 || 1; x0 -= px; x1 += px; y0 -= py; y1 += py;
  var xs = scaleLin(x0, x1, m.l, W - m.r), ys = scaleLin(y0, y1, H - m.b, m.t);
  axes(svg, W, H, m, xs, ys, niceTicks(x0, x1, 7), niceTicks(y0, y1, 7), o.xlabel || '', o.ylabel || '');
  pts.forEach(function (p) {
    var x = xs(p.x), y = ys(p.y), k = p.shape || 0, n;
    if (k % 3 === 0) n = sv('circle', {cx: x, cy: y, r: 6.5}); else if (k % 3 === 1) n = sv('rect', {x: x - 6, y: y - 6, width: 12, height: 12}); else n = sv('polygon', {points: [x, y - 8, x + 7, y + 6, x - 7, y + 6].join(',')});
    n.setAttribute('fill', p.hollow ? '#fff' : p.color); n.setAttribute('stroke', p.color); n.setAttribute('stroke-width', p.hollow ? 2 : 1.5); n.style.cursor = p.onclick ? 'pointer' : 'default'; n.setAttribute('opacity', 0.92);
    hover(n, function () { return p.tip; }); if (p.onclick) n.addEventListener('click', p.onclick); svg.appendChild(n);
  });
  if (pts.length <= 60) repelLabels(svg, pts.map(function (p) { return {px: xs(p.x), py: ys(p.y), text: p.label}; }), {x0: m.l, x1: W - m.r, y0: m.t, y1: H - m.b});
  return svg;
}


/* ggrepel-style point labels: each label takes the free position (around its point, then further out) that overlaps no earlier label and no marker;
   labels pushed far from their point get a leader line. items: [{px, py, text}], box: plot area. */
function spiralCands(w) {
  var out = [[9, -4], [9, 15], [-9 - w, -4], [-9 - w, 15], [-w / 2, -11], [-w / 2, 24]];
  [18, 28, 40, 54, 70, 90, 112].forEach(function (r) { for (var a = 0; a < 360; a += 30) { var rad = a * Math.PI / 180, dx = r * Math.cos(rad), dy = r * Math.sin(rad); out.push([dx >= 0 ? dx : dx - w, dy]); } });
  return out;
}
/* greedy lanes for labels along an axis: items [{x, w}] -> lane index per item so that labels in one lane do not overlap */
function laneAssign(items) {
  var order = items.map(function (_, i) { return i; }).sort(function (a, b) { return items[a].x - items[b].x; }), lanes = [], ends = [];
  order.forEach(function (i) { var left = items[i].x - items[i].w / 2, k = 0; while (k < ends.length && ends[k] > left - 4) k++; ends[k] = items[i].x + items[i].w / 2; lanes[i] = k; });
  return lanes;
}
function repelLabels(svg, items, box) {
  var placed = [], h = 13, hit = function (a, b) { return a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y; };
  var marks = items.map(function (it) { return {x: it.px - 8, y: it.py - 8, w: 16, h: 16}; });
  items.slice().sort(function (a, b) { return a.py - b.py || a.px - b.px; }).forEach(function (it) {
    var raw = it.text.replace(/^\d{5,}_/, ''), txt = raw.length > 30 ? raw.slice(0, 29) + '…' : raw, w = txt.length * 5.9 + 4, best = null, bestScore = Infinity;
    spiralCands(w).forEach(function (c) {
      var r = {x: it.px + c[0], y: it.py + c[1] - h + 2, w: w, h: h}, score = 0;
      if (r.x < box.x0) score += 1e3 + box.x0 - r.x; if (r.x + w > box.x1) score += 1e3 + r.x + w - box.x1; if (r.y < box.y0) score += 1e3 + box.y0 - r.y; if (r.y + h > box.y1) score += 1e3 + r.y + h - box.y1;
      placed.forEach(function (p) { if (hit(r, p)) score += 100; }); marks.forEach(function (mk) { if (hit(r, mk)) score += 40; });
      score += Math.hypot(c[0], c[1]) * 0.05; if (score < bestScore) { bestScore = score; best = {r: r, c: c}; }
    });
    placed.push(best.r);
    if (Math.hypot(best.c[0], best.c[1]) > 26) svg.appendChild(sv('line', {x1: it.px, y1: it.py, x2: best.c[0] < 0 ? best.r.x + w - 2 : best.r.x + 2, y2: best.r.y + h / 2, stroke: '#9aa6b8', 'stroke-width': 0.8}));
    svg.appendChild(sv('text', {x: best.r.x + 2, y: best.r.y + h - 3, 'font-size': 10.5, fill: '#33415a', stroke: '#fff', 'stroke-width': 3, 'paint-order': 'stroke', text: txt}));
  });
}

/* label of a reference line, staggered so that neighbouring limits do not overlap */
function lineLabel(svg, x, y, text, kind, anchor) {
  svg.appendChild(sv('text', {x: x, y: y, 'text-anchor': anchor || 'middle', 'font-size': 10, fill: kind === 'fail' ? '#B24500' : '#8a5d00', stroke: '#fff', 'stroke-width': 3, 'paint-order': 'stroke', text: text}));
}

/* "what the columns mean" for the sample table */
function columnGuide(cols) {
  var groups = {}, order = [];
  function add(g, label, desc) { if (!groups[g]) { groups[g] = []; order.push(g); } groups[g].push([label, desc]); }
  add('Verdict', 'Fail / Warn', 'Number of rules that failed (red) and warned (amber). This is the reason for the verdict: open the sample (click its name) to see which rules, their values, limits and evidence grades. A verdict of GOOD means no fail or warn and all core evidence present.');
  add('Design', 'Group', 'Replicate group of the sample from the reviewed sample sheet; replicate concordance is judged within a group.');
  (UI.design || []).forEach(function (d) { add('Design', d.label, d.desc || ''); });
  D.metricDefs.filter(function (m) { return !m.hideInTable && hasData(m.key); }).forEach(function (m) { add(m.cat, m.label + (m.unit ? ' (' + m.unit + ')' : ''), m.desc || 'See Methods & thresholds.'); });
  var html = order.map(function (g) { return '<h4 class="gh">' + esc(g) + '</h4><dl class="guide">' + groups[g].map(function (r) { return '<dt>' + esc(r[0]) + '</dt><dd>' + esc(r[1]) + '</dd>'; }).join('') + '</dl>'; }).join('');
  return card('What the columns mean', 'Shaded cells in the table are metrics whose rule warned (amber) or failed (orange). Columns can be hidden by group with the buttons above the table.', el('div', {html: html}));
}
