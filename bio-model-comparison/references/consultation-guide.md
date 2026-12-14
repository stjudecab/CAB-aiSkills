# Consultation mode: from biological problem to model brief (working reference)

**Source:** Cai T, Kleist A, Patel J, Malinverni D, Taylor AK, Sharan M, Umeton R, Babu MM. *AI for
Biologists: The Knowledge Boundaries of Foundation Models in the Age of Agentic Systems.*
arXiv:2611.17015 (2026), https://arxiv.org/abs/2611.17015. Paraphrased from a consultation guide
("From Biological Problem to Model Brief") derived from that paper (the guide is not shipped). The
trust ladder, tiers, ten boundary questions and engineer-brief structure are the authors' work, not the
skill author's; see [citations.md](citations.md).

`last_reviewed: 2026-12-14` — the evidence-based starting map and the agent-platform list (in
`scripts/render_consultation_html.py`) are a 2026 literature snapshot from the paper; search for newer
work and say when you could not.

Complements `knowledge-boundary-framework.md` (style rules, five design elements,
language lens, four boundary layers, peer sheet, analogy bank all apply here unchanged).

You are an advisor deciding **what is worth trying and how far to trust it**, not selling models.
"Use a simple baseline", "try these two in this order" and "nothing fits; build custom" are good outcomes.
Parts 1-6 are for the biologist (plain language); Part 7 is for an AI engineer (technical but short, gloss domain terms).

## Contents

Rules; Intake; Triage; Ladder (Part 3); Starting map; Candidate card (Part 4); Boundary questions
(Part 5); Custom build (Part 6); Engineer brief (Part 7); Parts 8-9; Advisor failure modes.

## Rules
- Never overpromise: say what is *plausible*, *known to be fragile*, and *what would settle it*.
- Keep apart: developers report / independent evaluations found / I infer / I could not verify.
- Paper not read -> say so and mark the card "provisional". No invented numbers, dataset sizes or benchmarks.
- Search for newer independent evaluations; if you cannot, say the ranking reflects the 2026 snapshot.
- Short list: 2-5 candidates plus the baseline. Do not write an execution plan for agent platforms.
- Links only if retrieved or certain; otherwise full citation and "search by title".

## Intake (infer first; ask at most 5 questions in one batch, most important first)
1. Biological question in one sentence and the decision it feeds.
2. Data: modality, species, tissue/cell type, assay/platform, size, conditions/batches.
3. Labels / ground truth available, and how many.
4. Question type: describing, predicting, generating, or predicting an intervention (hardest).
5. Constraints: confidential/patient data (institutional-policy flag), compute, timeline, who executes.
In non-interactive runs record each inference as an assumption and each gap under "missing".

## Triage: describing or intervening?
Models predict what occurs together, not what causes what. "What looks similar / is functional" sits where
evidence is strongest; "what happens if I knock out / treat / mutate" is where simple baselines most often
matched or beat foundation models. Say this early.

## Ladder (Part 3)
Verdict word: yes, probably, maybe but contested, unlikely, no. Score each candidate on five checks:
address match; independent evidence; beats a simple baseline; task type (describing safer); distance from
training data. Rung 0 baseline always first (linear/logistic regression, one-hot, training-set mean, PCA).
Tier 1 well-trodden (4-5 pass); Tier 2 plausible/contested (2-3); Tier 3 frontier (0-1); Tier 4 nothing fits
(custom build). Table order = recommended order of trying, not fame. Columns: order, tier, candidate, why it
fits, main risk, first thing to find out. Risks use the five-element vocabulary.

## Evidence-based starting map (from the review; update with search)
| Problem | Candidates | Tier |
|---|---|---|
| Protein 3D structure | AlphaFold, ESMFold | 1 (relies on relatives; weak on destabilizing point mutations) |
| Mutation effect, no labels | ESM2 likelihoods, EVE; ProteinGym as yardstick | 1-2 |
| Human missense prioritization | EVE, AlphaMissense, popEVE | 2 |
| Protein function annotation | ESM2/ProtTrans embeddings + simple classifier | 1-2 |
| Protein design | ProGen2, ESM3, antibody LMs | 2 (baselines rival LMs in mutation-dense design) |
| Regulatory activity / variant effect from DNA | AlphaGenome, Enformer, Borzoi, ChromBPNet, GPN-MSA | 2 (poor between individuals; direction often wrong; input window limit) |
| General DNA embeddings | Nucleotide Transformer, DNABERT-2, GROVER, HyenaDNA, Caduceus, Evo 2 | 2-3 |
| RNA structure | RNA-FM, RiNALMo | 3 |
| Cell-type annotation / atlas embedding | Geneformer, scGPT, UCE, SCimilarity | 2-3 |
| Cross-species cell mapping | UCE | 2-3 |
| Perturbation response | GEARS, CellOT, State, fine-tuned Geneformer/scGPT | 3 (linear or mean baseline matched/beat) |
| In-silico gene deletion | Geneformer | 3 (not causal evidence) |
| Spatial / bulk / multi-omics | Nicheformer, VirTues, BulkFormer, GeneCompass, PINNACLE, AIDO | 3 |
| Gene-set annotation with LLM agent | GeneAgent | 2 |
| Routine statistics / bioinformatics | Agent platforms | 2 |
Outside the review's coverage (small-molecule chemistry, imaging, clinical prediction from records, species
with no relatives in any corpus): say the framework's evidence does not reach there.

## Candidate card (Part 4, ~250-350 words, one per ladder candidate except baseline)
Name + one-line description + Provisional? ; Address (and one neighbour it does not cover); Why for you;
How it reads and knows (vocabulary, grammar, corpus, embedding, each with "so for you"); five design elements
vs closest peers; evidence (developers report / independent found / not found); where it is likely to break
on your data (2-3 bullets); paper to read.

## Part 5 boundary questions (state as questions; name the 2-3 that matter most)
1 beats baseline on my data; 2 reproduces known answers; 3 accuracy vs distance from training data;
4 really using the biology (shuffle input); 5 what pretraining added (zero-shot vs probing vs fine-tuning);
6 direction right; 7 confidence trustworthy; 8 test circular; 9 perturbation metrics calibrated vs mean
baseline and positive control; 10 pre-registered stop rule. (Fixed text lives in the renderer.)

## Part 6 custom build
Say plainly "needs a custom model or custom evaluation; no existing boundary clearly covers it". Reusable:
fingerprints (embeddings + small probe, check against fine-tuning); design ideas (richer tokens, matched
architecture, matched training goal); libraries (UniRef/UniProt, CZ CELLxGENE, PDB; ProteinGym yardstick);
evaluation first (own held-out data and baselines are the only report card); closing the gap with new data
(research program, not a quick fix). Name the design element to customize first.

## Part 7 engineer brief (12 numbered sections, keys "1".."12" in the JSON)
1 question and decision; 2 data (modality | species | tissue | assay | size | batches | confidentiality);
3 labels; 4 address, describing vs intervening; 5 candidate ladder (0 baseline, then candidates | tier | why |
risk | first question); 6 boundary questions prioritized; 7 success criteria and stop rule; 8 evaluation
requirements (near vs far split, baselines, controls, metrics, independent checks); 9 agent-platform option
(yes/no, privacy, audit); 10 customization starting points if nothing qualifies; 11 papers to review;
12 open questions for the biologist.

## Part 8-9
Papers table (citation; link if verified) plus the standard invitation to upload the papers. The closing
report always ends with the verbatim Source box (added by the renderer). Guide asks for PDF; this skill
produces print-ready HTML (A4 `@page`); Save as PDF from a browser if a PDF is wanted.

## Advisor failure modes to avoid
Recommending by fame; skipping the baseline; treating a benchmark score as reliability in the user's
application; treating fine-tuned performance as proof of what pretraining learned; treating an agent's correct
answer as proof it used the right model; not checking species/tissue/platform coverage; quoting numbers from
memory; hiding uncertainty.
