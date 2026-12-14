# Briefing JSON schema (input to scripts/render_comparison_html.py)

`python3 scripts/render_comparison_html.py --input X.json --checkOnly` validates; omit
`--checkOnly` and add `--output report.html` to render. Any blank or "not reported" field is shown
in amber italics and counted in a footer warning. Plain text only (HTML is escaped).

```json
{
  "title": "RNA-FM vs scGPT vs Geneformer",
  "subtitle": "optional",
  "date": "YYYY-MM-DD (optional, default today)",
  "scope_note": "optional one line on what was/was not read",
  "tldr": {"bullets": ["<=6 short bullets"], "bottom_line": "one sentence"},
  "models": [{
    "name": "scGPT",
    "paper": "Authors (year). Title. Venue. URL",
    "kind": "biological foundation model | task-specific | agentic | hybrid",
    "one_breath": "Part A: 2-3 sentences, plain language",
    "address": {"input": "single-cell RNA", "output": "embedding", "role": "representation | predictor | generator | perturbation", "not_covered": "neighbour it does not cover"},
    "language_lens": {"vocabulary": {"text": "", "means": ""}, "grammar": {"text": "", "means": ""},
                      "corpus": {"text": "", "means": ""}, "embedding": {"text": "", "means": ""}},
    "design": {"data": {"text": "", "buys": "", "limits": ""}, "architecture": {}, "training": {}, "evaluation": {}, "post_analysis": {}},
    "innovation": "single most important innovation", "limit": "single most important limit",
    "evidence": {"authors_report": [""], "independent": [""],
                 "layers": {"never_observed": [], "hard_to_learn": [], "hidden_by_evaluation": [], "present_but_inaccessible": []}},
    "verdict": {"reasonable": [], "caution": [], "sanity_checks": [],
                "boundary_statement": {"training_data": "", "context_tokenization": "", "training_goal": "",
                                       "benchmarks_baselines": "", "how_results_obtained": "", "failure_modes": ""}}
  }],
  "comparison": {"landscape_note": "", "takeaways": [""], "which_when": [{"task": "", "best_fit": "", "why": ""}], "shared_limits": [""]},
  "next_steps": ["deeper dive on one design element", "side-by-side with another model", "checklist for your dataset"],
  "sources_consulted": [{"kind": "authors | independent | framework", "label": "", "url": ""}]
}
```
Empty `independent` renders "I did not find independent evaluations." Empty layer lists render
"none identified". The closing **Source** box (verbatim framework citation) is always added last.
