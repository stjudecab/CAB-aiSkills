// Optional developer check of report.html in jsdom (needs node + jsdom; not part of the Python environment).
// Usage: NODE_PATH=<dir with node_modules> node check_dashboard.js report.html
// Routes through every page, opens every tab, sorts/filters/pages tables, opens and closes figure zoom.
// Exit 1 on any script error or page render failure.
const {JSDOM, VirtualConsole} = require('jsdom');
const fs = require('fs');
const file = process.argv[2];
const errors = [];
const vc = new VirtualConsole();
vc.on('jsdomError', e => /scrollTo|Not implemented: window\.print/.test(e.message || '') ? null : errors.push('jsdomError: ' + (e.detail && e.detail.message || e.message)));
vc.on('error', (...a) => errors.push('console.error: ' + a.join(' ')));
const dom = new JSDOM(fs.readFileSync(file, 'utf8'), {runScripts: 'dangerously', pretendToBeVisual: true, virtualConsole: vc, url: 'file://' + require('path').resolve(file)});
const w = dom.window, d = w.document;
w.scrollTo = () => {};
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = (n, t) => n.dispatchEvent(new w.MouseEvent(t, {bubbles: true}));
(async () => {
  await sleep(300);
  if (!w.BENCHDATA || !w.BENCHDASH) { console.log('BENCHDATA/BENCHDASH missing'); process.exit(1); }
  const routes = w.BENCHDATA.pages.map(p => p.id);
  const report = []; let zoomed = false;
  for (const r of routes) {
    w.location.hash = '#' + r; w.BENCHDASH.route(); await sleep(40);
    const main = d.getElementById('page');
    for (const t of main.querySelectorAll('.tab')) { ev(t, 'click'); await sleep(20); }
    main.querySelectorAll('table.dt th').forEach((th, i) => { if (i % 2 === 0) { ev(th, 'click'); ev(th, 'click'); } });
    main.querySelectorAll('input[type=search], input.filter').forEach(f => { f.value = 'a'; f.dispatchEvent(new w.Event('input', {bubbles: true})); f.value = ''; f.dispatchEvent(new w.Event('input', {bubbles: true})); });
    main.querySelectorAll('.pager button, button.pg').forEach(b => ev(b, 'click'));
    main.querySelectorAll('input[type=checkbox]').forEach(c => { c.checked = !c.checked; c.dispatchEvent(new w.Event('change', {bubbles: true})); });
    const img = main.querySelector('img.benchfig');
    if (img) { ev(img, 'click'); await sleep(20); const ov = d.querySelector('.figzoom'); zoomed = zoomed || !!ov; if (ov) ev(ov, 'click'); }
    await sleep(30);
    const fail = [...main.querySelectorAll('.callout.bad')].map(x => x.textContent).filter(t => /failed to render/.test(t));
    report.push({route: r, figs: main.querySelectorAll('img.benchfig').length, tables: main.querySelectorAll('table.dt').length, cards: main.querySelectorAll('.card').length, renderError: fail[0] || null});
  }
  console.log(JSON.stringify(report));
  const logo = d.querySelector('.brand svg, .brand .logo');
  console.log('nav items:', d.querySelectorAll('.navitem').length, '| logo:', !!logo, '| zoom:', zoomed, '| zoom closed:', !d.querySelector('.figzoom'), '| script errors:', errors.length);
  errors.slice(0, 8).forEach(e => console.log('  ', e.slice(0, 300)));
  process.exit(errors.length || !logo || report.some(r => r.renderError) ? 1 : 0);
})();
