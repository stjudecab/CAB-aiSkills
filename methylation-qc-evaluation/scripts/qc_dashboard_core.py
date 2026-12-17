"""Shared dashboard renderer for the CAB-aiSkills *-qc-evaluation skills.

One identical copy of this module, of assets/dashboard_core.js and of assets/dashboard_core.css lives in every skill that uses the common
report layout; the skill adds a small domain module (assets/dashboard_<skill>.js) that registers its own pages. The Python side builds
one JSON data object and inlines the CSS and JavaScript into a single self-contained HTML file (no network, no libraries).
Do not edit the shared files in one skill only: edit the master copy and re-sync (see assets/core_manifest.json and the drift test).

Core 1.1.0 adds a report-wide search box to the header (assets/dashboard_core.js, "report-wide search"): it indexes the rendered
text of every page in the browser, so nothing is needed from the Python side and the report stays one offline file.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np

CORE_VERSION = "1.1.0"
CORE_FILES = ("scripts/qc_dashboard_core.py", "assets/dashboard_core.js", "assets/dashboard_core.css")
DARK_CHIPS = ("#56B4E9", "#E69F00")


def jf(v):
    """JSON-safe scalar: NaN and infinity become None, numpy types become Python types, floats are rounded."""
    if v is None:
        return None
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return None if (math.isnan(v) or math.isinf(v)) else round(float(v), 6)
    return v


def upgma_order(m: np.ndarray) -> list[int]:
    """Leaf order of an average-linkage clustering on 1 - correlation (no SciPy needed)."""
    n = m.shape[0]
    if n < 3:
        return list(range(n))
    d = 1.0 - np.where(np.isfinite(m), m, np.nanmin(m) if np.isfinite(m).any() else 0.0)
    d = (d + d.T) / 2
    np.fill_diagonal(d, 0)
    clusters = {i: ([i], 1) for i in range(n)}
    dist = {(i, j): d[i, j] for i in range(n) for j in range(i + 1, n)}
    nxt = n
    while len(clusters) > 1:
        (a, b), _ = min(dist.items(), key=lambda kv: kv[1])
        la, na = clusters.pop(a)
        lb, nb = clusters.pop(b)
        new = {}
        for c in clusters:
            da = dist.get((min(a, c), max(a, c)))
            db = dist.get((min(b, c), max(b, c)))
            new[c] = (da * na + db * nb) / (na + nb)
        dist = {k: v for k, v in dist.items() if a not in k and b not in k}
        for c, v in new.items():
            dist[(min(c, nxt), max(c, nxt))] = v
        clusters[nxt] = (la + lb, na + nb)
        nxt += 1
    return list(next(iter(clusters.values()))[0])


def result_records(verdict_row) -> tuple[list[dict], list[dict], list[str]]:
    """Rule results, issues and not-evaluated list of one verdict row, in the JSON form the front end reads."""
    results = []
    for r in verdict_row["results"]:
        value = r["value"]
        results.append({"rule": r["rule"], "title": r["title"], "status": r["status"], "grade": r["grade"],
                        "value": value if isinstance(value, str) else jf(value), "limit": jf(r["limit"]), "message": r["message"],
                        "remedy": r["remedy"], "core": bool(r["core"]), "missing": bool(r["missing"]), "severity": r["severity"]})
    issues = [{"rule": r["rule"], "title": r["title"], "status": r["status"], "grade": r["grade"], "message": r["message"], "remedy": r["remedy"]}
              for r in verdict_row["issues"]]
    return results, issues, list(verdict_row["not_evaluated"])


def rule_record(rule: dict, lines: dict, applies: dict | None = None, display: dict | None = None) -> dict:
    """One rule as the front end reads it. `lines` maps a line key (protocol, replicate type, ...) to warn/fail/low/high/critical/grades/note."""
    lg = rule.get("lineGrades", {})
    return {"id": rule["id"], "title": rule["title"], "scope": rule["scope"], "metric": rule["metric"], "direction": rule.get("direction", "min"),
            "core": bool(rule.get("core")), "severity": rule["severity"], "grade": rule["grade"], "source": rule["source"],
            "remedy": rule.get("remedy", ""), "applies": applies, "lines": lines, "axis": rule.get("axis"), "refs": rule.get("refs", []),
            "message": rule.get("message", ""), "display": display or rule.get("display"),
            "lineGradeText": ", ".join(f"{k} {g}" for k, g in lg.items())}


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def inline_svg(path: Path, label: str) -> str:
    """Inline an SVG logo: drop the XML prolog and comments, make it fluid (viewBox only) and refuse scripts and event handlers."""
    import re
    svg = Path(path).read_text(encoding="utf-8")
    if re.search(r"<script|\son[a-z]+\s*=|javascript:", svg, re.I):
        raise ValueError(f"{path}: SVG logo must not contain scripts or event handlers")
    svg = re.sub(r"<\?xml[^>]*\?>", "", svg)
    svg = re.sub(r"<!--.*?-->", "", svg, flags=re.S)
    head = re.search(r"<svg\b[^>]*>", svg, re.S)
    tag = head.group(0)
    svg = re.sub(r"font-family:\s*'Helvetica Neue'(?!,)", "font-family:'Helvetica Neue',Helvetica,Arial,sans-serif", svg)
    tag = re.search(r"<svg\b[^>]*>", svg, re.S).group(0)
    new = re.sub(r"\s(width|height)=\"[^\"]*\"", "", tag)
    new = new.replace("<svg", f'<svg class="logo" role="img" aria-label="{label}"', 1)
    return svg.replace(tag, new, 1).strip()


def render(out: Path, data: dict, assets: Path, brand: str, skill_label: str, version: str, domain_js: str,
           domain_css: str | None = None, subtitle: str = "", filename: str = "QC_report.html", logo: Path | None = None) -> Path:
    """Write <out>/<filename> from the data object, the shared core and the skill's domain module.

    logo: optional SVG file (for example assets/logo.svg) shown instead of the brand text in the sidebar; it is inlined, so the report stays one file.
    """
    css = (assets / "dashboard_core.css").read_text(encoding="utf-8")
    if domain_css:
        css += "\n" + (assets / domain_css).read_text(encoding="utf-8")
    core_js = (assets / "dashboard_core.js").read_text(encoding="utf-8")
    dom_js = (assets / domain_js).read_text(encoding="utf-8")
    js = "(function () {\n'use strict';\n" + core_js + "\n" + dom_js + "\n})();"
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    vc = data["verdictColours"]
    counts: dict[str, int] = {}
    for s in data["samples"]:
        counts[s["verdict"]] = counts.get(s["verdict"], 0) + 1
    chips = " ".join(f'<span class="chip{" dk" if vc.get(k) in DARK_CHIPS else ""}" style="background:{vc.get(k, "#8a94a3")}">{k} {counts[k]}</span>'
                     for k in data["verdictOrder"] if counts.get(k))
    title = data["meta"]["title"]
    brand_html = f"<b>{brand}</b>"
    if logo is not None and Path(logo).is_file():
        brand_html = inline_svg(Path(logo), brand)
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title><style>{css}</style></head>
<body><div class="app"><aside class="side"><div class="brand">{brand_html}<span>{data['meta']['run']}</span></div><nav id="nav"></nav>
<div class="sidefoot">{skill_label} {version}<br>{data['meta']['generated']}<br>Dashboard core {CORE_VERSION}. Deterministic rules, no external service.</div></aside>
<div class="mainwrap"><header class="top"><button class="hamb" id="hamb" aria-label="menu">&#9776;</button><div><h1>{title}</h1><div class="sub">{len(data['samples'])} samples &middot; {subtitle}{chips}</div></div><div class="spacer"></div><button class="btn" id="btn-print">Print / save PDF</button></header>
<main class="page" id="page"><noscript>This report needs JavaScript. The same results are in the Markdown summary and the tables next to this report.</noscript></main></div></div><div id="tip"></div>
<script>window.QCDATA={blob};</script><script>{js}</script></body></html>"""
    path = Path(out) / filename
    path.write_text(page, encoding="utf-8")
    return path
