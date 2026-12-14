/* peak domain module: signal concentration, per-target replicate analysis (heatmap, PCA, group table) and chromatin context. */
var SIGNAL_NOTE = 'Each IP is compared with its own control. Gini summarises how unequally the binned signal is spread (0 = even, 1 = all in one bin); the curve shows the share of all signal held by the top-ranked fraction of bins, so an enriched IP rises more steeply than its control. The readings are descriptive, not verdicts, and their bands are uncalibrated.';

QCX.libraryTabs.push({id: 'signal', label: 'Signal concentration', render: function (p) {
  var withCurve = D.samples.filter(function (s) { return D.curves[s.id]; });
  if (!withCurve.length) { p.appendChild(card('Signal concentration', null, el('div', {class: 'empty', text: 'No bigWig signal profile was computed (no bigWigs, or --skipSignal).'}))); return; }
  var off = {}, hl = null, holder = el('div'), lg = el('div'), ref = null, showCtrl = true;
  function draw() {
    holder.innerHTML = ''; lg.innerHTML = '';
    var ser = withCurve.filter(function (s) { return !off[colorKey(s)] && (showCtrl || s.role === 'sample'); }).map(function (s) { var c = D.curves[s.id]; return {id: s.id, label: s.name, color: colorOf(s), x: c.x, y: c.y, width: hl === s.id ? 3.5 : (s.role === 'sample' ? 1.8 : 1.1), tip: function () { return sampleTip(s, 'Gini ' + fmt(s.metrics.gini, 3) + (isNum(s.metrics.gini_delta) ? ' (control ' + (s.metrics.gini_delta >= 0 ? '+' : '') + fmt(s.metrics.gini_delta, 3) + ')' : '') + '<br>' + esc(s.reading || '')); }}; });
    ref = lineChart({series: ser.reverse(), xlabel: 'fraction of bins, top-ranked first (log10)', ylabel: 'share of total signal', w: 860, h: 400, ydom: [0, 1.02], onSeries: function (s) { hl = s ? s.id : null; }});
    holder.appendChild(svgBox(ref)); lg.appendChild(legend(COLORBY.mode, off, draw));
  }
  var cb = el('input', {type: 'checkbox', checked: 'checked', onchange: function () { showCtrl = cb.checked; draw(); }});
  p.appendChild(card('Signal concentration curves', SIGNAL_NOTE, el('div', {}, [el('div', {class: 'toolbar'}, [colorSelect(function () { off = {}; draw(); }), el('label', {}, [cb, ' show controls']), figTools(function () { return ref; }, 'signal_concentration')]), lg, holder]))); draw();
  var cols = [{key: 'name', label: 'Sample', sticky: true, html: function (s) { return '<a href="#sample/' + encodeURIComponent(s.id) + '"><b>' + esc(s.name) + '</b></a>'; }, sort: function (s) { return s.name; }},
    {key: 'verdict', label: 'Verdict', html: function (s) { return chip(s.verdict); }, sort: function (s) { return D.verdictOrder.indexOf(s.verdict); }},
    {key: 'role', label: 'Role', html: function (s) { return s.role === 'sample' ? 'IP' : 'control'; }}, {key: 'target', label: 'Target'},
    {key: 'gini', label: 'Gini', num: true, html: function (s) { return fmt(s.metrics.gini, 3); }, sort: function (s) { return s.metrics.gini; }},
    {key: 'delta', label: 'Gini minus control', num: true, html: function (s) { return isNum(s.metrics.gini_delta) ? (s.metrics.gini_delta >= 0 ? '+' : '') + fmt(s.metrics.gini_delta, 3) : '<span class="na">–</span>'; }, sort: function (s) { return s.metrics.gini_delta; }},
    {key: 'top1', label: 'Top 1% share', num: true, html: function (s) { return fmt(s.metrics.top1_share, 3); }, sort: function (s) { return s.metrics.top1_share; }},
    {key: 'sip', label: 'Share in own peak bins', num: true, html: function (s) { return fmt(s.metrics.sip, 3); }, sort: function (s) { return s.metrics.sip; }},
    {key: 'nz', label: 'Bins with signal', num: true, html: function (s) { return fmt(s.metrics.nonzero_fraction, 3); }, sort: function (s) { return s.metrics.nonzero_fraction; }},
    {key: 'ctrl', label: 'Control used', html: function (s) { return esc(s.control || '–'); }},
    {key: 'reading', label: 'Reading', wrap: true, html: function (s) { return esc(s.reading || ''); }}];
  p.appendChild(card('Signal profile per sample', 'Bands: concentrated when the Gini exceeds the control by ' + fmt(D.signalBands.signal_delta_concentrated) + ' or more; similar when within ' + fmt(D.signalBands.signal_delta_similar) + '. Degenerate when under ' + fmt(100 * (D.signalBands.degenerate_nonzero_fraction || 0.01)) + '% of bins carry signal.', dataTable({columns: cols, rows: withCurve, pageSize: 25, csvName: 'signal_profile', searchText: function (s) { return s.name + ' ' + s.target; }})));
}});

/* ---------- replicates: one tab per target ---------- */
function repTab(target) {
  return function (p) {
    var T = D.peakRep[target], sets = Object.keys(T.matrices), kset = sets.indexOf('genomewide') >= 0 ? 'genomewide' : sets[0], clustered = false, holder = el('div'), ref = null;
    p.appendChild(el('p', {class: 'muted', html: 'Signal compared in ' + ((D.repBins || {}).bin_size || '?') + '-bp bins over ' + (((D.repBins || {}).chromosomes || []).length) + ' chromosomes (genome fraction ' + ((D.repBins || {}).genome_fraction || '?') + ', seed ' + ((D.repBins || {}).seed || '?') + '). Bin sets: ' + Object.keys(T.nBins).map(function (k) { return k + ' ' + T.nBins[k].toLocaleString() + ' bins'; }).join(', ') + '.'}));
    T.notes.forEach(function (n) { p.appendChild(el('div', {class: 'callout warn'}, [el('b', {class: 'scope', text: 'note'}), n])); });
    var gcols = [{key: 'group', label: 'Replicate group', sticky: true, html: function (g) { return '<b>' + esc(g.group) + '</b>'; }}, {key: 'n', label: 'n', num: true},
      {key: 'verdict', label: 'Verdict', html: function (g) { return chip(g.verdict, D.groupColours); }, sort: function (g) { return g.verdict; }},
      {key: 'median', label: 'Median Spearman (primary bins)', num: true, html: function (g) { return isNum(g.median_pairwise) ? fmt(g.median_pairwise, 2) + ' <span class="muted">(' + esc(g.primaryBins) + ')</span>' : '<span class="na">–</span>'; }, sort: function (g) { return g.median_pairwise; }},
      {key: 'other', label: 'Other bin set', num: true, html: function (g) { return isNum(g.otherMedian) ? fmt(g.otherMedian, 2) + ' <span class="muted">(' + esc(g.otherBins) + ')</span>' : '<span class="na">–</span>'; }, sort: function (g) { return g.otherMedian; }},
      {key: 'outliers', label: 'Outlier replicates', wrap: true, html: function (g) { return esc(g.outliers || 'none'); }},
      {key: 'peak', label: 'Peak overlap (top peaks)', html: function (g) { return isNum(g.peakOverlap) ? fmt(g.peakOverlap, 2) + ' <span class="muted">(' + esc(g.peakBand) + ')</span>' : '<span class="na">–</span>'; }, sort: function (g) { return g.peakOverlap; }},
      {key: 'chipr', label: 'ChIP-R reproducible peaks', wrap: true, html: function (g) { return esc(g.chipr || 'n/a'); }}, {key: 'note', label: 'Notes', wrap: true, html: function (g) { return esc(g.note || ''); }}];
    p.appendChild(card('Replicate groups of ' + target, 'Replicate verdict uses the better of the genome-wide and peak-bin Spearman; a group is discordant only when the replicates disagree in both views. With two replicates the atypical one is never named. ChIP-R peaks are computed per target and condition, never pooled across them.', dataTable({columns: gcols, rows: T.groups, pageSize: 25, csvName: 'replicate_groups_' + target, searchText: function (g) { return g.group + ' ' + g.members; }})));
    var ids = T.samples, labels = ids.map(function (i) { return S[i] ? S[i].name : i; });
    function drawHm() {
      holder.innerHTML = ''; var M = T.matrices[kset]; if (!M) return; var vals = []; M.matrix.forEach(function (r, i) { r.forEach(function (v, j) { if (i !== j && isNum(v)) vals.push(v); }); });
      var order = clustered ? M.order : ids.map(function (_, i) { return i; }); if (!clustered) order = order.slice().sort(function (a, b) { var A = S[ids[a]], B = S[ids[b]]; return (A.role === 'sample' ? 0 : 1) - (B.role === 'sample' ? 0 : 1) || A.group.localeCompare(B.group) || A.name.localeCompare(B.name); });
      var vmin = Math.min.apply(null, vals) - 0.02, vmax = Math.max.apply(null, vals) + 0.004;
      ref = heatmap({labels: labels, matrix: M.matrix, order: order, vmin: Math.max(-1, vmin), vmax: Math.min(1, vmax), strip: ids.map(function (i) { return S[i] ? colorOf(S[i], COLORBY.mode === 'verdict' ? 'group' : COLORBY.mode) : '#ccc'; }), tip: function (i, j) { var a = S[ids[i]], b = S[ids[j]]; if (i === j) return '<b>' + esc(a.name) + '</b>'; return '<b>' + esc(a.name) + '</b> vs <b>' + esc(b.name) + '</b><br>Spearman ' + fmt(M.matrix[i][j], 3) + '<br>' + (a.group === b.group && a.role === 'sample' ? 'same replicate group' : 'different groups or controls'); }, onClickLabel: function (i) { if (S[ids[i]]) goSample(ids[i]); }});
      holder.appendChild(svgBox(ref));
    }
    var ssel = el('select', {onchange: function () { kset = ssel.value; drawHm(); drawPca(); }}, sets.map(function (k) { return el('option', {value: k, text: k === 'genomewide' ? 'genome-wide bins' : k === 'peak_bins' ? 'bins overlapping IP peaks' : k}); })); ssel.value = kset;
    var cb = el('input', {type: 'checkbox', onchange: function () { clustered = cb.checked; drawHm(); }});
    p.appendChild(card('Spearman correlation: ' + target, 'IP samples first, then their controls. Side strip = replicate group. Tick the box to cluster hierarchically (average linkage on 1 - Spearman; it reorders samples only). Correlations between different groups are not replicate concordance.', el('div', {}, [el('div', {class: 'toolbar'}, [el('label', {}, ['Bins ', ssel]), el('label', {}, [cb, ' cluster samples']), figTools(function () { return ref; }, 'spearman_' + target)]), holder]))); drawHm();
    var pholder = el('div'), pref = null, pcs = [0, 1];
    function drawPca() {
      pholder.innerHTML = ''; var P = T.pca[kset]; if (!P) { pholder.appendChild(el('div', {class: 'empty', text: 'No PCA for this bin set.'})); return; }
      var pts = ids.map(function (i) { var sc = P.scores[i], s = S[i]; return {x: sc[pcs[0]], y: sc[pcs[1]], label: s ? s.name : i, color: s ? colorOf(s) : '#999', shape: s && s.role !== 'sample' ? 1 : 0, hollow: s && s.role !== 'sample', tip: s ? sampleTip(s) : esc(i), onclick: s ? function () { goSample(i); } : null}; });
      pref = pointsChart({points: pts, xlabel: 'PC' + (pcs[0] + 1) + ' (' + fmt(P.explained[pcs[0]] * 100, 1) + '% of variance)', ylabel: 'PC' + (pcs[1] + 1) + ' (' + fmt(P.explained[pcs[1]] * 100, 1) + '% of variance)'}); pholder.appendChild(svgBox(pref));
    }
    var psel = el('select', {onchange: function () { pcs = psel.value === '13' ? [0, 2] : [0, 1]; drawPca(); }}, [el('option', {value: '12', text: 'PC1 vs PC2'}), el('option', {value: '13', text: 'PC1 vs PC3'})]);
    p.appendChild(card('PCA: ' + target, 'PCA of log-transformed bin signal. Controls are drawn as squares. Replicates of one group should sit together; the first axis often separates IPs from controls.', el('div', {}, [el('div', {class: 'toolbar'}, [colorSelect(function () { drawPca(); drawHm(); }), el('label', {}, ['Axes ', psel]), figTools(function () { return pref; }, 'pca_' + target)]), pholder]))); drawPca();
  };
}
QCX.replicates = function (root) {
  root.appendChild(pageHead(pageLabel('replicates'), UI.replicateLead).reduce(function (f, n) { f.appendChild(n); return f; }, document.createDocumentFragment()));
  var targets = Object.keys(D.peakRep || {});
  if (!targets.length) { root.appendChild(card('Replicates', null, el('div', {class: 'empty', text: UI.replicateEmpty}))); var sg = D.groups; if (sg.length) root.appendChild(card('Replicate groups', 'Groups of IP samples in the reviewed sample sheet.', dataTable({columns: [{key: 'group', label: 'Group', sticky: true}, {key: 'n', label: 'Samples', num: true}, {key: 'verdict', label: 'Verdict', html: function (g) { return chip(g.verdict, D.groupColours); }}, {key: 'note', label: 'Note', wrap: true}], rows: sg, pageSize: 25, csvName: 'groups'}))); return; }
  root.appendChild(tabs(targets.map(function (t) { return {id: t, label: t, render: repTab(t)}; })));
};

/* ---------- chromatin context ---------- */
if (D.context) QCX.pages.push({id: 'context', label: 'Chromatin context', ico: '◍', render: function (root) {
  root.appendChild(pageHead('Chromatin context', 'Do the peaks sit in the chromatin states expected for the target? State model: ' + D.context.state_file + ' (' + D.context.cell + '). The model must match the cell type of the samples; this is not verified.').reduce(function (f, n) { f.appendChild(n); return f; }, document.createDocumentFragment()));
  var cols = [{key: 'name', label: 'Sample', sticky: true, html: function (c) { return '<a href="#sample/' + encodeURIComponent(c.id) + '"><b>' + esc(c.name) + '</b></a>'; }, sort: function (c) { return c.name; }}, {key: 'target', label: 'Target'}, {key: 'nPeaks', label: 'Peaks', num: true, html: function (c) { return fmt(c.nPeaks, 0); }, sort: function (c) { return c.nPeaks; }},
    {key: 'status', label: 'Status', html: function (c) { return statusBadge(c.status); }, sort: function (c) { return c.status; }}, {key: 'expected', label: 'Fraction in expected states', num: true, html: function (c) { return fmt(c.expected, 2); }, sort: function (c) { return c.expected; }},
    {key: 'depleted', label: 'Fraction in depleted states', num: true, html: function (c) { return fmt(c.depleted, 2); }, sort: function (c) { return c.depleted; }}, {key: 'enrichment', label: 'Enrichment of expected states (x genome)', num: true, html: function (c) { return fmt(c.enrichment, 2); }, sort: function (c) { return c.enrichment; }},
    {key: 'detail', label: 'Detail', wrap: true, html: function (c) { return esc(c.detail); }}];
  root.appendChild(card('Peak geography per sample', 'PASS counts as enrichment evidence; WARN and FAIL are lab-heuristic findings (grade L).', dataTable({columns: cols, rows: D.context.samples, pageSize: 25, csvName: 'chromatin_context', searchText: function (c) { return c.name + ' ' + c.target + ' ' + c.status; }})));
}});
