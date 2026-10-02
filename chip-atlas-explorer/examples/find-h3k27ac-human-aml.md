# Example: H3K27ac in human AML

**User prompt:** Find public H3K27ac ChIP-seq datasets in human AML.

**Agent steps:**

1. Assume `hg38` for search unless the user specifies `hg19`; state the assumption.
2. `list-genomes` → confirm `hg38`.
3. `search-experiments --query "H3K27ac AML" --genome hg38` and optionally `"acute myeloid leukemia"`.
4. Filter `agClass == Histone`, `agSubClass == H3K27ac`.
5. Present a table with `genome`, SRX/GSM, cell type fields, title snippets.
6. Note that "AML" may appear only in free-text metadata, not controlled cell classes.

**Optional:** `resolve_chipatlas_urls.py experiment-bigwig` for selected SRX accessions.
