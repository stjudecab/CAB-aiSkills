#!/usr/bin/env python3
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
# Part of the CAB-aiSkills `bio-model-comparison` skill. CC BY-NC-SA 4.0.
"""Tests for the BRIEF and CONSULT HTML renderers (standard library + pytest).

Run from the skill directory: ``python -m pytest tests -q``.
"""

import json
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_DIR / "scripts"
EXAMPLES = SKILL_DIR / "examples"
sys.path.insert(0, str(SCRIPTS))

import render_comparison_html as rc  # noqa: E402
import render_consultation_html as rq  # noqa: E402

FRAMEWORK_MARKERS = [
    "Framework: Cai T, et al. AI for Biologists",
    "arXiv:2611.17015",
    "https://arxiv.org/abs/2611.17015",
    "Kleist A, Patel J, Malinverni D, Taylor AK, Sharan M, Umeton R, Babu MM",
    "does not claim the framework",
]


def loadExample(name):
    """Load a bundled synthetic example JSON."""
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def checkLayout(text):
    """Assert TL;DR first, Source box then attribution footer last, and framework credit present."""
    assert text.index("TL;DR") < text.index("<h2>1.")
    assert text.index("class='src'") < text.index("<footer class='attribution'>")
    assert text.rstrip().endswith("</footer></body></html>")
    for marker in FRAMEWORK_MARKERS:
        assert marker in text, marker
    # The framework credit also sits near the top, before the TL;DR.
    assert text.index("fw-credit") < text.index("TL;DR")


def testBriefingExampleRenders():
    doc = loadExample("briefing.example.json")
    assert rc.validate(doc) == []
    text, missing = rc.render(doc)
    checkLayout(text)
    assert "I did not find independent evaluations." in text
    assert missing  # "not reported" fields in the example are counted


def testConsultationExampleRenders():
    doc = loadExample("consultation.example.json")
    assert rq.validate(doc) == []
    text, _ = rq.render(doc)
    checkLayout(text)
    assert "last reviewed in this skill on" in text


def testBriefingValidationErrors():
    errs = rc.validate({"title": "x", "tldr": {"bullets": list("abcdefg"), "bottom_line": "y"}, "models": []})
    assert any("max 6" in e for e in errs)
    assert any("non-empty list" in e for e in errs)


def testConsultationRequiresBaselineFirst():
    doc = loadExample("consultation.example.json")
    doc["ladder"][0]["tier"] = "Tier 1"
    assert any("Rung 0" in e for e in rq.validate(doc))


def testHtmlIsEscaped():
    doc = loadExample("briefing.example.json")
    doc["models"][0]["one_breath"] = "<script>alert(1)</script>"
    text, _ = rc.render(doc)
    assert "<script>alert(1)</script>" not in text


def testCliWritesReportAndLog(tmp_path):
    for script, example in (("render_comparison_html.py", "briefing.example.json"),
                            ("render_consultation_html.py", "consultation.example.json")):
        out = tmp_path / "outputs" / (example + ".html")
        res = subprocess.run([sys.executable, str(SCRIPTS / script), "--input", str(EXAMPLES / example),
                              "--output", str(out), "--outputDir", str(tmp_path)],
                             capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
        assert "arXiv:2611.17015" in out.read_text(encoding="utf-8")
        log = tmp_path / "logs" / (Path(script).stem + ".log")
        assert log.is_file() and "wrote" in log.read_text(encoding="utf-8")


def testCliCheckOnlyRejectsBadInput(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"title": "x"}), encoding="utf-8")
    res = subprocess.run([sys.executable, str(SCRIPTS / "render_comparison_html.py"), "--input", str(bad), "--checkOnly"],
                         capture_output=True, text=True)
    assert res.returncode == 2
    assert "missing required key" in res.stderr
