# Knowledge Boundary framework (working reference)

**Source of everything in this file:** Cai T, Kleist A, Patel J, Malinverni D, Taylor AK, Sharan M,
Umeton R, Babu MM. *AI for Biologists: The Knowledge Boundaries of Foundation Models in the Age of
Agentic Systems.* arXiv:2611.17015 (2026), https://arxiv.org/abs/2611.17015. Paraphrased from a
briefing guide derived from that paper (the guide is not shipped). The skill author does not claim
the framework; see [citations.md](citations.md).

`last_reviewed: 2026-12-14` — sections 6 (calibration) and 8 (peer sheet) are a literature snapshot
(through 2026) taken from the paper; verify per model and search for newer models and evaluations.

A model's **knowledge boundary** is the range of inputs, tasks and conditions over which its
outputs are reliable. Biological foundation models are attempts to decipher an extinct language:
vocabulary is inferred, no native speaker confirms the grammar, and the only texts are the
measurements assays happened to record. A model can look fluent without us knowing whether it
learned real rules or a shortcut that works on the test.

## Contents
1. Style rules  2. Landscape  3. Language lens  4. Five design elements
5. Four boundary layers  6. Calibration from independent studies  7. Agents/hybrids
8. Peer sheet  9. Analogy bank

## 1. Style rules (follow strictly)
- Write for a biologist who is not an ML specialist. Plain thing first; technical term in
  parentheses at most once.
- Explain by analogy; unpack "embedding", "transformer", "tokenization", "zero-shot" in one
  sentence on first use (see section 9).
- Be concrete ("a list of ~25k gene names", not "the input vocabulary").
- Keep three kinds of statements apart and label them: **the authors report** (developer claims),
  **independent evaluations found** (third-party tests), **the framework suggests** (your inference).
- Never invent details. If a source does not say (training size, species, baselines, context
  length) write "not reported". Missing information is itself boundary information.
- Be balanced: credit real innovations; describe limits as "where the evidence stops".
- No hype words ("revolutionary", "state-of-the-art") unless quoting a named benchmark.

## 2. Landscape
Data axis (input): DNA sequence (nucleotide/k-mer/learned chunk); RNA sequence (nucleotide);
protein sequence (amino acid +/- structure tag); single-cell RNA (a gene with its level);
bulk/spatial omics; multi-omics.
Task axis (output): **representation** (embedding reused by other tools), **prediction** (one fixed
question, only what was measured), **generation** (writes new sequences/states), **perturbation**
(outputs an expression profile never measured).
First sentence of any briefing: the model's **address**, "[input type] in -> [output type] out",
then one neighbouring place it does NOT cover.

## 3. Language lens (state "what this means for the user" for each)
| Idea | Question for the model | Where the analogy breaks |
|---|---|---|
| Vocabulary / token | What is the "word"? nucleotide, amino acid, gene, k-mer, cell | DNA has no spaces; builders choose where words start and end. |
| Grammar | What patterns should it pick up? | Rules are largely unknown, so a good score may mean a shortcut. |
| Corpus | What data, how much, which species/tissues/assays, how redundant? | Data are indirect measurements shaped by assay and by what researchers studied; smaller/less diverse than size suggests. |
| Embedding | What does the vector represent (residue, segment, gene, cell)? | Numbers are not human-readable; interpretation tools cover few models. |

## 4. Five design elements (each choice sets part of the boundary)
1. **Data**: corpus source/size; species/tissue/assay coverage; de-duplication; tokenization.
   Limits: sampling history is learned with biology; rare lineages/states invisible; token fixes the
   smallest distinguishable unit (rank-only input discards magnitude; gene tokens cannot see isoforms).
2. **Architecture**: model family; context length; built-in assumptions. Transformer = every word
   sees every other (cost grows with the square of length). Limit: an interaction longer than the
   window cannot be learned; more parameters have not consistently fixed this.
3. **Training scheme**: what is hidden/predicted; supervised, self-supervised (masked "fill in the
   blank" vs autoregressive "next word") or contrastive. Limit: none directly rewards cause and
   effect; it rewards predicting what occurs together.
4. **Evaluation scheme**: internal vs downstream tests; train/test split; simple baselines
   (linear/logistic regression, one-hot, training-set mean, PCA); independent testing. Limit: close
   relatives across the split make a high score reflect recall, not rules.
5. **Post-analysis**: zero-shot, probing (simple model on embeddings) or fine-tuning; any
   interpretability. Limit: a strong fine-tuned score does not show what pretraining taught;
   attention weights are not mechanisms; knowledge can be present but hard to extract.

## 5. Four layers of a boundary (sort every limit into one)
1. Never observed (rare lineages/states, thin data types: spatial, perturbation, bulk).
2. Hard to learn (architecture cannot span it; objective does not reward it).
3. Hidden or exaggerated by evaluation (leakage, average-response metrics, no simple baseline).
4. Present but inaccessible (model may know it; current tools cannot read it out).
Keep separate and never infer one from another: benchmark performance, confidence scores,
transferable embeddings, and reliability in actual application.

## 6. Calibration from independent studies (literature through 2026; verify per model; search for newer)
Strong: protein models recover amino-acid chemistry and contacts from sequence; protein LM
likelihoods track mutation effects; functional protein design. Weaker: perturbation prediction
(linear/mean baselines match or beat foundation models in several tests, some exceptions under
calibrated metrics); single-cell embeddings (Geneformer and scGPT zero-shot did not beat simple
baselines; logistic regression rivalled scBERT; parameter-free representations matched them);
personal expression from DNA; point mutations (AlphaFold2); clinical use (AlphaMissense
discordance; most RNA LMs did not beat one-hot for secondary structure once close relatives were
removed); multi-omics (no uniform advantage across 23 methods). Scale is not a cure-all; the field
is early (observe-and-classify, not mechanism).

## 7. Agents and hybrids
An agent is an LLM that plans multi-step analysis and calls tools; it inherits the limits of the
model it relies on. Ask how the biological model is combined: as a tool, as text training data,
as an encoder, or as a verifier. Warn: tool access is not reliance; written reasoning is not
guaranteed faithful; check for controls that isolate the biological model's contribution;
agent benchmarks mostly test general bioinformatics.

## 8. Peer sheet
Protein: ESM2/ProtTrans (20 amino acids, fill-in-blank); SaProt/ESM3 (add structure tokens);
ProGen2 (next-token generator); Ankh; EVE/AlphaMissense/popEVE (variant effect); AlphaFold.
DNA/RNA: Nucleotide Transformer (6-mers); DNABERT-2/GROVER (learned chunks); HyenaDNA/Caduceus/
Evo (single-letter, long input); Enformer/Borzoi/AlphaGenome (sequence to tracks); ChromBPNet;
scooby; GPN-MSA; RNA-FM/RiNALMo (noncoding RNA structure); Orthrus (mRNA, contrastive).
Single-cell/bulk/spatial/multi-omics: Geneformer (genes ranked by expression; magnitude discarded;
in-silico deletion); scGPT (gene + binned value); UCE (gene = protein ESM2 embedding, cross-species);
SCimilarity (contrastive atlas search); Nicheformer; BulkFormer; VirTues; GeneCompass; PINNACLE;
AIDO. Perturbation: CellOT, GEARS, State. LLM+biology: ChatNT, CellWhisperer, BioReason (encoders);
Biomni, Virtual Lab, Paper2Agent (agents); GeneAgent.

## 9. Analogy bank
Foundation model = refinery making one intermediate for many products. Self-supervised = hide part
and guess. Embedding = numeric fingerprint; similar things sit close. Token = a "word".
Transformer/attention = every word looks at every other (cost grows fast with length). Context
length = reader's window. Zero-shot = ask a trained reader cold. Probing = simple model on
fingerprints. Fine-tuning = keep training on a small labeled set. Autoregressive/masked = next
word / fill the blank. Contrastive = pull related together, push others apart. Baseline = a
deliberately simple method a fancy model must beat. Sparse autoencoder = re-expresses a
fingerprint as human-readable "feature switches". Model card = nutrition label. Extinct-language
decipherment = the review's master analogy. Niche colonization vs specialization = generalists
spread first, specialists fill the gaps.

## Limits of the framework
It is a way to ask better questions, not a scoring system. A model can be excellent inside its
boundary; the point is to know where it is. If a model fits no category, say so, place it as best
as possible, and explain what does not fit.
