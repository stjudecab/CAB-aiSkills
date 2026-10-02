# Example: MYC binding at enhancers

**User prompt:** Is MYC binding observed around these 500 enhancers?

**Required:** user BED file, genome assembly, definition of "around" (default: exact BED intervals; ±500 bp only with user permission).

**Agent steps:**

1. `validate_genome` for the user assembly.
2. Browse antigens: `agClass="TFs and others"`, `agSubClass="MYC"`.
3. Resolve assembled or cell-type-specific peak BED (`assembled-bed` or per-experiment BED).
4. Validate URL; download only if intersection is requested and size is approved.
5. `intersect_bed.py --queryBed enhancers.bed --chipAtlasBed ... --genome hg38`.
6. Report fraction of enhancers overlapping peaks, q-value, genome, and cell-type scope.
7. Caveat: broad "All cell types" evidence does not prove MYC binding in the user's system.
