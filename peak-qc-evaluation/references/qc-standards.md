# QC standards and evidence grades

Read this before explaining any flag to a user. Every rule in `assets/thresholds.json` carries an evidence grade. The grade
decides how much weight a flag deserves and whether it may produce a FAIL.

| Grade | Meaning | May FAIL? |
|---|---|---|
| A | Current published consortium data standard (ENCODE portal pages, retrieved 2026-11-04) | yes |
| B | Peer-reviewed method or guideline paper, not a hard standard | yes |
| L | Lab heuristic: CAB lab practice (decision rules the lab applies to its own deliveries, and its replicate-validation experience) or a community rule of thumb | yes |
| V | Vendor or community practice, no consensus | no, capped at WARN |
| I | Informational | never changes a verdict |

A failing metric is never proof that a library failed, and a clean sheet is never proof that it worked.

## What ENCODE actually requires (verified against the portal, 2026-11-04)

ChIP-seq, transcription factor (encodeproject.org/chip-seq/transcription_factor/):

- Depth per replicate: 20 M usable fragments is the target; 10-20 M is low; 5-10 M insufficient; under 5 M extremely low.
- Library complexity: NRF > 0.9, PBC1 > 0.9, PBC2 > 10.
- Replicate concordance: IDR rescue ratio and self-consistency ratio must both be < 2.
- Two or more biological replicates; each experiment needs an input control with matching run type, read length and
  replicate structure.
- FRiP: **no threshold**. ENCODE states that FRiP and similar metrics are calculated without defined thresholds and are
  useful for comparing similar experiments. A commonly quoted "FRiP > 1%" is **not** an ENCODE requirement and is not
  supported by Landt et al. 2012; this skill treats 1% only as a community rule of thumb (grade L).

ChIP-seq, histone (encodeproject.org/chip-seq/histone/):

- Narrow marks: 20 M usable fragments per replicate (the ENCODE2 value was 10 M, used here as the FAIL line).
- Broad marks: 45 M usable fragments per replicate (ENCODE2: 20 M, the FAIL line here).
- H3K9me3 is an exception for tissues and primary cells: 45 M **total mapped** reads per replicate.
- NRF > 0.9, PBC1 > 0.9, PBC2 > 10. Peaks are kept when seen in both replicates or both pseudoreplicates.

ATAC-seq (encodeproject.org/atac-seq/):

- Two or more biological replicates.
- Depth: 25 M non-duplicate, non-mitochondrial aligned reads (single-end), 50 M (paired-end).
- Alignment rate > 95%; above 80% may be acceptable.
- NRF > 0.9, PBC1 > 0.9, PBC2 > 3.
- IDR rescue and self-consistency ratios < 2.
- Peak counts (human): replicated peak file > 150,000 (> 100,000 acceptable); IDR peak file > 70,000 (> 50,000 acceptable).
- FRiP > 0.3 ideal, > 0.2 acceptable.
- TSS enrichment: hg19 RefSeq < 6 concerning, 6-10 acceptable, > 10 ideal; GRCh38 RefSeq < 5 / 5-7 / > 7; mm9 GENCODE
  < 5 / 5-7 / > 7; mm10 RefSeq < 10 / 10-15 / > 15.

## Cross-correlation (grade B)

Kharchenko et al. 2008 (Nat Biotechnol 26:1351) defined NSC and RSC. Landt et al. 2012 (Genome Res 22:1813) state that
replicates with NSC < 1.05 or RSC < 0.8 are repeated or flagged. These cut-offs are tuned for sharp transcription-factor
peaks. Broad marks (H3K27me3, H3K9me3, H3K36me3) give flat profiles even in good libraries, so the rule is
**not applicable** to them, nor to CUT&RUN, CUT&Tag or ATAC. The CAB "Qtag" is the RSC tier (-2 < 0.25, -1 < 0.5, 0 < 1,
1 < 1.5, 2 above).

## CUT&RUN and CUT&Tag: no consensus standard

There is no ENCODE-style standard. The sources are protocol papers and vendor documentation, so all of these are grade L or V:

- Skene, Henikoff & Henikoff 2018 (Nat Protoc 13:1006): about 5 M paired-end reads suffice for most targets.
- Vendor guidance (EpiCypher): 3-8 M total reads for CUT&RUN, 5-8 M for CUT&Tag; duplicates below 20% for CUT&RUN.
- CUT&Tag duplicates are partly genuine (Tn5 re-cutting at accessible sites) and are higher for low-abundance targets, so
  duplication is capped at WARN for CUT&Tag.
- CAB lab practice decision table (grade L): fragments < 5 M "top off", < 1 M "redo" for TFs and IgG; duplicates > 50% "redo
  library"; an IgG with visible peaks "redo". These lab rules are kept because the lab acts on them, and are labelled so.
- Use IgG, not input, as the control. Sub-nucleosomal (< 120 bp) and nucleosomal (> 150 bp) fragment tracks answer
  different questions; the CAB report keeps three bigWigs (`CRall`, `s120bp`, `b150bp`).
- mtDNA above about 20% suggests tagmentation bias or poor sample preparation (vendor practice, grade V).

## Peak-count expectations

The generic floor (1,000 peaks, FAIL below 300) comes from CAB lab practice: in the lab's replicate validations, samples
below about 1 k peaks were excluded after comparison with public per-antigen peak-count quartiles (BRD4 Q1 about 1.4 k,
INO80 about 0.7 k). Many transcription
factors legitimately have fewer peaks in a given cell type. Pass `--expectedPeakCounts` (TSV: `antigen`, `q1`, optional
`median`, `q3`) to replace the floor with WARN below Q1 and FAIL below a third of Q1 for that antigen.

## What is deliberately not a rule

- Spike-in percentage and scaling factors are reported (grade I). A very high spike-in fraction (a test run had 62%)
  means a very small primary-species library, which the depth rule already catches.
- Fragment length from SPP (grade L, WARN outside 80-500 bp) supports but never decides.
- Controls are not judged on enrichment: an input or IgG should have few peaks (grade L: warn above 500, fail above 1,000).

## References

- ENCODE data standards: https://www.encodeproject.org/chip-seq/transcription_factor/, /chip-seq/histone/, /atac-seq/
- Landt SG et al. 2012. ChIP-seq guidelines and practices of the ENCODE and modENCODE consortia. Genome Res 22:1813-1831.
- Kharchenko PV, Tolstorukov MY, Park PJ 2008. Design and analysis of ChIP-seq experiments for DNA-binding proteins. Nat Biotechnol 26:1351-1359.
- Li Q, Brown JB, Huang H, Bickel PJ 2011. Measuring reproducibility of high-throughput experiments (IDR). Ann Appl Stat 5:1752-1779.
- Skene PJ, Henikoff JG, Henikoff S 2018. Targeted in situ genome-wide profiling with high efficiency for low cell numbers. Nat Protoc 13:1006-1019.
- Kaya-Okur HS et al. 2019. CUT&Tag for efficient epigenomic profiling of small samples and single cells. Nat Commun 10:1930.
- Teytelman L et al. 2013. Highly expressed loci are vulnerable to misleading ChIP localization of multiple unrelated proteins. PNAS 110:18602-18607.
- Amemiya HM, Kundaje A, Boyle AP 2019. The ENCODE blacklist. Sci Rep 9:9354.

Full citations and what each source is used for: [citations.md](citations.md).

## Peak-calling mode (added 0.2.0)

| Expectation | Basis | Grade | Used for |
|---|---|---|---|
| Broad targets are called in broad mode | CAB list `knownBroadPeakTargets.txt` (H3K9me1-3, H3K27me1-3, H3K36me2-3, H4K20me1-3, H2AK119Ub, H2Bub) | L | `peak_mode` FAIL when only narrow calls are available |
| Mixed targets accept either mode | CAB list `knownMixedPeakTargets.txt` (H3K4me1/2, H3K27ac, H3K9ac, H3K79me2/3, Pol II, BRD4, MED1, EP300, EZH2, SUZ12, ...) | L | not flagged |
| Every other target is narrow | CAB default | L | `peak_mode` FAIL when only broad calls are available |
| Narrow calls tiling a broad domain cluster | provisional; the fraction of narrow peaks in clusters of three or more at 1 kb gap | L | `peak_clustering` WARN; calibrate on broad-mode reruns |
| Control-paired and no-control counts differ widely | provisional; more than 5-fold for a broad target | L | INFO note only |

ENCODE histone pipelines likewise call broad domains for broad marks, but the lists above are the CAB decisions and are not ENCODE standards. No threshold here is an ENCODE requirement.

## Mitochondrial reads (added 0.1.1)

The mtDNA reference (> 20% suggests poor sample preparation or tagmentation bias, grade V, ATAC and CUT&Tag) is applied to the **non-duplicate** fraction: `chrM_NonDupMapped / NonDupMapped`. chrM reads are typically 75-96% duplicates (a 16.5 kb genome), so the raw share of all mapped reads can read 30-45% when the non-duplicate fraction is 12-16%. The raw share stays in the table and report as the informational rule `mito_raw` (grade I, never changes a verdict). When a source table supplies only a percentage, it is used as the non-duplicate fraction and the ingest report says its duplicate handling is unknown.
