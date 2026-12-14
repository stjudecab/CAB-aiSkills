/* expression domain module: registers composition, strandedness, PCA, RLE and knockdown views with the shared dashboard core (QCX). */
var REGION = [['coding_pct', 'Coding', '#0072B2'], ['utr_pct', 'UTR', '#56B4E9'], ['intron_pct', 'Intronic', '#E69F00'], ['intergenic_pct', 'Intergenic', '#D55E00'], ['rrna_pct', 'Ribosomal RNA', '#CC79A7']];
var STRANDC = [['reverse_stranded_pct', 'Reverse-stranded (dUTP)', '#0072B2'], ['forward_stranded_pct', 'Forward-stranded', '#E69F00'], ['strand_unassigned_pct', 'Unassigned / ambiguous', '#c9ced8']];

function sortedSamples(by) {
  return D.samples.slice().sort(function (a, b) { return by === 'name' ? a.name.localeCompare(b.name) : by === 'verdict' ? D.verdictOrder.indexOf(a.verdict) - D.verdictOrder.indexOf(b.verdict) || a.name.localeCompare(b.name) : a.group.localeCompare(b.group) || a.name.localeCompare(b.name); });
}
function sortSelect(cb) { var s = el('select', {onchange: function () { cb(s.value); }}, [['group', 'replicate group'], ['verdict', 'verdict (worst first)'], ['name', 'name']].map(function (o) { return el('option', {value: o[0], text: o[1]}); })); return el('label', {}, ['Sort rows by ', s]); }

function stackedCard(p, title, cap, parts, extraNote) {
  var by = 'group', holder = el('div'), ref = null;
  function draw() {
    holder.innerHTML = ''; var rows = sortedSamples(by).map(function (s) { return {s: s, parts: parts.map(function (q) { return {label: q[1], v: s.metrics[q[0]], color: q[2]}; })}; });
    ref = stackedBars({rows: rows, max: 100, xlabel: '% of total', unit: '%'}); holder.appendChild(svgBox(ref));
  }
  p.appendChild(card(title, cap, el('div', {}, [el('div', {class: 'toolbar'}, [sortSelect(function (v) { by = v; draw(); }), figTools(function () { return ref; }, title.toLowerCase().replace(/[^a-z]+/g, '_'))]), legendRow(parts.map(function (q) { return {label: q[1], color: q[2]}; })), holder]))); draw();
  if (extraNote) p.appendChild(el('p', {class: 'muted', html: extraNote}));
}

QCX.libraryTabs.push({id: 'composition', label: 'Composition', render: function (p) {
  stackedCard(p, 'Genomic region of aligned bases', 'Share of aligned bases or reads by region, as reported by the pipeline (Automapper, RSeQC read_distribution, Picard or Qualimap; empty when not supplied). Ribosomal RNA warns above 15%; a high intergenic or intronic share suggests genomic DNA contamination or nascent RNA.', REGION);
  var bio = [['protein_coding_pct', 'Protein-coding genes', '#009E73'], ['mito_pct', 'Mitochondrial genes', '#D55E00']];
  D.samples.forEach(function (s) { s.metrics.other_pct = isNum(s.metrics.protein_coding_pct) && isNum(s.metrics.mito_pct) ? Math.max(0, 100 - s.metrics.protein_coding_pct - s.metrics.mito_pct) : null; });
  bio.push(['other_pct', 'Other genes', '#c9ced8']);
  stackedCard(p, 'Gene biotype of counted fragments', 'Share of counts by gene class (needs a biotype column in the count matrix). Expected values depend on poly(A) selection versus ribo-depletion, so no limit is applied to the protein-coding share.', bio);
}});

QCX.libraryTabs.push({id: 'strand', label: 'Strandedness', render: function (p) {
  stackedCard(p, 'Strand assignment', 'Fraction of reads assigned to the reverse, forward or neither orientation (pipeline-reported; RSeQC infer_experiment files replace it when supplied). A dUTP library should be mostly reverse-stranded.', STRANDC);
  var cols = [{key: 'name', label: 'Sample', sticky: true, html: function (s) { return '<a href="#sample/' + encodeURIComponent(s.id) + '"><b>' + esc(s.name) + '</b></a>'; }, sort: function (s) { return s.name; }},
    {key: 'exp', label: 'Expected (sample sheet)', html: function (s) { return esc(s.strand); }, sort: function (s) { return s.strand; }},
    {key: 'obs', label: 'Observed', html: function (s) { var ok = s.strandObs === s.strand || (s.strand === 'unstranded' && s.strandObs === 'unstranded'); return '<span class="chip' + '" style="background:' + (ok ? STC.PASS : STC.FAIL) + '">' + esc(s.strandObs) + '</span>'; }, sort: function (s) { return s.strandObs; }},
    {key: 'src', label: 'Source', html: function (s) { return esc(s.strandSource); }},
    {key: 'dom', label: 'Dominant fraction', num: true, html: function (s) { return fmt(s.metrics.strand_dominant_fraction, 3); }, sort: function (s) { return s.metrics.strand_dominant_fraction; }},
    {key: 'exp_pct', label: 'Reads in expected orientation (%)', num: true, html: function (s) { return fmt(s.metrics.expected_strand_pct, 1); }, sort: function (s) { return s.metrics.expected_strand_pct; }}];
  p.appendChild(card('Expected versus observed strandedness', 'Rows turn red when the observed orientation differs from the protocol recorded in the sample sheet.', dataTable({columns: cols, rows: D.samples, pageSize: 25, csvName: 'strandedness', searchText: function (s) { return s.name + ' ' + s.strand + ' ' + s.strandObs; }})));
}});

QCX.libraryTabs.push({id: 'detection', label: 'Gene detection', render: function (p) {
  scatter(p, 'counted_fragments', 'genes_detected_ds', 'Genes detected against library size', 'Genes with at least five reads after downsampling every sample to the same depth, against the counted fragments (count matrix input only). Samples far below their group on the vertical axis have a less complex library.');
}});

/* ---------- sample structure: PCA and RLE ---------- */
function rleChart(by, off) {
  var rows = sortedSamples(by).filter(function (s) { return !off[colorKey(s)] && s.rle && isNum(s.rle[2]); }), rh = 20, W = 880, m = {l: 190, r: 30, t: 26, b: 38}, H = m.t + m.b + rh * rows.length, svg = newSvg(W, Math.max(H, 110));
  var lo = Math.min.apply(null, rows.map(function (s) { return s.rle[0]; }).concat([-0.7])), hi = Math.max.apply(null, rows.map(function (s) { return s.rle[4]; }).concat([0.7])), xs = scaleLin(lo, hi, m.l, W - m.r);
  niceTicks(lo, hi, 8).forEach(function (v) { svg.appendChild(sv('line', {x1: xs(v), x2: xs(v), y1: m.t, y2: H - m.b, stroke: GR})); svg.appendChild(sv('text', {x: xs(v), y: H - m.b + 15, 'text-anchor': 'middle', 'font-size': 11, fill: AX, text: fmt(v)})); });
  svg.appendChild(sv('line', {x1: xs(0), x2: xs(0), y1: m.t, y2: H - m.b, stroke: '#7a879c', 'stroke-width': 1.4}));
  svg.appendChild(sv('text', {x: (m.l + W - m.r) / 2, y: H - 6, 'text-anchor': 'middle', 'font-size': 12, fill: '#33415a', text: 'relative log expression (log2 CPM minus the gene median)'}));
  limitLines('rle_median_abs').forEach(function (l) { [l.v, -l.v].forEach(function (v) { svg.appendChild(sv('line', {x1: xs(v), x2: xs(v), y1: m.t - 6, y2: H - m.b, stroke: l.kind === 'fail' ? '#D55E00' : '#E69F00', 'stroke-dasharray': '5 3', 'stroke-width': 1.4})); }); svg.appendChild(sv('text', {x: xs(l.v), y: m.t - 9, 'text-anchor': 'middle', 'font-size': 10, fill: l.kind === 'fail' ? '#D55E00' : '#9a6b00', text: l.kind.toUpperCase() + ' ±' + fmt(l.v)})); });
  rows.forEach(function (s, i) {
    var y = m.t + i * rh + rh / 2, c = colorOf(s), q = s.rle, g = sv('g'); if (i % 2 === 0) svg.appendChild(sv('rect', {x: 0, y: y - rh / 2, width: W, height: rh, fill: '#f8fafc'}));
    var lab = sv('text', {x: m.l - 8, y: y + 4, 'text-anchor': 'end', 'font-size': 11.5, fill: '#17202e', text: s.name.length > 26 ? s.name.slice(0, 25) + '…' : s.name}); lab.style.cursor = 'pointer'; lab.addEventListener('click', function () { goSample(s.id); }); svg.appendChild(lab);
    g.appendChild(sv('line', {x1: xs(q[0]), x2: xs(q[4]), y1: y, y2: y, stroke: c, 'stroke-width': 1.4})); g.appendChild(sv('rect', {x: xs(q[1]), y: y - 6, width: Math.max(1, xs(q[3]) - xs(q[1])), height: 12, fill: c, opacity: 0.75, stroke: c})); g.appendChild(sv('line', {x1: xs(q[2]), x2: xs(q[2]), y1: y - 7, y2: y + 7, stroke: '#17202e', 'stroke-width': 2.2}));
    hover(g, function () { return sampleTip(s, 'RLE 5/25/50/75/95th percentile: <b>' + q.map(function (x) { return fmt(x, 3); }).join(' / ') + '</b>'); }); g.style.cursor = 'pointer'; g.addEventListener('click', function () { goSample(s.id); }); svg.appendChild(g);
  });
  return svg;
}
function rleTab(p) {
  var by = 'group', off = {}, holder = el('div'), lg = el('div'), ref = null;
  function draw() { holder.innerHTML = ''; ref = rleChart(by, off); holder.appendChild(svgBox(ref)); lg.innerHTML = ''; lg.appendChild(legend(COLORBY.mode, off, draw)); }
  p.appendChild(card('Relative log expression', 'Per sample: box = interquartile range, whiskers = 5th to 95th percentile, black tick = median of the deviation from the gene median. After normalisation the median should sit near 0; dashed lines mark the WARN and FAIL limits for the absolute median.', el('div', {}, [el('div', {class: 'toolbar'}, [sortSelect(function (v) { by = v; draw(); }), colorSelect(function () { off = {}; draw(); }), figTools(function () { return ref; }, 'rle')]), lg, holder]))); draw();
}
QCX.pages.push({id: 'structure', label: 'Sample structure', ico: '◈', render: function (root) {
  root.appendChild(pageHead('Sample structure', 'Do the samples cluster by biology or by batch? PCA of the 500 most variable genes (log2 CPM) and relative log expression. Samples of one replicate group should sit together.').reduce(function (f, n) { f.appendChild(n); return f; }, document.createDocumentFragment()));
  var pc = D.pcaPct || [];
  function pcaTab(a, b) { return function (p) { scatter(p, a, b, 'PCA: ' + a + ' against ' + b, 'Each point is a sample (colour by verdict, group or treatment with the selector). A thick separation between replicates of one group is a prompt to inspect that sample; PCA axes are not interpretable on their own.'); }; }
  var tabsDef = [{id: 'pca12', label: 'PC1 vs PC2', render: pcaTab('PC1', 'PC2')}];
  if (pc.length > 2) tabsDef.push({id: 'pca13', label: 'PC1 vs PC3', render: pcaTab('PC1', 'PC3')});
  tabsDef.push({id: 'rle', label: 'Relative log expression', render: rleTab});
  root.appendChild(tabs(tabsDef));
}});

/* ---------- knockdown ---------- */
if (D.knockdown && D.knockdown.length) QCX.pages.push({id: 'knockdown', label: 'Knockdown check', ico: '⬇', render: function (root) {
  root.appendChild(pageHead('Knockdown check', 'Log2 fold change of each target gene in knockdown samples against control samples of the same treatment (log2 CPM). Knockdown is expected below the WARN line; one knockdown replicate can never pass.').reduce(function (f, n) { f.appendChild(n); return f; }, document.createDocumentFragment()));
  var KC = {PASS: STC.PASS, WARN: STC.WARN, FAIL: STC.FAIL, INCONCLUSIVE: '#8a94a3'}, rule = RULE.knockdown, ln = rule ? rule.lines[Object.keys(rule.lines)[0]] : {};
  var rows = D.knockdown.map(function (k) { return {label: k.target + ' (' + k.gene + ', ' + k.treatment + ')', v: k.log2fc, color: KC[k.status] || '#8a94a3', tip: '<b>' + esc(k.target) + '</b> ' + esc(k.gene) + ' &middot; ' + esc(k.treatment) + '<br>log2FC <b>' + fmt(k.log2fc, 2) + '</b> &middot; ' + k.nKd + ' knockdown vs ' + k.nCtrl + ' control<br>' + esc(k.status) + ': ' + esc(k.message)}; });
  var lines = []; if (isNum(ln.warn)) lines.push({v: ln.warn, kind: 'warn', label: 'WARN ' + ln.warn}); if (isNum(ln.fail)) lines.push({v: ln.fail, kind: 'fail', label: 'FAIL ' + ln.fail});
  var svg = hbars({rows: rows, lines: lines, xlabel: 'target-gene log2 fold change (knockdown vs control)'});
  root.appendChild(card('Target-gene log2 fold change', 'One bar per target and treatment, coloured by status.', el('div', {}, [el('div', {class: 'toolbar'}, [figTools(function () { return svg; }, 'knockdown')]), legendRow([['PASS', STC.PASS], ['WARN', STC.WARN], ['FAIL', STC.FAIL], ['INCONCLUSIVE', '#8a94a3']].map(function (q) { return {label: q[0], color: q[1]}; })), svgBox(svg)])));
  var cols = [{key: 'target', label: 'Target', sticky: true, html: function (k) { return '<b>' + esc(k.target) + '</b>'; }}, {key: 'gene', label: 'Gene'}, {key: 'treatment', label: 'Treatment'}, {key: 'log2fc', label: 'log2FC', num: true, html: function (k) { return fmt(k.log2fc, 2); }, sort: function (k) { return k.log2fc; }}, {key: 'nKd', label: 'n knockdown', num: true}, {key: 'nCtrl', label: 'n control', num: true}, {key: 'status', label: 'Status', html: function (k) { return statusBadge(k.status); }, sort: function (k) { return k.status; }}, {key: 'message', label: 'Message', wrap: true, html: function (k) { return esc(k.message); }}];
  root.appendChild(card('Knockdown table', 'The limit is a lab-style default (grade L): the expected depth depends on the siRNA and timepoint.', dataTable({columns: cols, rows: D.knockdown, pageSize: 25, csvName: 'knockdown', searchText: function (k) { return k.target + ' ' + k.gene + ' ' + k.treatment; }})));
}});
