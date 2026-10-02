# Example: missing genome

**User prompt:** Intersect my enhancers with H3K27ac peaks.

**Agent response:** Stop before any download or intersection. Emit the standard missing-genome message from [references/failure-modes.md](../references/failure-modes.md) and offer `list-genomes` output for human (`hg38`, `hg19`) or ask the user to specify assembly.

Do not default to a genome for intersection without labeling an assumption and obtaining user consent when possible.
