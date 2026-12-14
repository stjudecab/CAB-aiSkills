#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: render_consultation_html.py
# Description:
# Render a CONSULT-mode problem-to-model JSON into a print-ready HTML report.
# The Knowledge Boundary framework, trust ladder and boundary questions applied here
# are the work of Cai T, Kleist A, Patel J, Malinverni D, Taylor AK, Sharan M,
# Umeton R and Babu MM (arXiv:2611.17015); this file does not claim them.
#########################################################################
"""Render a problem-to-model consultation (JSON) into a self-contained, print-ready
HTML report that opens with a TL;DR and ends with the verbatim framework Source box
and an attribution footer citing Cai et al. (2026), arXiv:2611.17015.

Standard library only; Python >= 3.8. Reuses styling helpers from
render_comparison_html.py (same directory).

Usage:
  render_consultation_html.py --input consultation.json --output report.html
  render_consultation_html.py --input consultation.json --checkOnly
  render_consultation_html.py --input consultation.json --output <RUN_DIR>/outputs/report.html --outputDir <RUN_DIR>
"""
import argparse
import html
import json
import os
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render_comparison_html import (  # noqa: E402
    ATTRIBUTION_FOOTER_HTML, CSS, ELEMENTS, LENS, LOGGER, NR, SOURCE_HTML, Ctx,
    configureLogging, frameworkMetaHtml, table)

# Time-sensitive: platform names and descriptions follow the Cai et al. (2026) review
# snapshot. last_reviewed: 2026-12-14. Verify availability before relying on them.
PLATFORMS_LAST_REVIEWED = "2026-12-14"

RATINGS = ["yes", "probably", "maybe, but contested", "unlikely", "no"]
TIERS = ["Rung 0", "Tier 1", "Tier 2", "Tier 3", "Tier 4"]
CHECKS = ["Address match", "Independent evidence", "Beats a simple baseline",
          "Task type (describing, not intervening)", "Close to training data"]

BOUNDARY_QUESTIONS = [
    "Does the model beat the simple baseline on my data? (If not, stop here for that model.)",
    "Does it reproduce answers I already know? (A known-answer set from my data.)",
    "Does accuracy drop as data get farther from the model's training data? (Near vs far: species, tissue, platform, low sequence similarity.)",
    "Is it really using the biology? (Scramble or shuffle the biological input; if the output barely changes it is not relying on it.)",
    "How much did pretraining add? (Zero-shot vs probing vs fine-tuning, and fine-tuning vs training from scratch.)",
    "Does it get the direction right? (Does a predicted increase correspond to a real increase?)",
    "Can its confidence be trusted? (Does the confidence score separate right from wrong on this data?)",
    "Is the test circular? (Are labels drawn from curated databases that also shaped the model's training?)",
    "For perturbation questions: are metrics calibrated against both a mean baseline and a positive control?",
    "Pre-register the stop rule: what result would make the team abandon this candidate?",
]

AGENT_TEXT = (
    "One route to routine statistical analysis (differential testing, clustering, enrichment, survival, "
    "association tests) is an <strong>agent</strong>: a language model that plans a multistep analysis, "
    "writes and runs code, calls databases and models, and checks back with a human. Agents can also call "
    "foundation models as tools, and then inherit that model's limits; a correct final answer cannot show "
    "whether the agent actually relied on the model. Independent evaluations show current agents remain "
    "brittle on realistic analysis tasks and can reach a right answer through reasoning that contradicts "
    "their own tool output. Human review at decision points, recorded code and logs matter."
)
PLATFORMS = [
    ("Biomni", "Agent that composes workflows from tools and protocols mined from thousands of publications; can call foundation models as tools."),
    ("Paper2Agent", "Turns a published paper's codebase into tools an agent can call, so a published model becomes agent-ready."),
    ("The Virtual Biotech", "Multi-agent framework aimed at therapeutic discovery and development."),
    ("Virtual Lab; Google AI co-scientist; Robin", "Multi-agent systems with specialist roles; geared toward hypothesis generation and design; humans still run experiments."),
    ("CellVoyager", "Agent that re-analyzes single-cell datasets autonomously."),
    ("GeneAgent", "Agent for gene-set analysis that checks its own claims against curated databases."),
    ("TxAgent; CRISPR-GPT; chemistry-tool-augmented LLMs", "Agents specialized for therapeutic reasoning, gene-editing experiment design, and chemistry."),
    ("MyGPT", "Privacy-first, open-source retrieval platform that can run locally; relevant if data cannot leave the institution."),
]
REFINE = ("I may not have read these papers in full, so my explanations of the models are provisional. "
          "Please download them and upload or paste them here (at least the Methods and the evaluation "
          "sections), and I will refine the recommendations and the brief.")
LIMITS = [
    "This consultation encodes the review's framework and its literature snapshot (through 2026). Models, platforms and independent evaluations change quickly; search when possible and say when you did not.",
    "Tiers are heuristics for deciding what to test first, not predictions of success.",
    "The framework covers molecular sequences, macromolecular structures, single-cell and other omics data. For other problem types, say what the evidence base does not cover.",
    "Recommendations stay provisional until the original papers have been read and the engineer has tested candidates on the user's own data.",
]


def validate(doc):
    """Validate a consultation document.

    Args:
        doc (dict): Parsed consultation JSON (schema in references/consultation-schema.md).

    Returns:
        list: Error messages; empty when the document is valid.
    """
    e = []
    if not isinstance(doc, dict):
        return ["top level must be an object"]
    for k in ("title", "problem", "tldr", "restated", "verdict", "ladder", "cards", "start", "brief"):
        if k not in doc:
            e.append("missing required key: %s" % k)
    t = doc.get("tldr") or {}
    if not isinstance(t, dict) or not t.get("bullets") or not t.get("bottom_line"):
        e.append("tldr needs non-empty 'bullets' and 'bottom_line'")
    elif len(t["bullets"]) > 6:
        e.append("tldr.bullets should be short (max 6)")
    v = doc.get("verdict") or {}
    if v.get("rating") not in RATINGS:
        e.append("verdict.rating must be one of %s" % RATINGS)
    lad = doc.get("ladder") or []
    if not lad:
        e.append("ladder must be non-empty")
    else:
        if str(lad[0].get("tier", "")).strip() != "Rung 0":
            e.append("ladder[0].tier must be 'Rung 0' (baseline first)")
        for i, r in enumerate(lad):
            if r.get("tier") not in TIERS:
                e.append("ladder[%d].tier must be one of %s" % (i, TIERS))
        if len(lad) > 7:
            e.append("ladder should be a short list (baseline + 2-5 candidates)")
    names = [r.get("candidate") for r in lad[1:]]
    cards = {c.get("name") for c in doc.get("cards") or []}
    for n in names:
        if n not in cards:
            e.append("ladder candidate has no card: %s" % n)
    b = doc.get("brief") or {}
    if not isinstance(b, dict) or len(b) < 12:
        e.append("brief must be an object with the 12 numbered sections (keys '1'..'12')")
    return e


def li(vals, c, where, empty=None):
    """Render a list through ``Ctx.items`` without a badge."""
    return c.items(vals, where, empty=empty)


def render(doc):
    """Render a validated consultation document.

    Args:
        doc (dict): Consultation JSON that passed :func:`validate`.

    Returns:
        tuple: (HTML string, sorted list of fields marked "not reported").
    """
    c = Ctx()
    esc = html.escape
    p = []
    today = doc.get("date") or date.today().isoformat()
    p.append("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
             "<meta name='viewport' content='width=device-width, initial-scale=1'>"
             "<title>%s</title><style>%s</style></head><body>" % (esc(doc["title"]), CSS))
    p.append("<div class='kicker'>Model consultation &middot; from biological problem to model brief</div>")
    p.append("<h1>%s</h1>" % esc(doc["title"]))
    p.append("<p class='sub'>%s</p>" % esc(doc.get("subtitle", "What to try, in what order, and what to hand to an AI engineer")))
    p.append("<p class='meta'>Date: %s &middot; Problem: %s</p>" % (esc(today), esc(doc["problem"])))
    p.append(frameworkMetaHtml())

    t = doc["tldr"]
    p.append("<div class='tldr'><h2>TL;DR</h2><ul>%s</ul><p class='bottom'>%s</p></div>" % (
        "".join("<li>%s</li>" % esc(b) for b in t["bullets"]), esc(t["bottom_line"])))
    if doc.get("scope_note"):
        p.append("<p class='small'>%s</p>" % esc(doc["scope_note"]))

    # Part 1
    r = doc["restated"]
    a = r.get("address") or {}
    p.append("<h2>1. Your problem, restated</h2>")
    p.append("<p>%s</p>" % c.txt(r.get("text"), "restated.text"))
    p.append(table(["Item", "Value"], [
        ["Address", c.txt(a.get("input"), "restated.address.input") + " in &rarr; " +
         c.txt(a.get("output"), "restated.address.output") + " out"],
        ["Question type", c.txt(r.get("question_type"), "restated.question_type") +
         " <span class='small'>(describing vs intervening)</span>"],
        ["Assumptions made", li(r.get("assumptions"), c, "restated.assumptions", empty="None.")],
        ["Missing, would change the advice", li(r.get("missing"), c, "restated.missing", empty="Nothing identified.")],
    ]))

    # Part 2
    p.append("<h2>2. One avenue: agent platforms for analysis</h2><p>%s</p>" % AGENT_TEXT)
    p.append(table(["Platform", "What it is, in plain words"],
                   [[esc(n), esc(d)] for n, d in PLATFORMS]))
    p.append("<p>%s</p>" % esc(doc.get("platforms_checked_note",
             "Platform availability was not re-checked in this run; verify each is still current.")))
    p.append("<p class='small'>Platform list from the Cai et al. (2026) review snapshot; "
             "last reviewed in this skill on %s.</p>" % PLATFORMS_LAST_REVIEWED)
    p.append("<p>If data are confidential or patient-level, using an external agent service is a question for "
             "institutional policy and the engineer. The engineer chooses the platform and the workflow; the "
             "brief in Part 7 supplies what they need.</p>")

    # Part 3
    v = doc["verdict"]
    p.append("<h2>3. Is there a ready-made model? The ladder</h2>")
    p.append("<p><strong>Verdict: %s.</strong> %s</p>" % (esc(v["rating"]), c.txt(v.get("text"), "verdict.text")))
    p.append("<p class='small'>Scored on five checks (a heuristic, not a measurement): %s. "
             "Rung 0 baseline is always included; Tier 1 = 4&ndash;5 checks pass, Tier 2 = 2&ndash;3, "
             "Tier 3 = 0&ndash;1, Tier 4 = nothing fits.</p>" % esc("; ".join(CHECKS)))
    rows = []
    for i, x in enumerate(doc["ladder"]):
        rows.append([esc(str(x.get("order", i))), esc(x.get("tier", "")), "<strong>%s</strong>" % esc(x.get("candidate", "")),
                     c.txt(x.get("fit"), "ladder[%d].fit" % i), c.txt(x.get("risk"), "ladder[%d].risk" % i),
                     c.txt(x.get("first_find"), "ladder[%d].first_find" % i)])
    p.append(table(["Order", "Tier", "Candidate", "Why it fits your address", "Main risk for your data",
                    "First thing to find out"], rows, rowh=False))
    if doc.get("score_note"):
        p.append("<p class='small'>%s</p>" % esc(doc["score_note"]))

    # Part 4
    p.append("<h2>4. The candidates, explained</h2>")
    for k, cd in enumerate(doc["cards"]):
        nm = cd.get("name", "?")
        prov = cd.get("provisional", True)
        p.append("<div class='tldr' style='background:#F6E3EE'><h3 style='border:0;color:#A3266F;font-size:16px;margin-top:0'>%s "
                 "<span class='badge %s'>%s</span></h3>" % (
                     esc(nm), "indep" if prov else "auth", "Provisional: paper not read" if prov else "Paper read"))
        p.append("<p><em>%s</em></p>" % c.txt(cd.get("description"), nm + ": description"))
        ad = cd.get("address") or {}
        p.append("<p><strong>Address:</strong> %s in &rarr; %s out. <strong>Does not cover:</strong> %s</p>" % (
            c.txt(ad.get("input"), nm + ": address.input"), c.txt(ad.get("output"), nm + ": address.output"),
            c.txt(ad.get("not_covered"), nm + ": address.not_covered")))
        p.append("<p><strong>Why I'm recommending it for you:</strong> %s</p>" % c.txt(cd.get("why"), nm + ": why"))
        lens = cd.get("language_lens") or {}
        rows = []
        for key, label in LENS:
            d = lens.get(key) or {}
            rows.append([label, c.txt(d.get("text"), "%s: lens.%s" % (nm, key)),
                         c.txt(d.get("means"), "%s: lens.%s.means" % (nm, key))])
        p.append("<h4>How it reads and knows</h4>" + table(["Idea", "In this model", "So for you"], rows))
        des = cd.get("design") or {}
        rows = [[esc(lb), c.txt(des.get(key), "%s: design.%s" % (nm, key))] for key, lb, _ in ELEMENTS]
        p.append("<h4>Five design elements, versus its closest peers</h4>" + table(["Element", "What is new / what it costs"], rows))
        ev = cd.get("evidence") or {}
        p.append("<h4>What the evidence says</h4>")
        p.append("<p><span class='badge auth'>Developers report</span></p>" + c.items(ev.get("authors_report"), nm + ": evidence.authors_report"))
        p.append("<p><span class='badge indep'>Independent evaluations found</span></p>" +
                 c.items(ev.get("independent"), nm + ": evidence.independent", empty="I did not find independent evaluations."))
        p.append("<h4>Where it is likely to break on your data</h4>" + c.items(cd.get("breaks"), nm + ": breaks"))
        p.append("<p class='small'><strong>Paper to read:</strong> %s</p></div>" % c.txt(cd.get("paper"), nm + ": paper"))

    # Part 5
    s = doc["start"]
    p.append("<h2>5. Where to start, and what to find out</h2>")
    p.append("<p>%s</p>" % c.txt(s.get("recommendation"), "start.recommendation"))
    pri = set(int(i) for i in (s.get("priority") or []))
    p.append("<p>Boundary questions for each candidate, on your own data (questions, not an execution recipe). "
             "<strong>Most important for this problem: %s.</strong></p>" % (
                 esc(", ".join("Q%d" % i for i in sorted(pri))) if pri else "not specified"))
    p.append("<ol>%s</ol>" % "".join(
        "<li%s>%s</li>" % (" style='font-weight:700'" if (i + 1) in pri else "", esc(q))
        for i, q in enumerate(BOUNDARY_QUESTIONS)))
    if s.get("why_priority"):
        p.append("<p>%s</p>" % esc(s["why_priority"]))

    # Part 6
    cb = doc.get("custom_build") or {}
    p.append("<h2>6. If nothing off the shelf fits</h2>")
    p.append("<p>%s</p>" % c.txt(cb.get("text"), "custom_build.text"))
    p.append(li(cb.get("reusable"), c, "custom_build.reusable", empty="No reusable starting points identified."))
    if cb.get("customize_first"):
        p.append("<p><strong>Design element to customize first:</strong> %s</p>" % esc(cb["customize_first"]))

    # Part 7
    p.append("<h2>7. Brief for the AI engineer</h2>")
    lines = ["PROJECT BRIEF (prepared with the knowledge-boundary framework; provisional until papers are reviewed)", ""]
    for key in sorted(doc["brief"], key=lambda k: int(k)):
        val = doc["brief"][key]
        if isinstance(val, list):
            lines.append("%s. %s" % (key, ""))
            lines.extend("   - " + str(x) for x in val)
        else:
            lines.append("%s. %s" % (key, val))
    p.append("<pre style='background:#F2F5F4;border-left:6px solid #A3266F;padding:12px 16px;white-space:pre-wrap;"
             "font-size:12px;line-height:1.45'>%s</pre>" % esc("\n".join(lines)))

    # Part 8
    p.append("<h2>8. Papers to read, and an invitation to refine</h2>")
    rows = []
    for x in doc.get("papers") or []:
        u = x.get("url", "")
        link = "<a href='%s'>%s</a>" % (esc(u, quote=True), esc(u)) if u.startswith("http") else "search by title"
        rows.append([esc(x.get("model", "")), esc(x.get("citation", "")), link])
    rows.append(["Framework review", "Cai, T. et al. (2026). AI for Biologists: The Knowledge Boundaries of Foundation Models in the Age of Agentic Systems. arXiv:2611.17015.",
                 "<a href='https://arxiv.org/abs/2611.17015'>https://arxiv.org/abs/2611.17015</a>"])
    p.append(table(["Model", "Citation", "Link"], rows))
    p.append("<p><em>%s</em></p>" % esc(REFINE))
    if doc.get("next_steps"):
        p.append("<p>Next steps: %s</p>" % esc("; ".join(doc["next_steps"])))

    p.append("<h2>Limits of this consultation</h2><ul class='tight'>%s%s</ul>" % (
        "".join("<li>%s</li>" % esc(x) for x in LIMITS),
        "".join("<li>%s</li>" % esc(x) for x in doc.get("extra_limits", []))))

    if doc.get("sources_consulted"):
        p.append("<h2>Sources consulted for this consultation</h2>")
        lab = {"authors": "Developers", "independent": "Independent", "framework": "Framework", "search": "Web search"}
        rows = []
        for sx in doc["sources_consulted"]:
            u = sx.get("url", "")
            link = "<a href='%s'>%s</a>" % (esc(u, quote=True), esc(u)) if u.startswith("http") else esc(u)
            rows.append([esc(lab.get(sx.get("kind"), sx.get("kind", ""))), esc(sx.get("label", "")), link])
        p.append(table(["Kind", "Source", "Link"], rows, rowh=False))

    if c.missing:
        uniq = sorted(set(c.missing))
        p.append("<p class='warn'><strong>%d field(s) marked &ldquo;not reported&rdquo;</strong>: %s</p>" % (
            len(uniq), esc("; ".join(uniq[:40]))))
    p.append("<div class='src'><h2>Source</h2>%s</div>" % SOURCE_HTML)
    p.append(ATTRIBUTION_FOOTER_HTML + "</body></html>")
    return "".join(p), sorted(set(c.missing))


def main():
    """Command-line entry point; returns the process exit status."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="consultation JSON")
    ap.add_argument("--output", help="HTML report path")
    ap.add_argument("--checkOnly", action="store_true", help="validate JSON only")
    ap.add_argument("--outputDir", help="run directory for logs/render_consultation_html.log "
                    "(default: parent directory of --output; console only with --checkOnly and no --outputDir)")
    a = ap.parse_args()
    outputDir = a.outputDir or (os.path.dirname(os.path.abspath(a.output)) if a.output else None)
    logPath = configureLogging("render_consultation_html", outputDir)
    LOGGER.info("command: %s", " ".join(sys.argv))
    LOGGER.info("python %s; script %s", sys.version.split()[0], os.path.abspath(__file__))
    if logPath:
        LOGGER.info("log file: %s", logPath)
    with open(a.input, encoding="utf-8") as f:
        doc = json.load(f)
    errs = validate(doc)
    if errs:
        for x in errs:
            LOGGER.error(x)
        return 2
    if a.checkOnly:
        LOGGER.info("consultation JSON valid: %s", a.input)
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
