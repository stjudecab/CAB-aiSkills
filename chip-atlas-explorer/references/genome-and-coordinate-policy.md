# Genome and coordinate policy

## Discovering genomes

- MCP: `chipatlas_list_genomes`
- HTTP: `GET /data/list_of_genome.json`

## Human / mouse shorthand

| User says | Exploration | Download / intersect / signal |
|-----------|-------------|-------------------------------|
| human (no build) | Show `hg38` and `hg19` separately | Ask, or assume `hg38` with explicit label |
| mouse (no build) | Show `mm10` and `mm9` | Ask, or assume `mm10` with explicit label |

## Coordinate system

- BED: **0-based, half-open** `[start, end)`.
- ChIP-Atlas peak BEDs follow the same convention.
- Browser-style `chr1:100-200` (1-based closed) requires explicit conversion if accepted.

## Chromosome naming

Before intersection, check that query and reference share chromosome naming (`chr1` vs `1`). `intersect_bed.py` errors when no chromosomes overlap.

## liftOver

Never silently liftOver user data. If liftOver is required, chain to a liftOver-capable skill/tool only when available and with user consent.

## Outputs

Every manifest, summary JSON, and search export must include `genome`.
