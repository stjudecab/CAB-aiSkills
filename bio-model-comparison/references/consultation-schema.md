# Consultation JSON schema (input to scripts/render_consultation_html.py)

`python3 scripts/render_consultation_html.py --input X.json --checkOnly` validates; add
`--output report.html` to render. Blank or "not reported" fields render in amber italics and are counted
in a footer warning. Plain text only (HTML is escaped). Fixed text (agent platforms, the ten boundary
questions, refine request, limits, closing Source box) is supplied by the renderer.

```json
{
  "title": "...", "subtitle": "optional", "date": "YYYY-MM-DD optional",
  "problem": "one-line statement of the biological problem",
  "scope_note": "optional: what was / was not read or searched",
  "tldr": {"bullets": ["<=6 short bullets"], "bottom_line": "one sentence"},
  "restated": {"text": "2-4 sentences", "address": {"input": "", "output": ""},
               "question_type": "describing | predicting | generating | intervening",
               "assumptions": [""], "missing": [""]},
  "platforms_checked_note": "optional: whether platform availability was verified",
  "verdict": {"rating": "yes | probably | maybe, but contested | unlikely | no", "text": ""},
  "score_note": "optional",
  "ladder": [{"order": 0, "tier": "Rung 0 | Tier 1 | Tier 2 | Tier 3 | Tier 4", "candidate": "",
              "fit": "", "risk": "", "first_find": ""}],
  "cards": [{"name": "must equal a ladder candidate", "provisional": true, "description": "",
             "address": {"input": "", "output": "", "not_covered": ""}, "why": "",
             "language_lens": {"vocabulary": {"text": "", "means": ""}, "grammar": {}, "corpus": {}, "embedding": {}},
             "design": {"data": "", "architecture": "", "training": "", "evaluation": "", "post_analysis": ""},
             "evidence": {"authors_report": [""], "independent": [""]},
             "breaks": [""], "paper": "citation; 'search by title' if no verified link"}],
  "start": {"recommendation": "", "priority": [1, 3, 10], "why_priority": ""},
  "custom_build": {"text": "", "reusable": [""], "customize_first": ""},
  "brief": {"1": "...", "2": "...", "5": ["0. Baseline: ...", "1. ..."], "12": "..."},
  "papers": [{"model": "", "citation": "", "url": "only if verified"}],
  "next_steps": [""], "extra_limits": [""],
  "sources_consulted": [{"kind": "authors | independent | framework | search", "label": "", "url": ""}]
}
```
Validation rules: ladder[0].tier is `Rung 0`; every non-baseline ladder candidate has a card; at most 7
ladder rows; TL;DR at most 6 bullets; brief has the 12 numbered keys; verdict rating is from the list.
