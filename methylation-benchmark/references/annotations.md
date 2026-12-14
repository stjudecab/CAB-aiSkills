# Reference annotations (one-time per genome build)

`last_reviewed: 2026-12-14` — download URLs are time-sensitive; verify them before use. Citations: [citations.md](citations.md).

`mbench.py reference` needs a genome FASTA with `.fai` and up to four public annotation files. Download them once
into a shared directory, record the date and checksums, and reuse the built reference directory for every benchmark.

| File | Source (hg38) | Used for |
|---|---|---|
| `cpgIslandExt.txt.gz` | https://hgdownload.soe.ucsc.edu/goldenPath/hg38/database/cpgIslandExt.txt.gz | island / shore (0-2 kb) / shelf (2-4 kb) / open sea; CGI profiles |
| `rmsk.txt.gz` | https://hgdownload.soe.ucsc.edu/goldenPath/hg38/database/rmsk.txt.gz | repeat class (SINE, LINE, LTR, DNA, satellite, simple/low complexity) |
| GENCODE GTF | https://www.gencodegenes.org/human/ (any release; basic transcripts of protein-coding and lncRNA genes) | promoter, UTR, CDS, exon, intron, upstream, intergenic; TSS and gene-body profiles |
| `GRCh38-cCREs.bed` (optional) | ENCODE SCREEN V3 registry of cCREs, https://screen.wenglab.org/downloads | PLS, pELS, dELS, CTCF-only, DNase-H3K4me3; CTCF-bound flag and CTCF profiles |

For mm10/mm39 use the matching UCSC `goldenPath/<build>/database/` files, a GENCODE mouse GTF and the mouse cCREs.
BED alternatives are accepted: CGI as a 3-column BED, repeats as a BED with the class in column 4.

```bash
cd <ANNO_DIR>
wget https://hgdownload.soe.ucsc.edu/goldenPath/hg38/database/cpgIslandExt.txt.gz
wget https://hgdownload.soe.ucsc.edu/goldenPath/hg38/database/rmsk.txt.gz
date -u +%FT%TZ > download_date.txt; sha256sum *.gz *.bed > sha256sums.txt
python <SKILL_DIR>/scripts/mbench.py reference --fasta <GENOME.fa> --refDir <REF_DIR> --genome hg38 \
  --cgi cpgIslandExt.txt.gz --rmsk rmsk.txt.gz --gtf <gencode.gtf.gz> --ccre GRCh38-cCREs.bed
```

The hg38 build took 102 s on one core (29.4M CpGs on chr1-22, X, Y, M). `reference_manifest.json` stores input paths,
checksums and class counts; it is copied into every report.
