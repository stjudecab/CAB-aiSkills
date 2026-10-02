# Analysis capabilities

## Tier A — ChIP-Atlas precomputed

- **Target genes:** index via API; file URLs from `resolve_chipatlas_urls.py target-genes`.
- **Colocalization:** index via API; file URLs from `resolve_chipatlas_urls.py colocalization`.

## Tier B — Online jobs (experimental)

Enrichment Analysis and Differential Analysis via WABI endpoints (`POST /wabi_chipatlas`, etc.).

**Status: optional / experimental integration.**

Do not run unless the user explicitly requests API-backed ChIP-Atlas online analysis and an endpoint health check passes. The skill does not ship verified job submission/polling yet.

## Tier C — Local deterministic (this skill)

- BED overlap (`intersect_bed.py`): fraction of query intervals overlapping peaks, per-interval summary.
- bigWig signal summaries (`summarize_bigwig_signal.py`): mean/max/sum/coverage per interval.
- Optional pyGenomeTracks INI from [assets/tracks-template.ini](../assets/tracks-template.ini) when the user wants browser-style tracks from resolved URLs.

## Out of scope

- Silent liftOver or cross-assembly intersections.
- Proving binding in the user's biological system from broad "All cell types" assembled peaks alone.
- Replacing ChIP-Atlas QC or replicate handling.
