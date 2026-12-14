/* Methylation benchmark dashboard (methylation-benchmark): vanilla JS, no network, no libraries.
   Uses the shared CAB dashboard stylesheet (assets/dashboard_core.css, same markup and classes as the *-qc-evaluation
   reports). Data in window.BENCHDATA: {meta, pages: [{id, group, label, ico, lead, blocks: [...]}]}.
   Block types: callout {style, title, html}; tiles {items: [{label, value, sub, color}]}; findings {items: [html]};
   figure {stem, title, caption, png, pdf, failed}; table {title, cap, columns: [{key, label, num, d, group, sticky, wrap}], rows, csv};
   kv {title, items: [[key, value]]}; html {title, cap, html}; tabs {tabs: [{id, label, blocks}]}. */
(function () {
'use strict';
var D = window.BENCHDATA;

function $(sel, root) { return (root || document).querySelector(sel); }
function el(tag, attrs, kids) {
  var e = document.createElement(tag);
  Object.keys(attrs || {}).forEach(function (k) {
    var v = attrs[k];
    if (k === 'text') e.textContent = v; else if (k === 'html') e.innerHTML = v;
    else if (k.slice(0, 2) === 'on') e.addEventListener(k.slice(2), v); else e.setAttribute(k, v);
  });
  (kids || []).forEach(function (c) { if (c !== null && c !== undefined) e.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
  return e;
}
function esc(t) { return String(t === null || t === undefined ? '' : t).replace(/[&<>"]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; }); }
function isNum(v) { return typeof v === 'number' && isFinite(v); }
function fmtNum(v, d) {
  if (!isNum(v)) return '<span class="muted">–</span>';
  if (d === undefined || d === null) { var a = Math.abs(v); d = a === 0 ? 0 : a >= 1000 ? 0 : a >= 100 ? 1 : a >= 10 ? 2 : a >= 1 ? 3 : a >= 0.01 ? 4 : 6; }
  return v.toLocaleString(undefined, {minimumFractionDigits: d, maximumFractionDigits: d});
}
function download(name, text, mime) { var a = el('a', {href: URL.createObjectURL(new Blob([text], {type: mime || 'text/plain'})), download: name}); document.body.appendChild(a); a.click(); setTimeout(function () { a.remove(); }, 100); }
function toCSV(rows) { return rows.map(function (r) { return r.map(function (c) { c = c === null || c === undefined ? '' : String(c); return /[",\n\t]/.test(c) ? '"' + c.replace(/"/g, '""') + '"' : c; }).join(','); }).join('\n'); }
function uniq(a) { var s = {}, o = []; a.forEach(function (x) { if (!s[x]) { s[x] = 1; o.push(x); } }); return o; }
function card(title, cap, body) { var c = el('div', {class: 'card'}); if (title) c.appendChild(el('h3', {text: title})); if (cap) c.appendChild(el('p', {class: 'cap', html: cap})); if (body) c.appendChild(body); return c; }

/* tabs: same markup as the shared core */
function tabs(defs) {
  var bar = el('div', {class: 'tabs'}), panes = el('div'), btns = {}, pn = {}, done = {};
  function show(id) { defs.forEach(function (d) { btns[d.id].classList.toggle('active', d.id === id); pn[d.id].classList.toggle('active', d.id === id); }); if (!done[id]) { done[id] = 1; defs.filter(function (d) { return d.id === id; })[0].render(pn[id]); } }
  defs.forEach(function (d) { btns[d.id] = el('button', {class: 'tab', text: d.label, onclick: function () { show(d.id); }}); pn[d.id] = el('div', {class: 'tabpane'}); bar.appendChild(btns[d.id]); panes.appendChild(pn[d.id]); });
  if (window.matchMedia && window.matchMedia('print').matches) defs.forEach(function (d) { show(d.id); });
  window.addEventListener('beforeprint', function () { defs.forEach(function (d) { if (!done[d.id]) { done[d.id] = 1; d.render(pn[d.id]); } }); });
  show(defs[0].id);
  return el('div', {}, [bar, panes]);
}

/* wide table: top scrollbar, sticky leading columns, sorting, filter, paging, CSV (same classes as the shared core) */
function dataTable(cfg) {
  var cols0 = cfg.columns, state = {sort: null, desc: false, page: 0, ps: cfg.pageSize || 25, q: '', hidden: {}};
  var root = el('div'), tool = el('div', {class: 'toolbar'}), topbar = el('div', {class: 'tscroll-top'}, [el('div')]), wrap = el('div', {class: 'tscroll'}), pager = el('div', {class: 'pager'});
  var search = el('input', {type: 'search', placeholder: 'Filter rows...', oninput: function () { state.q = search.value.toLowerCase(); state.page = 0; draw(); }});
  tool.appendChild(search);
  var groups = uniq(cols0.map(function (c) { return c.group; }).filter(Boolean));
  if (groups.length > 1) {
    var seg = el('div', {class: 'seg', title: 'Show or hide column groups'});
    groups.forEach(function (g) { var b = el('button', {class: 'on', text: g, onclick: function () { state.hidden[g] = !state.hidden[g]; b.classList.toggle('on', !state.hidden[g]); draw(); }}); seg.appendChild(b); });
    tool.appendChild(el('label', {}, ['Columns ', seg]));
  }
  tool.appendChild(el('button', {class: 'btn sm', text: '◀', title: 'scroll left', onclick: function () { wrap.scrollLeft -= 360; }}));
  tool.appendChild(el('button', {class: 'btn sm', text: '▶', title: 'scroll right', onclick: function () { wrap.scrollLeft += 360; }}));
  if (cfg.csv) tool.appendChild(el('button', {class: 'btn sm', text: 'CSV', onclick: function () { download(cfg.csv + '.csv', toCSV([cols0.map(function (c) { return c.label; })].concat(filtered().map(function (r) { return cols0.map(function (c) { return r[c.key]; }); }))), 'text/csv'); }}));
  var countEl = el('span', {class: 'muted'}); tool.appendChild(countEl);
  var syncing = false;
  topbar.addEventListener('scroll', function () { if (!syncing) { syncing = true; wrap.scrollLeft = topbar.scrollLeft; syncing = false; } });
  wrap.addEventListener('scroll', function () { if (!syncing) { syncing = true; topbar.scrollLeft = wrap.scrollLeft; syncing = false; } });
  function filtered() {
    var rows = cfg.rows.filter(function (r) { return !state.q || JSON.stringify(r).toLowerCase().indexOf(state.q) >= 0; });
    if (state.sort) { var k = state.sort.key; rows = rows.slice().sort(function (a, b) { var x = a[k], y = b[k], nx = isNum(x), ny = isNum(y); var r = (nx && ny) ? x - y : (nx ? -1 : ny ? 1 : String(x === null ? '' : x).localeCompare(String(y === null ? '' : y))); return state.desc ? -r : r; }); }
    return rows;
  }
  function draw() {
    var cols = cols0.filter(function (c) { return !c.group || !state.hidden[c.group] || c.sticky; });
    var rows = filtered(), ps = state.ps === 0 ? (rows.length || 1) : state.ps, pages = Math.max(1, Math.ceil(rows.length / ps)); if (state.page >= pages) state.page = pages - 1;
    var slice = rows.slice(state.page * ps, state.page * ps + ps), t = el('table', {class: 'dt'}), thead = el('thead'), body = el('tbody');
    if (groups.length > 1) { var gr = el('tr'), i = 0; while (i < cols.length) { var g = cols[i].group || '', j = i; while (j < cols.length && (cols[j].group || '') === g) j++; gr.appendChild(el('th', {class: 'grp' + (cols[i].sticky ? ' sticky' : ''), colspan: j - i, text: g})); i = j; } thead.appendChild(gr); }
    var hr = el('tr');
    cols.forEach(function (c, idx) {
      var cls = (c.sticky ? (idx === 0 ? 'sticky' : 'sticky2') : '') + (c.wrap ? ' wrap' : '') + (state.sort === c ? ' sorted' + (state.desc ? ' desc' : '') : '');
      hr.appendChild(el('th', {class: cls.trim(), text: c.label, title: c.tip || 'Click to sort', onclick: function () { if (state.sort === c) state.desc = !state.desc; else { state.sort = c; state.desc = false; } draw(); }}));
    });
    thead.appendChild(hr);
    slice.forEach(function (r) {
      var tr = el('tr');
      cols.forEach(function (c, idx) {
        var v = r[c.key], cls = (c.num ? 'num ' : '') + (c.sticky ? (idx === 0 ? 'sticky ' : 'sticky2 ') : '') + (c.wrap ? 'wrap ' : '');
        tr.appendChild(el('td', {class: cls.trim(), html: c.num ? fmtNum(v, c.d) : (c.html ? String(v === null || v === undefined ? '' : v) : esc(v === null || v === undefined ? '' : v))}));
      });
      body.appendChild(tr);
    });
    t.appendChild(thead); t.appendChild(body); wrap.innerHTML = ''; wrap.appendChild(t);
    var ths = t.querySelectorAll('thead tr:last-child th'), acc = 0;
    for (var q = 0; q < ths.length; q++) { if (ths[q].classList.contains('sticky') || ths[q].classList.contains('sticky2')) { ths[q].style.left = acc + 'px'; t.querySelectorAll('tbody tr').forEach(function (tr0) { if (tr0.children[q]) tr0.children[q].style.left = acc + 'px'; }); acc += ths[q].offsetWidth; } }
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
  root.appendChild(tool); root.appendChild(topbar); root.appendChild(wrap); root.appendChild(pager);
  draw(); setTimeout(draw, 0);
  return root;
}

/* figure zoom: in-page overlay (no popup); click or Esc closes */
function zoom(src, label) {
  var ov = el('div', {class: 'figzoom', title: 'Click or press Esc to close'}, [el('img', {src: src, alt: label}), el('div', {class: 'figzoomcap', text: label})]);
  function close() { if (ov.parentNode) ov.parentNode.removeChild(ov); document.removeEventListener('keydown', key); }
  function key(e) { if (e.key === 'Escape') close(); }
  ov.addEventListener('click', close); document.addEventListener('keydown', key);
  document.body.appendChild(ov);
}

/* blocks */
function explainEl(html, title) {
  var d = el('details', {class: 'explain'});
  d.appendChild(el('summary', {text: title || 'How it is calculated and how to read it'}));
  d.appendChild(el('div', {class: 'prose', html: html}));
  return d;
}
/* every block may carry `explain` (HTML): a collapsed panel appended to the block's card */
function renderBlock(b, root) {
  var n = root.children.length;
  renderBlock0(b, root);
  if (b.explain && root.children.length > n) root.children[root.children.length - 1].appendChild(explainEl(b.explain, b.explainTitle));
}
function renderBlock0(b, root) {
  if (b.type === 'callout') { root.appendChild(el('div', {class: 'callout' + (b.style ? ' ' + b.style : '')}, [b.title ? el('b', {class: 'scope', text: b.title}) : null, el('span', {html: b.html})])); return; }
  if (b.type === 'tiles') {
    root.appendChild(el('div', {class: 'tiles'}, b.items.map(function (t) { var d = el('div', {class: 'tile'}, [el('b', {text: t.value}), el('span', {html: esc(t.label) + (t.sub ? '<br>' + esc(t.sub) : '')})]); if (t.color) d.style.borderTopColor = t.color; return d; })));
    return;
  }
  if (b.type === 'findings') { var ul = el('ul', {class: 'findings'}); b.items.forEach(function (f) { ul.appendChild(el('li', {html: f})); }); root.appendChild(card(b.title || 'Key findings', b.cap, ul)); return; }
  if (b.type === 'figure') {
    if (b.failed) { root.appendChild(el('div', {class: 'callout bad'}, [el('b', {class: 'scope', text: 'figure failed'}), esc(b.title) + ': ' + esc(b.caption)])); return; }
    var img = el('img', {src: 'data:image/png;base64,' + b.png, alt: b.title, class: 'benchfig', loading: 'lazy'});
    img.addEventListener('click', function () { zoom(img.src, b.stem + '. ' + b.title); });
    var links = el('div', {class: 'figtools'}, [el('a', {class: 'btn sm', href: 'figures/' + b.stem + '.pdf', text: 'PDF'}), el('a', {class: 'btn sm', href: 'figures/' + b.stem + '.png', text: 'PNG'})]);
    var c = el('div', {class: 'card', id: 'fig-' + b.stem}, [links, el('h3', {text: b.title}), el('p', {class: 'cap', html: '<b>' + esc(b.stem) + '.</b> ' + esc(b.caption)}), el('div', {class: 'figwrap'}, [img])]);
    root.appendChild(c); return;
  }
  if (b.type === 'table') { root.appendChild(card(b.title, b.cap, b.rows && b.rows.length ? dataTable(b) : el('div', {class: 'empty', text: 'No rows.'}))); return; }
  if (b.type === 'kv') { var kv = el('div', {class: 'kv'}); b.items.forEach(function (p) { kv.appendChild(el('div', {text: p[0]})); kv.appendChild(el('div', {html: p[1]})); }); root.appendChild(card(b.title, b.cap, kv)); return; }
  if (b.type === 'html') { root.appendChild(card(b.title, b.cap, el('div', {class: 'prose', html: b.html}))); return; }
  if (b.type === 'tabs') { root.appendChild(tabs(b.tabs.map(function (t) { return {id: t.id, label: t.label, render: function (p) { t.blocks.forEach(function (x) { renderBlock(x, p); }); }}; }))); return; }
}

/* router: same sidebar and hash navigation as the shared core */
function buildNav() {
  var side = $('#nav'), last = '';
  D.pages.forEach(function (p) {
    if (p.group !== last) { side.appendChild(el('div', {class: 'navgroup', text: p.group})); last = p.group; }
    var a = el('a', {class: 'navitem', href: '#' + p.id, 'data-id': p.id}, [el('span', {class: 'ico', text: p.ico || '•'}), p.label]);
    if (p.badge) a.appendChild(el('span', {class: 'badge', text: p.badge}));
    a.addEventListener('click', function () { $('aside.side').classList.remove('open'); });
    side.appendChild(a);
  });
}
function route() {
  var id = location.hash.replace(/^#/, '') || D.pages[0].id, p = D.pages.filter(function (x) { return x.id === id; })[0] || D.pages[0], main = $('#page');
  document.querySelectorAll('.navitem').forEach(function (a) { a.classList.toggle('active', a.getAttribute('data-id') === p.id); });
  main.innerHTML = ''; window.scrollTo(0, 0);
  main.appendChild(el('h2', {class: 'title', text: p.label})); main.appendChild(el('p', {class: 'lead', html: p.lead || ''}));
  try { p.blocks.forEach(function (b) { renderBlock(b, main); }); } catch (e) { main.appendChild(el('div', {class: 'callout bad'}, ['This page failed to render: ' + e.message])); if (window.console) console.error(e); }
  document.title = p.label + ' | ' + D.meta.title;
}
window.addEventListener('hashchange', route);
document.addEventListener('DOMContentLoaded', function () {
  buildNav(); $('#hamb').addEventListener('click', function () { $('aside.side').classList.toggle('open'); });
  $('#btn-print').addEventListener('click', function () { window.print(); });
  route();
});
window.BENCHDASH = {route: route};
})();
