/* Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude. CC BY-NC-SA 4.0. File: check_dashboard.js. Optional jsdom check of QC_report.html. */
// Optional developer check of QC_report.html in jsdom (needs node + jsdom; not part of the Python environment).
// Usage: NODE_PATH=<dir with node_modules> node check_dashboard.js QC_report.html
const {JSDOM, VirtualConsole} = require('jsdom');
const fs = require('fs');
const file = process.argv[2];
const errors = [];
const vc = new VirtualConsole();
vc.on('jsdomError', e => /scrollTo/.test(e.message || '') ? null : errors.push('jsdomError: ' + (e.detail && e.detail.message || e.message)));
vc.on('error', (...a) => errors.push('console.error: ' + a.join(' ')));
const dom = new JSDOM(fs.readFileSync(file, 'utf8'), {runScripts: 'dangerously', pretendToBeVisual: true, virtualConsole: vc, url: 'file://' + require('path').resolve(file)});
const w = dom.window, d = w.document;
w.scrollTo = () => {};
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = (n, t, o) => n.dispatchEvent(new w.MouseEvent(t, Object.assign({bubbles: true, clientX: 100, clientY: 100}, o || {})));
(async () => {
  await sleep(300);
  const ids = w.QCDATA.samples.map(s => s.id);
  const routes = ['overview', 'samples', 'sample/' + encodeURIComponent(ids[0]), 'sample/' + encodeURIComponent(ids[ids.length - 1]), 'library', 'controls', 'mbias', 'replicates', 'evidence', 'methods', 'provenance'];
  const report = [];
  for (const r of routes) {
    w.location.hash = '#' + r; w.QCDASH.route(); await sleep(60);
    const main = d.getElementById('page');
    // open every tab
    const tabs = main.querySelectorAll('.tab');
    for (const t of tabs) { ev(t, 'click'); await sleep(30); }
    // interact: sort tables, hover svg elements, toggle checkboxes / selects / legend items
    main.querySelectorAll('table.dt th').forEach((th, i) => { if (i % 3 === 0) ev(th, 'click'); });
    const hov = main.querySelectorAll('svg circle, svg rect[fill], svg path, svg g');
    for (let i = 0; i < hov.length; i += Math.max(1, Math.floor(hov.length / 25))) { ev(hov[i], 'mousemove'); ev(hov[i], 'mouseenter'); ev(hov[i], 'mouseleave'); }
    main.querySelectorAll('svg rect[fill="transparent"]').forEach(o => { ev(o, 'mousemove'); ev(o, 'click'); });
    main.querySelectorAll('input[type=checkbox]').forEach(c => { c.checked = !c.checked; c.dispatchEvent(new w.Event('change', {bubbles: true})); });
    main.querySelectorAll('select').forEach(s => { if (s.options.length > 1) { s.selectedIndex = s.options.length - 1; s.dispatchEvent(new w.Event('change', {bubbles: true})); } });
    main.querySelectorAll('.legend .k').forEach((k, i) => { if (i === 0) { ev(k, 'click'); } });
    main.querySelectorAll('.seg button').forEach(b => ev(b, 'click'));
    await sleep(60);
    const bad = main.querySelector('.callout.bad');
    report.push({route: r.slice(0, 30), svgs: main.querySelectorAll('svg').length, tables: main.querySelectorAll('table.dt').length, cards: main.querySelectorAll('.card').length, renderError: bad ? bad.textContent : null});
  }
  console.log(JSON.stringify(report, null, 1));
  console.log('nav items:', d.querySelectorAll('.navitem').length, '| script errors:', errors.length);
  errors.slice(0, 8).forEach(e => console.log('  ', e.slice(0, 300)));
  process.exit(errors.length || report.some(r => r.renderError) ? 1 : 0);
})();
