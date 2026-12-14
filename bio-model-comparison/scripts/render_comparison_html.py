#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: render_comparison_html.py
# Description:
# Render a BRIEF-mode model-comparison JSON into a print-ready HTML report.
# The Knowledge Boundary framework applied here is the work of Cai T, Kleist A,
# Patel J, Malinverni D, Taylor AK, Sharan M, Umeton R and Babu MM (arXiv:2611.17015);
# this file only packages it as a renderer and does not claim the framework.
#########################################################################
"""Render a structured model-comparison briefing (JSON) into a self-contained,
print-ready HTML report (A4, Georgia body, magenta headings).

The report applies the Knowledge Boundary framework of Cai et al. (2026),
"AI for Biologists: The Knowledge Boundaries of Foundation Models in the Age of
Agentic Systems", arXiv:2611.17015. Every report carries the framework citation
in its header, in the closing Source box and in an attribution footer.

Standard library only; Python >= 3.8.

Usage:
  render_comparison_html.py --input briefing.json --output report.html
  render_comparison_html.py --input briefing.json --checkOnly
  render_comparison_html.py --input briefing.json --output <RUN_DIR>/outputs/report.html --outputDir <RUN_DIR>
"""
import argparse
import html
import json
import logging
import os
import sys
from datetime import date
from pathlib import Path

SKILL_NAME = "bio-model-comparison"
LOGGER = logging.getLogger(SKILL_NAME)

NR = "not reported"
ELEMENTS = [
    ("data", "① Data", "what goes in, and in what form"),
    ("architecture", "② Architecture", "how information is processed"),
    ("training", "③ Training scheme", "what the model is rewarded for"),
    ("evaluation", "④ Evaluation scheme", "how the model is judged"),
    ("post_analysis", "⑤ Post-analysis", "how the model is used and read"),
]
LENS = [
    ("vocabulary", "Vocabulary"),
    ("grammar", "Grammar"),
    ("corpus", "Corpus"),
    ("embedding", "Embedding"),
]
LAYERS = [
    ("never_observed", "Never observed"),
    ("hard_to_learn", "Hard to learn"),
    ("hidden_by_evaluation", "Hidden or exaggerated by evaluation"),
    ("present_but_inaccessible", "Present but inaccessible"),
]
BOUNDARY = [
    ("training_data", "Training data (species, assays, conditions)"),
    ("context_tokenization", "Context length and tokenization"),
    ("training_goal", "Training goal"),
    ("benchmarks_baselines", "Benchmarks and baselines used"),
    ("how_results_obtained", "How results were obtained (zero-shot / probing / fine-tuning)"),
    ("failure_modes", "Known failure modes"),
]
SOURCE_HTML = (
    "<p><strong>How to cite the framework:</strong> Cai, T., Kleist, A., Patel, J., "
    "Malinverni, D., Taylor, A. K., Sharan, M., Umeton, R., &amp; Babu, M. M. (2026). "
    "AI for Biologists: The Knowledge Boundaries of Foundation Models in the Age of "
    "Agentic Systems. arXiv:2611.17015. https://doi.org/10.48550/arXiv.2611.17015</p>"
    "<p><strong>Preprint:</strong> <a href=\"https://arxiv.org/abs/2611.17015\">"
    "https://arxiv.org/abs/2611.17015</a></p>"
    "<p><strong>Interactive resource website:</strong> "
    "<a href=\"https://mb-group.github.io/ai4bio_review_resource/scrollytelling_standalone.html\">"
    "https://mb-group.github.io/ai4bio_review_resource/scrollytelling_standalone.html</a></p>"
)

# Short framework credit shown under the report title and in the footer.
FRAMEWORK_SHORT = ("Framework: Cai T, et al. AI for Biologists: The Knowledge Boundaries of "
                   "Foundation Models in the Age of Agentic Systems. arXiv:2611.17015 (2026).")
FRAMEWORK_URL = "https://arxiv.org/abs/2611.17015"
ATTRIBUTION_FOOTER_HTML = (
    "<footer class='attribution'><p><strong>Framework:</strong> Cai T, Kleist A, Patel J, Malinverni D, "
    "Taylor AK, Sharan M, Umeton R, Babu MM. AI for Biologists: The Knowledge Boundaries of Foundation "
    "Models in the Age of Agentic Systems. arXiv:2611.17015 (2026). "
    "<a href='https://arxiv.org/abs/2611.17015'>https://arxiv.org/abs/2611.17015</a>. "
    "The Knowledge Boundary framework, its design elements, boundary layers and briefing rules are the "
    "work of these authors.</p>"
    "<p>Report generated with the CAB-aiSkills <code>bio-model-comparison</code> skill "
    "(skill packaging and renderer scripts: Wojciech Rosikiewicz; CC BY-NC-SA 4.0). The skill author "
    "does not claim the framework.</p></footer>"
)


def frameworkMetaHtml():
    """Return the one-line framework credit shown under the report title.

    Returns:
        str: HTML paragraph citing Cai et al. (2026) with a link to the preprint.
    """
    return "<p class='meta fw-credit'>%s <a href='%s'>%s</a></p>" % (
        html.escape(FRAMEWORK_SHORT), FRAMEWORK_URL, FRAMEWORK_URL)


CSS = """
@page { size: A4; margin: 16mm 15mm; }
:root { --mag:#A3266F; --ink:#13222A; --grey:#F2F5F4; --pink:#F6E3EE; --line:#d9dfdd; }
* { box-sizing: border-box; }
body { font-family: Georgia, 'Times New Roman', serif; font-size: 14px; line-height: 1.5;
       color: var(--ink); max-width: 960px; margin: 0 auto; padding: 24px 28px; }
h1,h2,h3,h4,th,.kicker,.badge,.small { font-family: Helvetica, Arial, sans-serif; }
.kicker { color: var(--mag); font-size: 11px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; }
h1 { font-size: 28px; line-height: 1.2; margin: 6px 0 4px; }
.sub { color: #5b6b73; font-style: italic; margin: 0 0 14px; }
h2 { color: var(--mag); font-size: 19px; border-top: 2px solid var(--mag); padding-top: 12px; margin: 34px 0 10px; }
h3 { color: var(--ink); font-size: 15px; border-bottom: 1px solid var(--line); padding-bottom: 3px; margin: 22px 0 8px; }
h4 { font-size: 13px; margin: 12px 0 4px; }
table { border-collapse: collapse; width: 100%; margin: 10px 0 14px; font-size: 12.5px; }
th { background: var(--ink); color: #fff; text-align: left; padding: 7px 9px; font-size: 12px; vertical-align: bottom; }
td { padding: 7px 9px; border: 1px solid var(--line); vertical-align: top; }
tbody tr:nth-child(even) td { background: var(--grey); }
td.rowh { font-family: Helvetica, Arial, sans-serif; font-weight: 700; white-space: nowrap; }
.tldr { background: var(--pink); border-left: 6px solid var(--mag); padding: 12px 18px; margin: 14px 0 6px; border-radius: 2px; }
.tldr h2 { border: 0; margin: 0 0 6px; padding: 0; }
.tldr ul { margin: 6px 0; padding-left: 20px; }
.bottom { font-weight: 700; margin: 8px 0 0; }
.meta { font-family: Helvetica, Arial, sans-serif; font-size: 12px; color: #5b6b73; }
.badge { display: inline-block; font-size: 10.5px; font-weight: 700; padding: 1px 7px; border-radius: 9px;
         margin-right: 6px; color:#fff; background: var(--ink); letter-spacing:.02em; }
.badge.auth { background: #2f6f8f; } .badge.indep { background: #8a5a00; } .badge.fw { background: var(--mag); }
.nr { color: #8a6d00; font-style: italic; }
.src { background: var(--pink); border-left: 6px solid var(--mag); padding: 4px 18px 6px; margin-top: 12px; }
.src h2 { border: 0; padding: 0; margin: 10px 0 4px; }
.model { page-break-before: always; }
ul.tight { margin: 4px 0 8px; padding-left: 20px; }
.small { font-size: 11px; color: #5b6b73; }
.warn { background:#fff6d6; border:1px solid #e3c85a; padding:6px 10px; font-family: Helvetica, Arial, sans-serif; font-size: 12px; }
footer.attribution { margin-top: 18px; border-top: 1px solid var(--line); padding-top: 8px;
                     font-family: Helvetica, Arial, sans-serif; font-size: 11px; color: #5b6b73; }
@media print { body { padding: 0; max-width: none; font-size: 12.5pt; } a { color: inherit; text-decoration: none; } }
"""


class Ctx:
    """Collect fields rendered as "not reported" while escaping report text."""

    def __init__(self):
        self.missing = []

    def txt(self, value, where):
        """Escape text; render the literal 'not reported' marker for blanks."""
        if value is None or (isinstance(value, str) and not value.strip()):
            self.missing.append(where)
            return '<span class="nr">%s</span>' % NR
        if isinstance(value, str) and value.strip().lower() == NR:
            self.missing.append(where)
            return '<span class="nr">%s</span>' % NR
        return html.escape(str(value)).replace("\n", "<br>")

    def items(self, values, where, badge=None, empty=None):
        """Render a list as a tight bullet list, or a 'not reported' / empty message."""
        if not values:
            if empty:
                return "<p>%s</p>" % html.escape(empty)
            self.missing.append(where)
            return '<p><span class="nr">%s</span></p>' % NR
        b = ""
        if badge:
            cls, label = badge
            b = '<span class="badge %s">%s</span>' % (cls, html.escape(label))
        return '<ul class="tight">%s</ul>' % "".join(
            "<li>%s%s</li>" % (b, html.escape(str(v))) for v in values)


def table(headers, rows, rowh=True):
    """Return an HTML table; the first column is a row header when ``rowh`` is true."""
    out = ["<table><thead><tr>"]
    out += ["<th>%s</th>" % h for h in headers]
    out.append("</tr></thead><tbody>")
    for r in rows:
        out.append("<tr>")
        for i, c in enumerate(r):
            cls = ' class="rowh"' if (i == 0 and rowh) else ""
            out.append("<td%s>%s</td>" % (cls, c))
        out.append("</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def validate(doc):
    """Validate a briefing document.

    Args:
        doc (dict): Parsed briefing JSON (schema in references/briefing-schema.md).

    Returns:
        list: Error messages; empty when the document is valid.
    """
    errs = []
    if not isinstance(doc, dict):
        return ["top level must be an object"]
    for k in ("title", "tldr", "models"):
        if k not in doc:
            errs.append("missing required key: %s" % k)
    t = doc.get("tldr") or {}
    if not isinstance(t, dict) or not t.get("bullets") or not t.get("bottom_line"):
        errs.append("tldr needs non-empty 'bullets' and 'bottom_line'")
    elif len(t["bullets"]) > 6:
        errs.append("tldr.bullets should be short (max 6)")
    models = doc.get("models")
    if not isinstance(models, list) or not models:
        errs.append("models must be a non-empty list")
        return errs
    names = set()
    for i, m in enumerate(models):
        n = m.get("name")
        if not n:
            errs.append("models[%d] missing name" % i)
        elif n in names:
            errs.append("duplicate model name: %s" % n)
        names.add(n)
        for k in ("one_breath", "address", "design", "evidence", "verdict"):
            if k not in m:
                errs.append("models[%d] (%s) missing %s" % (i, n, k))
    return errs


def render(doc):
    """Render a validated briefing document.

    Args:
        doc (dict): Briefing JSON that passed :func:`validate`.

    Returns:
        tuple: (HTML string, sorted list of fields marked "not reported").
    """
    c = Ctx()
    esc = html.escape
    models = doc["models"]
    names = [m["name"] for m in models]
    multi = len(models) > 1
    today = doc.get("date") or date.today().isoformat()
    p = []
    p.append("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
             "<meta name='viewport' content='width=device-width, initial-scale=1'>"
             "<title>%s</title><style>%s</style></head><body>" % (esc(doc["title"]), CSS))
    p.append("<div class='kicker'>Model briefing &middot; knowledge-boundary framework</div>")
    p.append("<h1>%s</h1>" % esc(doc["title"]))
    p.append("<p class='sub'>%s</p>" % esc(doc.get("subtitle", "Where each model can be trusted, and where that trust runs out")))
    p.append("<p class='meta'>Date: %s &middot; Models briefed: %s</p>" % (esc(today), esc(", ".join(names))))
    p.append(frameworkMetaHtml())

    # ---- TL;DR (always first) ----
    t = doc["tldr"]
    p.append("<div class='tldr'><h2>TL;DR</h2><ul>%s</ul><p class='bottom'>%s</p></div>" % (
        "".join("<li>%s</li>" % esc(b) for b in t["bullets"]), esc(t["bottom_line"])))

    # ---- Sources briefed ----
    p.append("<h2>What was briefed</h2>")
    rows = []
    for m in models:
        rows.append([esc(m["name"]), c.txt(m.get("paper"), m["name"] + ": paper"),
                     c.txt(m.get("kind"), m["name"] + ": kind")])
    p.append(table(["Model", "Paper / source read", "Type"], rows))
    if doc.get("scope_note"):
        p.append("<p class='small'>%s</p>" % esc(doc["scope_note"]))

    # ---- Landscape ----
    p.append("<h2>1. Where each model sits on the landscape</h2>")
    p.append("<p>Address = <em>[input type] in &rarr; [output type] out</em>. "
             "A model cannot be asked about neighbouring places it does not cover.</p>")
    rows = []
    for m in models:
        a = m.get("address", {})
        rows.append([esc(m["name"]),
                     c.txt(a.get("input"), m["name"] + ": address.input") + " in &rarr; " +
                     c.txt(a.get("output"), m["name"] + ": address.output") + " out",
                     c.txt(a.get("role"), m["name"] + ": address.role"),
                     c.txt(a.get("not_covered"), m["name"] + ": address.not_covered")])
    p.append(table(["Model", "Address", "Used mostly as", "Neighbour it does NOT cover"], rows))
    if doc.get("comparison", {}).get("landscape_note"):
        p.append("<p>%s</p>" % c.txt(doc["comparison"]["landscape_note"], "landscape_note"))

    # ---- Design elements matrix ----
    if multi:
        p.append("<h2>2. Side-by-side: the five design elements</h2>")
        p.append("<p>Each design choice sets part of the knowledge boundary. "
                 "Rows are the five elements; columns are the models.</p>")
        rows = []
        for key, label, sub in ELEMENTS:
            cells = [esc(label) + "<br><span class='small'>" + esc(sub) + "</span>"]
            for m in models:
                d = (m.get("design") or {}).get(key) or {}
                cells.append(c.txt(d.get("text"), "%s: design.%s" % (m["name"], key)))
            rows.append(cells)
        p.append(table(["Design element"] + [esc(n) for n in names], rows))
        p.append("<h3>What each choice buys, and what it costs</h3>")
        rows = []
        for key, label, sub in ELEMENTS:
            cells = [esc(label)]
            for m in models:
                d = (m.get("design") or {}).get(key) or {}
                buys = d.get("buys"); limits = d.get("limits")
                cells.append("<strong>Buys:</strong> %s<br><strong>Check:</strong> %s" % (
                    c.txt(buys, "%s: design.%s.buys" % (m["name"], key)),
                    c.txt(limits, "%s: design.%s.limits" % (m["name"], key))))
            rows.append(cells)
        p.append(table(["Design element"] + [esc(n) for n in names], rows))
        p.append("<h3>Most important innovation and limit</h3>")
        rows = [[esc(m["name"]), c.txt(m.get("innovation"), m["name"] + ": innovation"),
                 c.txt(m.get("limit"), m["name"] + ": limit")] for m in models]
        p.append(table(["Model", "Single most important innovation", "Single most important limit"], rows))
        for i, tk in enumerate((doc.get("comparison") or {}).get("takeaways", [])):
            if i == 0:
                p.append("<h3>Cross-model takeaways</h3><ul class='tight'>")
            p.append("<li>%s</li>" % esc(tk))
            if i == len(doc["comparison"]["takeaways"]) - 1:
                p.append("</ul>")

    # ---- Evidence & boundary ----
    n = 3 if multi else 2
    p.append("<h2>%d. What the evidence says</h2>" % n)
    p.append("<p class='small'>Three kinds of statement are kept apart: "
             "<span class='badge auth'>The authors report</span> developer claims; "
             "<span class='badge indep'>Independent evaluations found</span> third-party tests; "
             "<span class='badge fw'>The framework suggests</span> inference by the briefer.</p>")
    rows = []
    for m in models:
        ev = m.get("evidence") or {}
        ind = ev.get("independent")
        rows.append([esc(m["name"]),
                     c.items(ev.get("authors_report"), m["name"] + ": evidence.authors_report", ("auth", "Authors report")),
                     c.items(ind, m["name"] + ": evidence.independent", ("indep", "Independent"),
                             empty="I did not find independent evaluations.")])
    p.append(table(["Model", "Authors report", "Independent evaluations found"], rows))
    p.append("<h3>Limits sorted into the four layers of a boundary</h3>")
    rows = []
    for key, label in LAYERS:
        cells = [esc(label)]
        for m in models:
            lay = ((m.get("evidence") or {}).get("layers") or {}).get(key)
            cells.append(c.items(lay, "%s: evidence.layers.%s" % (m["name"], key),
                                 ("fw", "Framework suggests")) if lay else
                         "<span class='nr'>none identified / %s</span>" % NR)
        rows.append(cells)
    p.append(table(["Layer"] + [esc(x) for x in names], rows))
    p.append("<p class='small'>Keep four things separate and never infer one from another: "
             "benchmark performance, confidence scores, transferable embeddings, and "
             "reliability in actual application.</p>")

    # ---- Verdict ----
    n += 1
    p.append("<h2>%d. Practical verdict</h2>" % n)
    rows = []
    for m in models:
        v = m.get("verdict") or {}
        rows.append([esc(m["name"]),
                     c.items(v.get("reasonable"), m["name"] + ": verdict.reasonable"),
                     c.items(v.get("caution"), m["name"] + ": verdict.caution"),
                     c.items(v.get("sanity_checks"), m["name"] + ": verdict.sanity_checks")])
    p.append(table(["Model", "Reasonable uses", "Use with caution", "Cheap sanity checks"], rows))
    ww = (doc.get("comparison") or {}).get("which_when")
    if multi and ww:
        p.append("<h3>Which model for which job</h3>")
        p.append(table(["Task", "Best fit", "Why"],
                       [[esc(x.get("task", "")), esc(x.get("best_fit", "")), esc(x.get("why", ""))] for x in ww]))
    shared = (doc.get("comparison") or {}).get("shared_limits")
    if shared:
        p.append("<h3>Limits shared by all models compared</h3>" + c.items(shared, "shared_limits", ("fw", "Framework suggests")))

    # ---- Per-model detail ----
    n += 1
    p.append("<h2>%d. Per-model briefings</h2>" % n)
    for m in models:
        p.append("<div class='model'><h3 style='font-size:18px;color:#A3266F'>%s</h3>" % esc(m["name"]))
        p.append("<h4>A. In one breath</h4><p>%s</p>" % c.txt(m.get("one_breath"), m["name"] + ": one_breath"))
        p.append("<h4>B. How it reads and knows (language lens)</h4>")
        rows = []
        lens = m.get("language_lens") or {}
        for key, label in LENS:
            d = lens.get(key) or {}
            rows.append([label, c.txt(d.get("text"), "%s: language_lens.%s" % (m["name"], key)),
                         c.txt(d.get("means"), "%s: language_lens.%s.means" % (m["name"], key))])
        p.append(table(["Idea", "In this model", "What this means for the user"], rows))
        p.append("<h4>C. Boundary statement</h4>")
        bs = (m.get("verdict") or {}).get("boundary_statement") or {}
        p.append(table(["Item", "Statement"], [[esc(lbl), c.txt(bs.get(k), "%s: boundary.%s" % (m["name"], k))]
                                               for k, lbl in BOUNDARY]))
        if not multi:
            p.append("<h4>D. The five design elements</h4>")
            rows = []
            for key, label, sub in ELEMENTS:
                d = (m.get("design") or {}).get(key) or {}
                rows.append([esc(label), c.txt(d.get("text"), "%s: design.%s" % (m["name"], key)),
                             c.txt(d.get("buys"), "%s: design.%s.buys" % (m["name"], key)),
                             c.txt(d.get("limits"), "%s: design.%s.limits" % (m["name"], key))])
            p.append(table(["Element", "This model", "What it buys", "What it costs / limit to check"], rows))
        p.append("</div>")

    # ---- Next steps ----
    if doc.get("next_steps"):
        p.append("<h2>Next steps</h2><ul class='tight'>%s</ul>" %
                 "".join("<li>%s</li>" % esc(s) for s in doc["next_steps"]))

    # ---- Sources consulted ----
    if doc.get("sources_consulted"):
        p.append("<h2>Sources consulted for this briefing</h2>")
        lab = {"authors": "Authors", "independent": "Independent", "framework": "Framework"}
        rows = []
        for s in doc["sources_consulted"]:
            u = s.get("url", "")
            link = "<a href='%s'>%s</a>" % (esc(u, quote=True), esc(u)) if u.startswith("http") else esc(u)
            rows.append([esc(lab.get(s.get("kind"), s.get("kind", ""))), esc(s.get("label", "")), link])
        p.append(table(["Kind", "Source", "Link"], rows, rowh=False))

    if c.missing:
        uniq = sorted(set(c.missing))
        p.append("<p class='warn'><strong>%d field(s) marked &ldquo;not reported&rdquo;</strong> "
                 "(missing information is itself boundary information): %s</p>" % (
                     len(uniq), esc("; ".join(uniq[:40]) + (" ..." if len(uniq) > 40 else ""))))

    # ---- Mandatory closing Source section (verbatim) ----
    p.append("<div class='src'><h2>Source</h2>%s</div>" % SOURCE_HTML)
    p.append(ATTRIBUTION_FOOTER_HTML)
    p.append("</body></html>")
    return "".join(p), sorted(set(c.missing))


def configureLogging(scriptName, outputDir):
    """Log to the console and, when ``outputDir`` is set, to ``<outputDir>/logs/<scriptName>.log``.

    Args:
        scriptName (str): Script basename without extension.
        outputDir (str or None): Run directory; ``None`` logs to the console only.

    Returns:
        Path or None: Path of the log file, or ``None`` when only console logging is used.
    """
    LOGGER.setLevel(logging.INFO)
    LOGGER.handlers.clear()
    fmt = logging.Formatter("###\t[%(asctime)s] %(filename)s:%(lineno)d: %(funcName)s %(levelname)s: %(message)s")
    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    LOGGER.addHandler(console)
    if not outputDir:
        return None
    logPath = Path(outputDir).expanduser().resolve() / "logs" / ("%s.log" % scriptName)
    logPath.parent.mkdir(parents=True, exist_ok=True)
    fileHandler = logging.FileHandler(logPath, encoding="utf-8")
    fileHandler.setFormatter(fmt)
    LOGGER.addHandler(fileHandler)
    return logPath


def main():
    """Command-line entry point; returns the process exit status."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="briefing JSON")
    ap.add_argument("--output", help="HTML report path")
    ap.add_argument("--checkOnly", action="store_true", help="validate JSON only")
    ap.add_argument("--outputDir", help="run directory for logs/render_comparison_html.log "
                    "(default: parent directory of --output; console only with --checkOnly and no --outputDir)")
    a = ap.parse_args()
    outputDir = a.outputDir or (os.path.dirname(os.path.abspath(a.output)) if a.output else None)
    logPath = configureLogging("render_comparison_html", outputDir)
    LOGGER.info("command: %s", " ".join(sys.argv))
    LOGGER.info("python %s; script %s", sys.version.split()[0], os.path.abspath(__file__))
    if logPath:
        LOGGER.info("log file: %s", logPath)
    with open(a.input, encoding="utf-8") as f:
        doc = json.load(f)
    errs = validate(doc)
    if errs:
        for e in errs:
            LOGGER.error(e)
        return 2
    if a.checkOnly:
        LOGGER.info("briefing JSON valid: %s", a.input)
        return 0
    if not a.output:
        LOGGER.error("--output required unless --checkOnly")
        return 2
    out, missing = render(doc)
    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    with open(a.output, "w", encoding="utf-8") as f:
        f.write(out)
    LOGGER.info("wrote %s (%d bytes); %d field(s) marked '%s'", a.output, len(out.encode("utf-8")), len(missing), NR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
