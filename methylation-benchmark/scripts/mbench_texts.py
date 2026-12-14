# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
# Part of the CAB-aiSkills `methylation-benchmark` skill. Released under the
# CreativeCommons BY-NC-SA 4.0 International License.
# File Name: mbench_texts.py
"""Reusable explanation templates of the methylation benchmark report: metric definitions, figure and table
"how to read it" panels and the Methods & definitions page.

The texts are written once, independent of a particular dataset, and filled at report time with the run's arm names,
coverage threshold and scenario (placeholders such as ``{a}``, ``{b}``, ``{min_cov}``, ``{scenario}``). Edit wording
here; the dashboard code only attaches them. Every statement must stay true for any input the tool accepts: name
what is computed and how, give generic worked examples, and never quote a result of one particular run.

Placeholders available to every template (see :func:`context`):
    a, b            first arm pair (differences are always b - a)
    min_cov         coverage threshold for site-level methylation statistics (--minCov)
    n_ref           number of reference CpGs in the statistics universe (formatted)
    genome          reference genome label
    scenario        "pipeline" or "protocol"
    scenario_note   one sentence on what a difference means in this scenario
    paired_note     what a per-library difference means (pipeline) or why there is none (protocol)
"""

from __future__ import annotations

import html


class _Safe(dict):
    """format_map dictionary that leaves unknown placeholders visible instead of failing."""

    def __missing__(self, key):
        return "{" + key + "}"


def gene_layout_html(L: dict | None) -> str:
    """Describe the scaled gene-body layout (deepTools scale-regions style) of a run.

    Args:
        L (dict | None): meta["gene_profile"] (flank_bp, flank_bins, body_bins); None for runs before 0.2.0.

    Returns:
        str: HTML text.
    """
    if not L:
        return "TSS to TES scaled to equal bins of the gene length, with fixed-length flanks"
    kb, nf, nb = f"{L['flank_bp'] / 1000:g}", L["flank_bins"], L["body_bins"]
    return (f"laid out like deepTools <code>computeMatrix scale-regions</code> (Ram&iacute;rez et al. 2016): {kb} kb "
            f"upstream of the TSS in {nf} bins of {L['flank_bp'] / nf:g} bp (absolute distance), the body from TSS to TES "
            f"scaled to {nb} equal bins (each bin = 1/{nb} of that gene's length, so long and short genes are averaged "
            f"position by position), and {kb} kb downstream of the TES in {nf} bins like the upstream flank. Each bin is "
            f"drawn with the same width, so the body takes {nb}/{2 * nf + nb} of the axis (set with "
            f"<code>--geneFlank</code>, <code>--geneFlankBins</code>, <code>--geneBodyBins</code>)")


def context(meta: dict) -> dict:
    """Placeholder values of one run.

    Args:
        meta (dict): bench_data meta.

    Returns:
        dict: Placeholder name to (HTML-escaped) value.
    """
    pairs = meta.get("pairs") or [[meta["arms"][0], meta["arms"][-1]]]
    a, b = pairs[0]
    pipeline = meta["mode"] == "pipeline"
    rm = meta.get("reference_manifest", {})
    n_nuc = meta.get("n_cpg_nuclear") or rm.get("n_cpg_nuclear") or rm.get("n_cpg")
    ins = rm.get("inputs", {})
    src = {k: html.escape(str(ins.get(k, {}).get("path", "")).rsplit("/", 1)[-1]) or "not provided"
           for k in ("cgi", "rmsk", "gtf", "ccre", "fasta_fai")}
    return {"a": html.escape(a), "b": html.escape(b), "min_cov": meta.get("min_cov", 5),
            "src_cgi": src["cgi"], "src_rmsk": src["rmsk"], "src_gtf": src["gtf"], "src_ccre": src["ccre"],
            "src_fasta": src["fasta_fai"].removesuffix(".fai"),
            "n_ref": f"{n_nuc:,}" if isinstance(n_nuc, (int, float)) else "all", "genome": html.escape(str(rm.get("genome", ""))),
            "scenario": meta["mode"], "gene_layout": gene_layout_html(meta.get("gene_profile")),
            "scenario_note": ("Both arms processed the same sequencing reads, so every difference is caused by processing "
                              "(trimming, alignment, filtering, deduplication, methylation calling)." if pipeline else
                              "The arms are different libraries of the same biological samples, so differences mix "
                              "chemistry, library-to-library noise and sequencing depth."),
            "paired_note": ("Because both arms come from the same library, the per-library difference B - A isolates "
                            "the effect of processing." if pipeline else
                            "The arms are different libraries, so a per-library difference is not defined; compare "
                            "distributions per arm and the replicate agreement within each arm instead.")}


def fill(template: str, ctx: dict) -> str:
    """Fill a template with the run's placeholders (unknown placeholders are left as written)."""
    return template.format_map(_Safe(ctx))


# ----------------------------------------------------------------------------------------------- metric definitions
# key -> (source, definition, how to read a difference). source: "pipeline" = read from each pipeline's own output
# (definitions can differ between pipelines), "recomputed" = computed here identically for every arm from the
# projected CpG counts.
METRICS = {
    "raw_reads": ("pipeline", "Reads sequenced for the library, R1 + R2 (TwistBFX summary table; nf-core: 2 x the "
                  "reads processed by Trim Galore).",
                  "Must be 0 in a pipeline comparison (same FASTQ files). Anything else means the arms did not start "
                  "from the same reads."),
    "reads_after_trimming": ("pipeline", "Reads that entered the aligner after adapter and quality trimming.",
                             "Negative B - A: arm B's trimming removed more reads."),
    "trim_retention_pct": ("pipeline", "Reads entering alignment / sequenced reads x 100.", "Percentage points."),
    "mapped_reads": ("pipeline", "Primary alignments reported as mapped.", "Read count."),
    "mapping_rate_pct": ("pipeline", "Mapped reads as a percentage of the reads given to the aligner, as each pipeline "
                         "reports it: TwistBFX = its summary-table raw mapping rate (definition taken from the delivery, "
                         "not re-derived here); nf-core = samtools stats 'reads mapped' / 'raw total sequences' of the "
                         "aligned BAM. The denominators are not guaranteed to be identical.",
                         "Percentage points. Small differences often come from the aligner or from what counts as "
                         "mapped (for example supplementary alignments), not from data quality."),
    "properly_paired_pct": ("pipeline", "Reads aligned as a proper pair (orientation and insert size accepted by the "
                            "aligner) as a percentage of the reads entering alignment.",
                            "Percentage points; depends on the aligner's insert-size model."),
    "duplication_fraction": ("pipeline", "Picard MarkDuplicates PERCENT_DUPLICATION (fraction of reads that are "
                             "duplicates of another read pair).",
                             "Fraction units (0.01 = 1 percentage point). Differs when the arms align reads "
                             "differently or mark duplicates on different read sets."),
    "chrM_pct": ("pipeline", "Mapped reads on chrM / all mapped reads x 100.", "Percentage points."),
    "insert_size_mean": ("pipeline", "Mean insert (fragment) size of properly aligned pairs.",
                         "Base pairs; shorter in B means B trimmed more or kept shorter fragments."),
    "read_length_mean": ("pipeline", "Mean aligned read length after trimming.", "Base pairs."),
    "error_rate": ("pipeline", "samtools stats mismatch rate (mismatches / aligned bases). Not reported by every pipeline.",
                   "Fraction."),
    "mapq0_pct": ("pipeline", "Reads with mapping quality 0 (equally good elsewhere) as a percentage of reads.",
                  "Percentage points."),
    "delivered_depth": ("pipeline", "Mean sequencing depth as each pipeline reports it. TwistBFX: its "
                        "sequencing_depth column, used as delivered (definition not verified here). nf-core: computed "
                        "here as aligned bases of the BAM before deduplication / total length of all reference contigs "
                        "(including chrY and chrM).",
                        "x coverage. Not comparable across pipelines with different definitions; use the recomputed "
                        "mean CpG depth instead."),
    "delivered_cpg_meth_pct": ("pipeline", "Global CpG methylation as the pipeline reports it.",
                               "Percentage points; definitions differ (strand handling, filters). Use the recomputed "
                               "value to compare arms."),
    "noncpg_meth_pct": ("pipeline", "Methylation at non-CpG cytosines (CHG + CHH) as reported; a conversion proxy for "
                        "bisulfite and EM-seq, where unconverted cytosines read as methylated. For TAPS and 5-base "
                        "chemistry (which convert methylated rather than unmethylated cytosines) it is not a conversion "
                        "check; a pipeline that does not report it shows an empty cell.",
                        "Percentage points."),
    "n_ref_cpg_nuclear": ("recomputed", "Reference CpGs in the statistics universe: every CG of chr1-22 and chrX in "
                          "the reference, strands merged.", "The denominator of every CpG fraction below."),
    "mean_cpg_depth": ("recomputed", "Mean over all reference CpGs of depth = methylated + unmethylated reads "
                       "(CpGs without reads count as 0).",
                       "Reads. A lower value in B means B kept fewer informative reads per CpG (stricter filtering, "
                       "deduplication or trimming)."),
    "median_cpg_depth": ("recomputed", "Median CpG depth over all reference CpGs.", "Reads."),
    "cv_cpg_depth": ("recomputed", "Coefficient of variation of CpG depth = standard deviation / mean.",
                     "Lower = more even coverage."),
    "gini_cpg_depth": ("recomputed", "Gini coefficient of CpG depth over all reference CpGs: 1 - 2 x area under the "
                       "Lorenz curve (exact, no depth cap). 0 = every CpG has the same depth; 1 = all reads on one CpG.",
                       "Unitless; compare arms of the same library rather than against an absolute target. Gini rises when "
                       "many CpGs are uncovered (low input, shallow control libraries) and when duplicates or "
                       "amplification concentrate reads (Gini 1912; Lorenz 1905)."),
    "frac_depth_within_0.5x_2x_mean": ("recomputed", "Fraction of reference CpGs whose depth lies between half and twice "
                                       "the sample's mean CpG depth.", "Higher = more even."),
    "frac_cpg_ge1x": ("recomputed", "Fraction of reference CpGs with at least 1 read.", "Fraction units (0.01 = 1% of CpGs)."),
    "frac_cpg_ge3x": ("recomputed", "Fraction of reference CpGs with at least 3 reads.", "Fraction units."),
    "frac_cpg_ge5x": ("recomputed", "Fraction of reference CpGs with at least 5 reads.", "Fraction units."),
    "frac_cpg_ge10x": ("recomputed", "Fraction of reference CpGs with at least 10 reads (10x is the per-CpG depth used "
                       "by the ENCODE WGBS standard for replicate concordance).", "Fraction units."),
    "frac_cpg_ge15x": ("recomputed", "Fraction of reference CpGs with at least 15 reads.", "Fraction units."),
    "frac_cpg_ge20x": ("recomputed", "Fraction of reference CpGs with at least 20 reads.", "Fraction units."),
    "frac_cpg_ge30x": ("recomputed", "Fraction of reference CpGs with at least 30 reads.", "Fraction units."),
    "cpg_meth_weighted_pct": ("recomputed", "Read-weighted global CpG methylation = sum of methylated reads / sum of all "
                              "reads over the reference CpGs x 100. Deep CpGs weigh more.",
                              "Percentage points. -0.5 pp means B reports half a percentage point less methylation "
                              "genome-wide; look at the context figures for where it comes from."),
    "cpg_meth_sitemean_pct_ge5x": ("recomputed", "Mean of per-CpG methylation (beta) over CpGs with at least {min_cov} "
                                   "reads (--minCov) x 100. Every CpG weighs the same.", "Percentage points."),
    "cpg_meth_median_pct_ge10x": ("recomputed", "Median per-CpG methylation over CpGs with at least 10 reads x 100.",
                                  "Percentage points; moves in steps because betas are ratios of small integers."),
    "frac_low_lt0.2_ge10x": ("recomputed", "Of the CpGs with at least 10 reads, the fraction with beta < 0.2 "
                             "(unmethylated, for example CpG islands).", "Fraction units."),
    "frac_intermediate_0.2_0.8_ge10x": ("recomputed", "Of the CpGs with at least 10 reads, the fraction with beta from "
                                        "0.2 to 0.8 inclusive (partially methylated). The denominator is the CpGs at "
                                        "&ge;10x of that sample and arm, not all reference CpGs.",
                                        "Fraction units (0.01 = 1% of the CpGs at &ge;10x). It rises with biological "
                                        "heterogeneity (mixed cell types, imprinting, FFPE damage) and with sampling "
                                        "noise: at 10-15 reads a fully methylated CpG can still read 0.8. Libraries "
                                        "with very few CpGs at &ge;10x (spike-in controls) give unstable values."),
    "frac_high_gt0.8_ge10x": ("recomputed", "Of the CpGs with at least 10 reads, the fraction with beta > 0.8.", "Fraction units."),
    "chrX_to_autosome_depth": ("recomputed", "Mean CpG depth on chrX / mean CpG depth on chr1-22.",
                               "About 1 for female and 0.5 for male samples."),
    "chrY_to_autosome_depth": ("recomputed", "Mean CpG depth on chrY / mean CpG depth on chr1-22 (chrY is outside the "
                               "statistics universe).", "The denominator includes every chrY CpG, also unmappable ones, "
                               "so male samples lie well below 0.5 and female samples near 0; reads mis-mapped from X or "
                               "autosomes raise the female value. Sex is not taken from the design, so read the value per "
                               "library."),
    "chrM_mean_depth": ("recomputed", "Mean CpG depth on chrM.", "Reads; depends strongly on how each pipeline treats "
                        "multi-mapping and duplicate reads."),
    "chrM_meth_weighted_pct": ("recomputed", "Read-weighted CpG methylation on chrM. Mitochondrial DNA CpG methylation "
                               "is low in most reports, but its level is debated and nuclear mitochondrial insertions "
                               "(NUMTs) and multi-mapping reads change it, so it is only a rough plausibility check.",
                               "Percentage points; differences between arms mostly reflect how chrM and NUMT reads are "
                               "filtered."),
    "projection_off_reference_calls": ("recomputed", "Methylation calls whose position is not a CpG of the reference "
                                       "(dropped).", "Should be 0 or tiny; many = wrong genome build or coordinate base."),
    "projection_other_contig_calls": ("recomputed", "Calls on contigs outside the reference index (alt, decoy, spike-in "
                                      "genomes; dropped).", "Informational."),
}

SOURCE_LABEL = {"pipeline": "pipeline output", "recomputed": "recomputed identically"}


def metric_glossary(columns: list[str], labels: dict[str, str]) -> str:
    """HTML table defining the given metric columns.

    Args:
        columns (list[str]): Metric column names in display order.
        labels (dict[str, str]): Column -> display label.

    Returns:
        str: HTML.
    """
    rows = []
    for c in columns:
        if c not in METRICS:
            continue
        src, how, read = METRICS[c]
        rows.append(f"<tr><td><b>{html.escape(labels.get(c, c))}</b></td><td>{SOURCE_LABEL[src]}</td><td>{how}</td><td>{read}</td></tr>")
    return ("<table><tr><th>Metric</th><th>Source</th><th>How it is calculated</th><th>Unit and how to read a "
            "difference</th></tr>" + "".join(rows) + "</table>")


# ----------------------------------------------------------------------------------------------- tables
TABLES = {
    "arm_summary": """
<h4>What the table shows</h4>
<p>One row per metric. <b>{a} median</b> and <b>{b} median</b> are medians over the biological samples
(rows with ROLE = sample; control libraries and INCLUDED = no rows are left out). <b>Median B - A</b> is the median of
the per-library differences (value in {b} minus value in {a} for the same library), which is not the same as the
difference of the two medians. <b>B &gt; A</b> counts in how many libraries {b} is higher. <b>Source</b> says
whether the metric was read from each pipeline's own output (definitions may differ between pipelines) or recomputed
here identically for both arms from the CpG counts.</p>
<p>{paired_note}</p>
<h4>Why a figure point can be far from the table value</h4>
<p>The figures below the table show every library, including control libraries (open circles, dotted lines). Control
libraries (ROLE = control_library in the design; spike-in standards or shallowly sequenced reference DNA) usually have
only a small fraction of the reads of a sample, so their CpG metrics rest on few covered CpGs and can be extreme; they
do not enter the medians. Read the paired-difference figure (F01b) next to the
<b>Median B - A</b> column: its black bars are exactly those values.</p>
<div class="eg"><b>Example (illustrative numbers).</b> Intermediate CpGs 0.2-0.8: A median 0.2318, B median 0.2331, Median B - A +0.0014 and
B &gt; A in 10/11 means B classifies about 0.14% more of the well-covered CpGs as partially methylated in almost every
library: a consistent but tiny shift.</div>
<h4>Metric definitions</h4>
{glossary}
""",
    "sample_arm_metrics": """
<p>One row per library and arm with every metric (column groups can be shown or hidden). Library metrics are each
pipeline's own numbers mapped to common names; CpG metrics are recomputed identically from the projected counts on
the {n_ref} nuclear reference CpGs (chr1-22, X; strands merged).</p>
<h4>Metric definitions</h4>
{glossary}
""",
    "metric_deltas": """
<p>Long format: for each library, arm pair and metric, the value in A, in B, the difference B - A (in the unit of the
metric: percentage points for %, fraction units for fractions) and the ratio B / A. Filter by metric to see the
spread behind a row of the Arm summary.</p>
""",
    "coverage_agreement": """
<h4>Columns</h4>
<ul>
<li><b>Mean depth A / B</b>: mean CpG depth over all reference CpGs.</li>
<li><b>Median depth ratio B/A</b>: median over CpGs covered by both arms of depth B / depth A (1 = same depth).</li>
<li><b>Depth r (log)</b>: Pearson correlation of log(1 + depth) between the arms over CpGs covered by at least one
read in either arm; it shows whether the same CpGs are deep or shallow in both.</li>
<li><b>Both / A only / B only / Neither (&ge;1x, &ge;10x)</b>: counts of reference CpGs reaching the threshold in both
arms, one arm only, or neither. They add up to the number of reference CpGs.</li>
<li><b>Identical calls (&ge;1x)</b>: of the CpGs with at least one read in both arms, the fraction with exactly the
same methylated and unmethylated read counts.</li>
</ul>
<div class="eg"><b>How to read it.</b> In a pipeline comparison, many "B only" CpGs mean B keeps reads that A discards
(for example multi-mapping or overlapping-mate reads); identical calls well below 1 mean the arms count reads
differently even where both cover the CpG. In a protocol comparison, identical calls are expected to be near 0
because the reads differ.</div>
""",
    "pairwise_concordance": """
<p>Per library, statistics over the CpGs with at least 10 reads in both arms, in beta units (0-1; 0.01 = 1
percentage point).</p>
<ul>
<li><b>Pearson r</b>: linear association; insensitive to a constant shift or scale difference.</li>
<li><b>Spearman rho</b>: rank correlation (random subsample of 2 M CpGs).</li>
<li><b>Lin's CCC</b> = 2 cov(A,B) / (var A + var B + (mean A - mean B)<sup>2</sup>) (Lin 1989): agreement with the
identity line; it is lowered by any shift or scale difference, so it is always &le; |r|.</li>
<li><b>MAE</b> = mean |B - A|: the typical size of a per-CpG difference; <b>RMSE</b> weighs large differences more.</li>
<li><b>Mean diff. B-A</b>: systematic shift; negative = B reports less methylation.</li>
<li><b>|diff| &gt; 0.2</b>: fraction of CpGs differing by more than 20 percentage points.</li>
<li><b>Discordant (|z| &gt; 3.29)</b>: fraction of CpGs whose difference exceeds binomial sampling noise (two-proportion
z-test with pooled proportion, nominal two-sided p &lt; 0.001 per CpG, no multiple-testing correction; Fleiss et al.
2003), split by which arm is higher. See the Discordant CpGs figure for why the rate is not a calibrated error rate.</li>
</ul>
<div class="eg"><b>Example (illustrative numbers).</b> r = 0.997, CCC = 0.997, MAE = 0.008, mean diff. -0.003: the arms agree almost
perfectly, B is on average 0.3 percentage points lower, and a typical CpG differs by less than 1 point. r = 0.99 with
CCC = 0.95 would instead flag a systematic shift or compression even though the ranking of CpGs is preserved.</div>
""",
    "concordance_by_threshold": """
<p>The same agreement statistics as above, recomputed for CpGs with at least k reads in both arms for each k in the
<b>Min. coverage</b> column (k = 1, 3, 5, 10, 15, 20 and 30). Rows with Depth-matched = true were computed after binomially thinning the deeper arm's
reads to the shallower arm's mean depth (only with --depthMatch).</p>
<div class="eg"><b>How to read it.</b> Agreement normally rises with k because sampling noise falls as 1/sqrt(depth).
If it stops rising at high k, the remaining disagreement is systematic (processing or chemistry), not noise.</div>
""",
    "context_summary": """
<p>Per genomic-context class: reference CpGs in the class, then per arm the median over biological samples of the
class methylation (mean beta over CpGs with &ge; {min_cov} reads, x 100), the relative depth (class mean depth / genome
mean depth; 1 = no coverage bias) and the fraction of class CpGs at &ge;10x. The <b>B - A</b> column is the difference
of the two methylation medians in percentage points.</p>
<p>Classes are exclusive within a family (definitions and sources in Methods &gt; Genomic context): CpG island &gt;
shore (0-2 kb) &gt; shelf (2-4 kb) &gt; open sea; gene structure by priority promoter (TSS -1 kb to +500 bp) &gt; 5'UTR
&gt; 3'UTR &gt; CDS &gt; other exon &gt; intron &gt; upstream 1-5 kb &gt; intergenic; RepeatMasker class
(<i>other_repeat</i> = every repeat class not listed separately, for example rRNA, tRNA, snRNA, scRNA, srpRNA, RC,
Retroposon (SVA) and Unknown); ENCODE cCRE class (PLS = promoter-like, pELS = proximal enhancer-like, dELS = distal
enhancer-like signature); CpG density = number of other CpGs within &plusmn;50 bp, the CpG itself not counted (0 = no
other CpG in that window); singleton = no other CpG within &plusmn;10 bp (Liu et al. 2021). Families overlap each other
(a CpG is in one class of every family), so do not add rows across families. The <b>B - A</b> column is a difference
of medians, not the median of paired differences used in the Arm summary; the paired per-class shift is in the
Agreement by context table.</p>
""",
    "context_concordance": """
<p>Agreement statistics of the arm pair computed separately inside each context class (CpGs with &ge;10 reads in both
arms; classes with fewer than 100 such CpGs are omitted), median over biological samples. The family <i>ctcf_bound</i>
splits CpGs into those inside a cCRE whose ENCODE label includes CTCF-bound (1) and all others (0). A class with a large
|mean diff| has a systematic shift; a class with a high MAE but mean diff near 0 has scatter in both directions
(typical for repeats where mapping differs).</p>
""",
    "replicate_concordance": """
<p>Pairs of biological replicates of the same group (GROUP column of the design) processed by the same arm, CpGs with
&ge;10x in both replicates. Groups with a single biological sample have no pair and do not appear. The ENCODE WGBS
standard asks for replicate Pearson r &ge; 0.8 at CpGs with &ge;10x. This is the yardstick for arm-vs-arm agreement: two arms cannot be expected to agree
better than two replicate libraries processed the same way.</p>
<div class="eg"><b>How to read it (illustrative numbers).</b> If replicate r is 0.96 in both arms while arm-vs-arm r is 0.997, the arms differ
far less than libraries do. If one arm has clearly lower replicate r, it adds noise.</div>
""",
    "mbias_summary": """
<p>For each library and arm, the largest deviation (percentage points) of per-position CpG methylation from the
median of the read interior (positions 21 to read length - 20), counting only the read positions the pipeline kept for
methylation calling and with more than 1000 calls. <b>Inclusion bounds</b> are the first/last kept positions per
strand (OT, OB) as [R1 first, R1 last, R2 first, R2 last] (MethylDackel style, 1-based, 0 = no limit). TwistBFX: the
bounds of its MethylDackel extraction; nf-core/methylseq (TAPS): the per-library trims that rastair mbiasparser derived
and the pipeline passed to rastair call, converted from "bases trimmed" to first/last kept position.</p>
<p>There is no published cut-off for this value. Read it as a comparison: a few pp is the normal wobble of the read
interior, while tens of pp mean that strongly biased read ends (end repair, adapter remnants) are still inside the
bounds and enter the methylation calls. Look at the M-bias figure to see which positions are responsible.</p>
""",
}

# ----------------------------------------------------------------------------------------------- figures
FIGURES = {
    "F01": """
<h4>What is plotted</h4>
<p>One panel per summary metric (unit in the panel title). Each point is a library in one arm. In a pipeline
comparison grey lines join the two arms of the same library (dotted for control libraries); in a protocol comparison
boxes summarise the biological samples of each arm.</p>
<h4>How to read it</h4>
<p>Parallel flat lines mean both arms report the same value for every library. Lines that all tilt the same way show a
systematic processing difference; a single steep line points to one library. The y-axis is shared by all libraries,
so small but consistent differences can look flat when one library (often a control) is far away: use F01b for the
differences themselves.</p>
<p>Control libraries (open black circles; ROLE = control_library in the design) are spike-in standards (for example
lambda or pUC19 DNA) or reference DNA sequenced far more shallowly than the samples. Their CpG metrics rest on few
covered CpGs and are not comparable with biological samples. They are left out of every median in the tables.</p>
""",
    "F01b": """
<h4>What is plotted</h4>
<p>For every metric, one point per library = value in {b} minus value in {a} for the same library, in the unit of the
metric (percentage points for %, fraction units for fractions, reads, bp). The black bar is the median over biological
samples and equals the <b>Median B - A</b> column of the Arm summary. Dashed line = no difference. Colour = replicate
group; open circles = control libraries (not in the median).</p>
<h4>How to read it</h4>
<ul><li>All points on one side of the dashed line: a systematic effect of processing on every library.</li>
<li>Points spread on both sides around 0: no consistent effect; library-specific noise.</li>
<li>One colour apart from the others: the effect depends on the sample type (for example FFPE or low input).</li></ul>
<div class="eg"><b>Example (illustrative numbers).</b> Global CpG methylation with all points between -0.5 and -0.6 pp: {b} reports about half
a percentage point less methylation than {a} for every library, which is consistent and tiny next to typical
biological differences (several pp). Mean CpG depth spread from -0.3 to +0.1 reads: no meaningful effect.</div>
<p>Only drawn in pipeline mode: in a protocol comparison the arms are different libraries, so there is no per-library
difference.</p>
""",
    "F02": """
<h4>What is plotted</h4>
<p>For each library, the fraction of the {n_ref} reference CpGs (y) that have at least k reads (x), one line per arm.
The curve starts near the fraction of CpGs covered at all and falls as k increases.</p>
<h4>How to read it</h4>
<p>A curve shifted right = deeper coverage; a steeper drop = more even coverage around the mean depth; a lower start =
CpGs that are never covered (unmappable or filtered). Read off the y value at k = 10 to get the "CpGs &ge;10x" metric.</p>
<div class="eg"><b>Example (illustrative numbers).</b> If at k = 30 arm A covers 0.72 and arm B 0.70 of CpGs while both reach 0.94 at k = 10,
B has slightly fewer very deep CpGs (for example after stricter duplicate removal) but the same usable coverage.</div>
""",
    "F03": """
<p>For each library, the reference CpGs split into four groups at the threshold (1 read left, 10 reads right): covered
in both arms (green), in {a} only (blue), in {b} only (orange), in neither (grey). The bars add to 1.</p>
<div class="eg"><b>How to read it.</b> A visible blue or orange part means one arm reaches CpGs the other does not,
which is where their results cannot be compared at all. In pipeline mode this comes from different read filters
(multi-mapping, MAPQ, duplicates, overlap clipping); in protocol mode also from chemistry-specific coverage bias.</div>
""",
    "F04": """
<p>For each library, the distribution of per-CpG methylation (beta) at CpGs with &ge;10 reads, in 50 bins of 0.02,
log y-axis, arms overlaid. The y value is the percentage of that library's CpGs at &ge;10x (in that arm) falling in the
bin, so the bins of one curve add up to 100%. Mammalian methylomes are bimodal: a peak near 0 (CpG islands, active promoters) and a larger
peak near 0.8-1 (most of the genome); the valley between them is the intermediate fraction.</p>
<div class="eg"><b>How to read it.</b> Overlapping curves = both arms report the same methylome shape. A curve that is
higher in the valley reports more intermediate CpGs (more noise or more heterogeneity); a peak moved left reports
lower methylation of methylated CpGs (for example incomplete conversion handling or over-trimming differences).</div>
""",
    "F05": """
<h4>What is plotted</h4>
<p>For each library, a 2D histogram of per-CpG methylation: {a} on x, {b} on y, CpGs with &ge;10 reads in both arms,
50 x 50 bins. Colour = number of CpGs in the bin on a log scale (same scale in every panel; white = no CpG). The dashed
line is the identity: a CpG on it got the same value in both arms. The panel title gives Pearson r, the mean absolute
difference (MAE, beta units) and the number of CpGs.</p>
<h4>How to read it</h4>
<ul><li>A bright, narrow diagonal: most CpGs agree; the width of the diagonal shows the per-CpG scatter.</li>
<li>Mass above the diagonal = {b} higher; below = {a} higher. A diagonal that bends away from the dashed line marks a
level-dependent bias (see the Bland-Altman figure).</li>
<li>Bright corners at (0,0) and (1,1): the unmethylated and fully methylated CpGs, which dominate every methylome.</li>
<li>Horizontal or vertical lines of brighter bins at simple fractions (0.5, 0.33, 0.67) are expected: betas are ratios
of small integers, so values such as 5/10 are common.</li></ul>
<div class="eg"><b>Example (illustrative numbers).</b> r = 0.997 with a sharp diagonal is a near-identical result. A low-input or FFPE library
often has a wider diagonal (r around 0.98-0.99) because fewer unique reads per CpG make each beta noisier in both arms.
A control library with only a few thousand CpGs shows isolated bins, and its r is not comparable.</div>
""",
    "F06": """
<p>Pearson r (left), mean absolute difference (middle) and the number of shared CpGs (right) as the minimum depth
required in both arms (x) increases. Statistics are computed at k = 1, 3, 5, 10, 15, 20 and 30 reads only; the lines
join those points. One line per library, colour = replicate group.</p>
<div class="eg"><b>How to read it.</b> Agreement rises and MAE falls with depth because each beta becomes less noisy;
the CpG count falls because fewer CpGs reach the threshold. Where the curves flatten, the remaining disagreement is
systematic. Choose a working threshold where agreement is close to its plateau while enough CpGs remain (often 10x).
If a library's curves sit below the others at every depth, the disagreement is specific to that library.</div>
""",
    "F07": """
<h4>What is plotted</h4>
<p>A binned-quantile variant of the Bland-Altman plot (Bland and Altman 1986), per library. The classical plot shows
every pair as a point with the mean difference and limits of agreement (mean &plusmn; 1.96 SD); with tens of millions of
CpGs per library this figure summarises the same axes by quantiles instead, and draws no limits of agreement. For every
CpG with &ge;10 reads in both arms, the x value is the mean of the
two betas, (A + B) / 2, and the y value is the difference B - A, with B = {b} and A = {a}. The CpGs are grouped into
20 equal bins of the mean (0-0.05, 0.05-0.1, ...). In each bin the figure shows:</p>
<ul><li><b>black line</b>: the median difference;</li>
<li><b>dark band (25-75%)</b>: the middle half of the CpGs in the bin, from the 25th to the 75th percentile of the
difference;</li>
<li><b>light band (5-95%)</b>: the middle 90%, from the 5th to the 95th percentile;</li>
<li><b>dashed grey line</b>: no difference.</li></ul>
<h4>How to read it</h4>
<ul><li><b>Median on 0, symmetric bands</b>: no systematic bias at that methylation level; band width = per-CpG
disagreement.</li>
<li><b>Median or bands below 0</b>: {b} reports lower methylation than {a} at CpGs of that level; above 0 = higher.</li>
<li><b>Bias that changes with x</b> (for example negative at intermediate levels and 0 at the extremes): a
level-dependent bias, as from differences in read filtering or in how partially methylated reads are counted.</li>
<li><b>Narrow at both ends, widest in the middle</b>: expected. A beta cannot go below 0 or above 1, and binomial
sampling noise is largest at 0.5, so CpGs near 0 or 1 can only differ a little.</li>
<li><b>Median exactly on 0 with a band on one side only</b>: at least half of the CpGs got identical values (common
in pipeline mode because both arms used the same reads), and the remaining CpGs differ in one direction.</li></ul>
<div class="eg"><b>Worked examples.</b>
(1) In the bin with mean beta 0.20-0.25, a dark band from -0.02 to 0 means half of those CpGs are reported 0 to 2
percentage points lower by B, and a light band reaching -0.11 means 1 in 20 is more than 11 points lower.
(2) With 30 reads at a CpG, one methylated read fewer changes beta by 1/30 = 0.033, so differences of a few hundredths
are what dropping or adding single reads produces.
(3) A median line sitting at +0.05 across the whole range would mean B reports 5 points more methylation everywhere:
a calibration-type difference that also lowers Lin's CCC but not Pearson r.</div>
<p>All biological samples share one y-axis, so band widths can be compared directly between panels. Control libraries
follow in their own row(s) with a separate shared y-axis, because their few covered CpGs give much wider bands.
Reference: Bland and Altman 1986 (full citation under Methods &gt; References).</p>
""",
    "F08": """
<p>For each library, the percentage of CpGs (&ge;10 reads in both arms) whose methylation differs more than binomial
sampling explains: two-proportion z-test with the pooled beta, |z| &gt; 3.29 (p &lt; 0.001 per CpG). Bars to the right
= {b} higher, to the left = {a} higher.</p>
<div class="eg"><b>How to read it.</b> The test is a per-CpG screen, not a calibrated error rate: no multiple-testing
correction is applied, and the normal approximation is rough at 10-20 reads. Under its own assumptions (independent
reads, no real difference) about 0.1% of CpGs would pass by chance. In protocol mode the reads are independent, so
clearly more than 0.1% marks a systematic difference. In pipeline mode the arms share most reads, the null is
violated in the conservative direction and the expected rate is far below 0.1%; there, compare the two directions
(A higher vs B higher) and the samples with each other rather than the absolute rate. A flagged CpG differs although
both arms saw mostly the same molecules, which points to read filtering or calling differences.</div>
""",
    "F09": """
<p>Left: Pearson correlation of per-CpG methylation between every library x arm profile (biological samples), at
CpGs covered &ge;10x in all of them. The colour scale runs from the 2nd percentile of all correlations to 1, so one
very different sample can compress the differences among the others. Middle and right: principal component analysis of
the same matrix (up to 2 M random CpGs, centred per CpG); colour = arm, shape = replicate group; the axis titles give
the variance explained. The arms are drawn as concentric markers of decreasing size, so a library whose two arms
coincide (the usual case in pipeline mode) shows as a ring around a dot. The heatmap prints r in every cell (up to 24
profiles), so small differences remain readable when one sample sets the colour scale.</p>
<div class="eg"><b>How to read it.</b> If processing matters less than biology, the two arms of each library sit on top
of each other and replicate groups separate. If the arms form two separate clouds, the arm effect is larger than the
differences between libraries, which would bias any analysis that mixes arms. One very different sample (for example
FFPE tissue) often takes PC1 alone; then read PC2 vs PC3.</div>
""",
    "F10": """
<p>Each point is a pair of biological replicates (same GROUP) processed by the same arm: Pearson r (left) and MAE
(right) at CpGs with &ge;10 reads in both replicates. Arms side by side within each group, points jittered
horizontally. Groups with a single biological sample have no pair and are not shown.</p>
<div class="eg"><b>How to read it.</b> Overlapping points = both arms reproduce replicates equally well. An arm with
lower r or higher MAE adds noise. Compare these values with arm-vs-arm agreement: replicate disagreement includes
biology and library noise, so arm-vs-arm agreement on the same reads is normally much higher.</div>
""",
    "F11": """
<p>Bars = median over biological samples of the mean CpG methylation (mean beta over CpGs with &ge; {min_cov} reads in
that sample, x 100) in each context class; one bar per arm. Markers = individual biological samples, coloured and shaped
by replicate group and jittered horizontally; replicates with near-identical values form a tight cluster rather than
one dot. Control libraries are not shown. Panels are the context families; every CpG belongs to exactly one class of
each family:</p>
<ul><li><b>CpG island neighbourhood</b>: island (UCSC cpgIslandExt), shore = within 2 kb of an island, shelf = 2-4 kb,
open sea = further away.</li>
<li><b>Gene structure</b> (GENCODE basic transcripts): one class per CpG by priority promoter_1kb (TSS -1 kb to +500
bp) &gt; utr5 &gt; utr3 &gt; cds &gt; exon_other &gt; intron &gt; upstream_1to5kb (TSS -5 to -1 kb) &gt; intergenic.</li>
<li><b>Repeat class</b> (RepeatMasker): none = outside any repeat; other_repeat = every class not listed separately
(rRNA, tRNA, snRNA, scRNA, srpRNA, RC, Retroposon/SVA, Unknown).</li>
<li><b>Regulatory element</b> (ENCODE SCREEN cCREs): PLS promoter-like, pELS proximal enhancer-like, dELS distal
enhancer-like, CTCF-only, DNase-H3K4me3, none = outside any cCRE. cCREs are a registry pooled over many cell types,
not elements active in these samples.</li>
<li><b>Local CpG density</b>: the number of <i>other</i> CpGs within &plusmn;50 bp of the CpG; the CpG itself is not
counted, so 0 means no other CpG in the 101-bp window around it, and 11+ is typical of CpG islands.</li>
<li><b>CpG neighbour</b>: singleton = no other CpG within &plusmn;10 bp, as defined by Liu et al. (2021) for comparing
methylation callers; non-singleton = at least one.</li></ul>
<div class="eg"><b>How to read it.</b> Expected biology: islands and active promoters (PLS) low, open sea, gene bodies
and most repeats high, methylation falling with CpG density. Bars of the two arms that differ in one class only show
where a processing or chemistry difference acts (repeats and satellites are the usual suspects, because mapping of
multi-copy reads differs).</div>
""",
    "F12": """
<p>Relative depth per context class = mean CpG depth in the class (all CpGs, including uncovered ones) / mean CpG
depth over all nuclear CpGs of that sample; 1 (dashed line) = no coverage bias. Bars = median of biological samples,
markers = samples by replicate group (classes as in the methylation-by-context figure).</p>
<div class="eg"><b>How to read it.</b> Bisulfite libraries typically under-cover CpG-rich regions (islands, high
density) because conversion degrades DNA and amplification favours AT-rich fragments (Olova et al. 2018); enzymatic
and TAPS libraries are flatter (Vaisvila et al. 2021; Liu et al. 2019). In a pipeline comparison differences come from filters: an arm that drops multi-mapping reads shows lower
relative depth in satellites and other repeats.</div>
""",
    "F13": """
<p>Heatmaps of libraries (rows) by context classes (columns, named family:class), CpGs with &ge;10 reads in both arms
(classes with &ge;100 such CpGs). Left: mean signed difference {b} - {a} in beta units; red = {b} higher, blue = {a} higher, white = no
shift; the colour scale is symmetric around 0. Right: mean absolute difference (MAE); light = agreement, dark = large
per-CpG disagreement in either direction.</p>
<div class="eg"><b>How to read it.</b> A blue column (for example a repeat class at -0.04) means {b} reports 4 points
less methylation in that class in every library. A dark MAE column with a white signed column means the arms scatter
in both directions there (typical for multi-copy repeats). A row that differs from the others points to one library
(for example FFPE).</div>
""",
    "F14": """
<p>Metaprofiles: mean CpG methylation (mean beta over CpGs with &ge; {min_cov} reads) in distance bins around
annotated features. Each CpG is assigned to its <i>nearest</i> feature only: TSSs of GENCODE basic transcripts (&plusmn;5
kb, 100 bp bins, strand-oriented so negative = upstream), CpG-island centres (&plusmn;5 kb, 100 bp) and centres of cCREs
labelled CTCF-bound by ENCODE (&plusmn;2 kb, 50 bp). Gene bodies: the longest basic transcript per gene, {gene_layout}.
A CpG inside a gene body is counted for that body only (where bodies overlap, the gene that starts first); a CpG
outside every body is counted in the flank of the nearest TSS or TES. Line = mean of the replicate group, band = range across replicates (no band for a
group of one), one colour per arm; in pipeline mode the arm lines usually overlap completely (see the difference
profile).</p>
<div class="eg"><b>How to read it.</b> The expected shapes are a deep dip at TSS and island centres, a narrower dip at
CTCF sites (CTCF binding is associated with low local methylation; the cCRE label means CTCF signal in at least one
ENCODE biosample, not necessarily in these samples) and high gene-body methylation. Arms whose lines overlap report the
same pattern; use F14b to see small differences.</div>
""",
    "F14b": """
<p>The difference {b} - {a} of the methylation metaprofiles, in percentage points, one line per library; 0 = the arms
report the same level at that position.</p>
<div class="eg"><b>How to read it.</b> A flat line near 0 everywhere: the arms agree along these features. A dip only at
the TSS or island centre means the difference is concentrated in low-methylation regions (for example handling of
partially converted reads); a constant offset along the gene body mirrors the global shift.</div>
""",
    "F15": """
<p>As the methylation profiles, for depth: mean depth of all CpGs in each bin (including CpGs without reads; no
coverage threshold) relative to the sample's genome-wide mean CpG depth (1 = average).</p>
<div class="eg"><b>How to read it.</b> A coverage dip at TSS and island centres is the GC/CpG-rich under-representation
typical of bisulfite libraries; a pipeline difference shows as one arm's line lying lower in a region where it
discards more reads.</div>
""",
    "F16": """
<p>Read-weighted CpG methylation per chromosome (sum of methylated reads / sum of reads on that chromosome) in {b}
minus {a}, in percentage points, one bar per biological sample.</p>
<div class="eg"><b>How to read it.</b> Bars of similar height on every autosome mirror the global shift. A chromosome
that stands out in all samples (for example one with large satellite or segmental-duplication arrays) points to
mapping differences in repetitive DNA. chrY in female samples and chrM depend almost entirely on how mis-mapped and
organellar reads are treated, so large values there are rarely biological.</div>
""",
    "F17": """
<p>M-bias (Hansen et al. 2012): CpG methylation per read position, per strand (OT original top, OB original bottom)
and read (R1, R2), one line per library coloured by replicate group (control libraries grey and dashed), one row per
arm; all panels share one y-axis. Dotted vertical lines = first and last read positions each pipeline kept for
methylation calling, one line per distinct position (darker = shared by more libraries). Curves come from each pipeline's own M-bias report (TwistBFX: MethylDackel mbias; nf-core/methylseq TAPS:
rastair mbias) and count all read positions, also those later excluded. Control libraries usually sit at a different
level (their DNA has a different methylation), and a sample of very different tissue is offset as a whole.</p>
<div class="eg"><b>How to read it.</b> A flat line = no position-dependent bias. Read ends often rise or fall because
end repair fills in unmethylated (or for TAPS, unmodified) cytosines and adapters may remain; such positions should lie
outside the dotted bounds. Deviations inside the bounds enter the methylation calls (see the M-bias table).</div>
""",
}


def figure_explain(stem: str, ctx: dict) -> str | None:
    """Explanation of one figure, chosen by its stem prefix (F01b before F01)."""
    pre = stem.split("_")[0]
    key = pre if pre in FIGURES else pre[:3]
    t = FIGURES.get(key)
    return fill(t, ctx) if t else None


def table_explain(csv: str, ctx: dict, glossary: str = "") -> str | None:
    """Explanation of one table, chosen by its CSV export stem."""
    t = TABLES.get(csv)
    return fill(t.replace("{glossary}", glossary), ctx) if t else None


# ----------------------------------------------------------------------------------------------- methods
METHODS = [
    ("Scenario and design", """
<p>This run is a <b>{scenario}</b> comparison. {scenario_note}</p>
<ul><li><b>Pipeline mode</b>: the same libraries (the same FASTQ files) processed by two or more pipelines or settings.
Statistics are paired per library; any difference is a processing effect.</li>
<li><b>Protocol mode</b>: different libraries or chemistries (for example EM-seq vs WGBS) of the same biological
samples. Differences combine chemistry, library noise and depth; replicate agreement within each arm and optional
depth matching put the arm-vs-arm agreement in context.</li></ul>
<p>The design sheet has one row per sample and arm (ARM, SAMPLE_KEY, SAMPLE_ID, GROUP, LABEL, ROLE, INCLUDED, adapter
and input paths). ROLE = control_library marks spike-in or standard libraries: they are shown in figures but left out
of medians, cross-sample, replicate and context statistics. Differences are always reported as B - A for the pair
(A, B); with --referenceArm the reference is A.</p>"""),
    ("Common CpG universe and counts", """
<p>Every arm's methylation calls are projected onto one reference CpG index built from the genome FASTA ({genome}):
every CG dinucleotide of the primary chromosomes. Strands are merged: a call on the G of a CpG (minus strand) is added
to the C of the same CpG, so each CpG has one methylated count M and one unmethylated count U. Calls that are not at a
reference CpG are counted and dropped. Statistics use the nuclear universe of chr1-22 and chrX ({n_ref} CpGs); chrY
and chrM are reported separately.</p>
<ul><li>depth = M + U; beta = M / depth (0-1; 1 = fully methylated); in TAPS and 5-base chemistry the delivered
modification calls are used in the same way.</li>
<li>read-weighted methylation = &Sigma;M / &Sigma;depth (x 100 for %); site-mean methylation = mean beta over CpGs with
depth &ge; {min_cov} (the --minCov value).</li>
<li>Thresholds on beta (0.2, 0.8, |difference| 0.2) use a tolerance of 10<sup>-6</sup> so that exact ratios such as
6/10 - 4/10 are not moved across a threshold by floating-point rounding.</li></ul>
<p>Library metrics (reads, mapping, duplication, insert size, delivered depth and methylation) are read from each
pipeline's own reports and mapped to common names; their definitions can differ between pipelines. All CpG metrics are
recomputed here identically for every arm.</p>"""),
    ("Coverage", """
<ul><li><b>Fraction of CpGs &ge; k reads</b>: CpGs with depth &ge; k / all reference CpGs in the universe.</li>
<li><b>Coefficient of variation</b> = standard deviation / mean of CpG depth over all reference CpGs.</li>
<li><b>Gini coefficient</b> of CpG depth = 1 - 2 x (area under the Lorenz curve of depth), computed exactly over the
distinct depth values (0 = perfectly even, 1 = all reads on one CpG; Gini 1912, Lorenz 1905).</li>
<li><b>Shared and arm-specific CpGs</b>: CpGs reaching the threshold in both arms, one arm or neither.</li>
<li><b>Depth agreement</b>: median of depth B / depth A over CpGs with &ge;1 read in both arms, Pearson r of log(1 +
depth) over CpGs with &ge;1 read in either arm, and the fraction of CpGs (&ge;1 read in both) with identical counts.</li>
<li><b>Coverage thresholds</b>: k = 1, 3, 5, 10, 15, 20, 30 reads for the threshold curves; 10 reads (the depth of the
ENCODE WGBS replicate standard) for headline site-level statistics; {min_cov} reads (--minCov) for site-mean
methylation, context methylation and methylation profiles.</li></ul>"""),
    ("Site-level agreement", """
<p>For CpGs with depth &ge; k in both arms (k = 10 for the headline statistics, k = 1-30 for the threshold curves),
with a = beta in A and b = beta in B:</p>
<ul><li>Pearson r = cov(a, b) / (sd a x sd b).</li>
<li>Spearman rho on a seeded random subsample of 2,000,000 CpGs.</li>
<li>Lin's concordance correlation coefficient CCC = 2 cov(a, b) / (var a + var b + (mean a - mean b)<sup>2</sup>)
(Lin 1989, Biometrics 45:255-268): 1 only if all points lie on the identity line.</li>
<li>MAE = mean |b - a|; RMSE = sqrt(mean (b - a)<sup>2</sup>); mean signed difference = mean (b - a);
fraction with |b - a| &gt; 0.2.</li>
<li><b>Bland-Altman</b> summary, binned-quantile variant: b - a against (a + b) / 2 in 20 equal bins of the mean, with
the median and the 5th, 25th, 75th and 95th percentiles of the difference per bin; no limits of agreement are drawn
(Bland and Altman 1986).</li>
<li><b>Discordant CpGs</b>: z = (b - a) / sqrt(p(1 - p)(1/depth<sub>A</sub> + 1/depth<sub>B</sub>)) with the pooled
p = (M<sub>A</sub> + M<sub>B</sub>) / (depth<sub>A</sub> + depth<sub>B</sub>) (two-proportion z-test; Fleiss et al. 2003);
|z| &gt; 3.29 corresponds to a nominal two-sided p &lt; 0.001 per CpG, with no multiple-testing correction. Reads are
assumed independent; when both arms use the same reads (pipeline mode) the test is conservative and the rate is not an
error rate.</li>
<li><b>Depth matching</b> (--depthMatch): the methylated and unmethylated reads of the deeper arm are binomially
thinned per CpG with keep probability = shallower mean depth / deeper mean depth (seeded), then agreement is
recomputed.</li></ul>
<p>Agreement is not accuracy: without an external truth (controls of known methylation, a reference methylome or an
orthogonal assay) these statistics measure consistency between the arms, not which arm is right.</p>"""),
    ("Genomic context and profiles", """
<p>Annotation files of this run (paths and SHA-256 checksums under Provenance): CpG islands <code>{src_cgi}</code>,
repeats <code>{src_rmsk}</code>, genes <code>{src_gtf}</code>, cCREs <code>{src_ccre}</code>. Every CpG gets exactly one
class in each family; classes are painted from the lowest to the highest priority so that the higher one wins.</p>
<ul><li><b>CpG island neighbourhood</b> (UCSC cpgIslandExt islands, Gardiner-Garden and Frommer 1987 criteria): island;
shore = within 2 kb of an island (Irizarry et al. 2009); shelf = 2-4 kb; open sea = further than 4 kb (Bibikova et al.
2011).</li>
<li><b>Gene structure</b> (GENCODE, Frankish et al. 2023; basic transcripts of protein-coding and lncRNA genes):
promoter (TSS -1 kb to +500 bp, strand-oriented) &gt; 5'UTR &gt; 3'UTR &gt; CDS &gt; other exon &gt; intron (any
remaining position inside a transcript span) &gt; upstream (TSS -5 to -1 kb) &gt; intergenic. Classes are taken over
all overlapping transcripts, so a CpG in the exon of one isoform and the intron of another is an exon CpG.</li>
<li><b>Repeats</b> (UCSC RepeatMasker repClass; Smit et al.): SINE, LINE, LTR, DNA, Satellite, Simple_repeat +
Low_complexity, other_repeat (every other class: rRNA, tRNA, snRNA, scRNA, srpRNA, RC, Retroposon, Unknown), none.
Uncertain calls such as "DNA?" are counted with their class. On overlaps SINE wins, then LINE, LTR, DNA, Satellite,
Simple/low complexity, other.</li>
<li><b>Regulatory elements</b> (ENCODE SCREEN cCREs, ENCODE Project Consortium 2020; first label of each element):
PLS = promoter-like signature, pELS = proximal enhancer-like (within 2 kb of a TSS), dELS = distal enhancer-like,
CTCF-only, DNase-H3K4me3, none. <i>ctcf_bound</i> = inside a cCRE whose label includes CTCF-bound. The registry pools
many ENCODE biosamples, so a cCRE is a candidate element, not one shown to be active in these samples.</li>
<li><b>CpG density</b>: the number of other CpGs whose C lies within &plusmn;50 bp of this CpG's C (the CpG itself is not
counted), in classes 0, 1, 2-3, 4-6, 7-10 and 11+. <b>Singleton</b>: no other CpG within &plusmn;10 bp. The singleton
definition follows Liu et al. 2021, where it separates CpGs that nanopore callers can score alone from those scored in
groups; here it is used only as a sequence-context class.</li>
<li>Per class: methylation = mean beta over CpGs with &ge; {min_cov} reads; relative depth = class mean depth / genome
mean depth (all CpGs, uncovered ones included); agreement statistics as above within the class at CpGs &ge;10x in both
arms (classes with &ge;100 such CpGs).</li>
<li><b>Metaprofiles</b>: each CpG is assigned to its nearest feature (TSS of a basic transcript, &plusmn;5 kb, 100-bp bins,
strand-oriented; CpG-island centre, &plusmn;5 kb, 100-bp bins; CTCF-bound cCRE centre, &plusmn;2 kb, 50-bp bins).
Methylation = mean beta over CpGs with &ge; {min_cov} reads; depth = mean depth of all CpGs in the bin / genome mean.
Gene body: longest basic transcript per gene, {gene_layout}; a CpG inside a body counts for that body only (overlapping
bodies: the gene that starts first), a CpG outside every body counts in the flank of the nearest TSS or TES.</li></ul>"""),
    ("Samples, replicates and technical checks", """
<ul><li><b>Cross-sample structure</b>: Pearson matrix and PCA (PC1-3, centred per CpG, up to 2,000,000 random CpGs)
of all biological library x arm profiles at CpGs &ge;10x in all of them.</li>
<li><b>Replicate concordance</b>: Pearson r, CCC and MAE for every pair of libraries of the same GROUP within one arm,
CpGs &ge;10x in both (the ENCODE WGBS standard asks for r &ge; 0.8 at &ge;10x). Groups with one sample are skipped.</li>
<li><b>Per-chromosome methylation</b>: read-weighted methylation per chromosome.</li>
<li><b>M-bias</b> (Hansen et al. 2012): per-position CpG methylation from each pipeline's own M-bias report (TwistBFX:
MethylDackel mbias; nf-core/methylseq with rastair: rastair mbias), with the inclusion bounds it applied (TwistBFX:
MethylDackel extraction bounds; nf-core: the per-library trims from rastair mbiasparser that the pipeline passes to
rastair call as --nOT/--nOB). The summary is the largest deviation from the median of read positions 21 to read
length - 20, over the kept positions with &gt; 1000 calls. No published cut-off exists for it.</li>
<li><b>Sex chromosomes</b>: chrX / autosome and chrY / autosome mean depth.</li></ul>"""),
    ("Reproducibility and limits", """
<ul><li>All random steps (subsampling, thinning, PCA site selection) use the seed 20261207; tables, figures and this
report are written from the same tables, and numbers in the text are taken from them, never typed by hand.</li>
<li>Not evaluated: accuracy against a truth set, DMR-level agreement between biological conditions, separation of 5mC
and 5hmC, allele-specific methylation, read-level phasing.</li>
<li>Library metrics depend on each pipeline's definitions; compare the recomputed CpG metrics when definitions
differ.</li></ul>
"""),
    ("References", """
<p>Methods and definitions used in this report. Software versions of the compared pipelines are listed under
Provenance.</p>
<ul>
<li>Bibikova M, Barnes B, Tsan C, et al. High density DNA methylation array with single CpG site resolution. Genomics
2011;98:288-295. doi:10.1016/j.ygeno.2011.07.007 (CpG island shelves and open sea).</li>
<li>Bland JM, Altman DG. Statistical methods for assessing agreement between two methods of clinical measurement.
Lancet 1986;1(8476):307-310. doi:10.1016/S0140-6736(86)90837-8.</li>
<li>ENCODE Project Consortium, Moore JE, Purcaro MJ, et al. Expanded encyclopaedias of DNA elements in the human and
mouse genomes. Nature 2020;583:699-710. doi:10.1038/s41586-020-2493-4 (SCREEN cCREs).</li>
<li>ENCODE. Whole-Genome Bisulfite Sequencing Data Standards and Processing Pipeline.
https://www.encodeproject.org/data-standards/wgbs/ (replicate Pearson r &ge; 0.8 at CpGs with &ge;10x).</li>
<li>Etzioni Z, Zhao L, Hertleif P, Schuster-B&ouml;ckler B. Rastair: an integrated variant and methylation caller.
bioRxiv 2026. doi:10.64898/2026.03.19.712983 (TAPS calling and M-bias in nf-core/methylseq).</li>
<li>Ewels PA, Peltzer A, Fillinger S, et al. The nf-core framework for community-curated bioinformatics pipelines. Nat
Biotechnol 2020;38:276-278. doi:10.1038/s41587-020-0439-x.</li>
<li>Ewels P, H&uuml;ther P, Spix N, et al. nf-core/methylseq. Zenodo. doi:10.5281/zenodo.1343417 (version as
recorded under Provenance).</li>
<li>Fleiss JL, Levin B, Paik MC. Statistical Methods for Rates and Proportions. 3rd ed. Wiley; 2003 (two-proportion
z-test).</li>
<li>Frankish A, Carbonell-Sala S, Diekhans M, et al. GENCODE: reference annotation for the human and mouse genomes in
2023. Nucleic Acids Res 2023;51:D942-D949. doi:10.1093/nar/gkac1072.</li>
<li>Gardiner-Garden M, Frommer M. CpG islands in vertebrate genomes. J Mol Biol 1987;196:261-282.
doi:10.1016/0022-2836(87)90689-9.</li>
<li>Gini C. Variabilit&agrave; e mutabilit&agrave;. Bologna: Cuppini; 1912. Lorenz MO. Methods of measuring the
concentration of wealth. Publ Am Stat Assoc 1905;9:209-219. doi:10.2307/2276207.</li>
<li>Hansen KD, Langmead B, Irizarry RA. BSmooth: from whole genome bisulfite sequencing reads to differentially
methylated regions. Genome Biol 2012;13:R83. doi:10.1186/gb-2012-13-10-r83 (M-bias).</li>
<li>Irizarry RA, Ladd-Acosta C, Wen B, et al. The human colon cancer methylome shows similar hypo- and
hypermethylation at conserved tissue-specific CpG island shores. Nat Genet 2009;41:178-186. doi:10.1038/ng.298.</li>
<li>Krueger F, Andrews SR. Bismark: a flexible aligner and methylation caller for Bisulfite-Seq applications.
Bioinformatics 2011;27:1571-1572. doi:10.1093/bioinformatics/btr167 (Bismark coverage files).</li>
<li>Lin LI-K. A concordance correlation coefficient to evaluate reproducibility. Biometrics 1989;45:255-268.
doi:10.2307/2532051.</li>
<li>Liu Y, Siejka-Zieli&#324;ska P, Velikova G, et al. Bisulfite-free direct detection of 5-methylcytosine and
5-hydroxymethylcytosine at base resolution. Nat Biotechnol 2019;37:424-429. doi:10.1038/s41587-019-0041-2 (TAPS).</li>
<li>Liu Y, Rosikiewicz W, Pan Z, et al. DNA methylation-calling tools for Oxford Nanopore sequencing: a survey and
human epigenome-wide evaluation. Genome Biol 2021;22:295. doi:10.1186/s13059-021-02510-z (singleton CpGs).</li>
<li>Olova N, Krueger F, Andrews S, et al. Comparison of whole-genome bisulfite sequencing library preparation
strategies identifies sources of biases affecting DNA methylation data. Genome Biol 2018;19:33.
doi:10.1186/s13059-018-1408-2.</li>
<li>Pedersen BS, Eyring K, De S, Yang IV, Schwartz DA. Fast and accurate alignment of long bisulfite-seq reads.
arXiv:1401.1129 (2014) (bwa-meth, the aligner of TwistBFX-style and nf-core/methylseq bwa-meth deliveries).</li>
<li>Ram&iacute;rez F, Ryan DP, Gr&uuml;ning B, et al. deepTools2: a next generation web server for deep-sequencing
data analysis. Nucleic Acids Res 2016;44:W160-W165. doi:10.1093/nar/gkw257 (scale-regions metagene layout).</li>
<li>Ryan DP. MethylDackel. https://github.com/dpryan79/MethylDackel (methylation extraction and M-bias in
TwistBFX-style and nf-core/methylseq deliveries; bedGraph adapter).</li>
<li>Smit AFA, Hubley R, Green P. RepeatMasker Open-4.0. 2013-2015. http://www.repeatmasker.org.</li>
<li>Vaisvila R, Ponnaluri VKC, Sun Z, et al. Enzymatic methyl sequencing detects DNA methylation at single-base
resolution from picograms of DNA. Genome Res 2021;31:1280-1289. doi:10.1101/gr.266551.120 (EM-seq).</li>
</ul>"""),
]


def methods_blocks(ctx: dict, extra: list[tuple[str, str]] | None = None) -> list[dict]:
    """Methods page as one card per section.

    Args:
        ctx (dict): Placeholders.
        extra (list[tuple[str, str]] | None): Run-specific (title, html) sections appended at the end.

    Returns:
        list[dict]: Dashboard html blocks.
    """
    return [{"type": "html", "title": t, "html": fill(h, ctx)} for t, h in METHODS + (extra or [])]
