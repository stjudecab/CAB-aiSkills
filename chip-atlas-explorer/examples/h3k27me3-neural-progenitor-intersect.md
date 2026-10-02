# Example: H3K27me3 neural progenitors ∩ user BED

**User prompt:** Retrieve H3K27me3 peaks for neural progenitors and intersect with my BED.

**Required:** genome, user BED path.

**Agent steps:**

1. `list-sample-types --genome hg38 --agClass Histone`.
2. `list-cell-types` for candidate `clClass` values matching "neural progenitor".
3. If multiple labels match, ask the user to pick exact `clClass`/`clSubClass`.
4. `resolve_chipatlas_urls.py assembled-bed` with `agSubClass H3K27me3` and chosen cell types.
5. Download peaks if needed (`--execute` + size limits).
6. `intersect_bed.py` with metadata fields recorded in `aggregate_summary.json`.
