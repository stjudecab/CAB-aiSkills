# ChIP-Atlas API capabilities

## MCP tools (when configured)

| Tool | Purpose |
|------|---------|
| `chipatlas_list_genomes` | Available assemblies |
| `chipatlas_list_experiment_types` | Experiment type hierarchy |
| `chipatlas_list_sample_types` | Sample types per genome + antigen class |
| `chipatlas_list_antigens` | Antigens per genome/class/cell class |
| `chipatlas_list_cell_types` | Cell types per genome/class/cell class |
| `chipatlas_search_experiments` | Free-text experiment search |
| `chipatlas_get_experiment` | Experiment metadata |
| `chipatlas_get_colocalization` | Colocalization index |
| `chipatlas_get_target_genes` | Target-gene index |
| `chipatlas_get_bed_url` | Assembled peak BED URL |

Set `CHIP_ATLAS_BASE_URL` if using a non-default app host.

## HTTP endpoints (`chipatlas_client.py`)

| Method | Path | CLI subcommand |
|--------|------|----------------|
| GET | `/data/list_of_genome.json` | `list-genomes` |
| GET | `/data/list_of_experiment_types.json` | `list-experiment-types` |
| GET | `/data/sample_types` | `list-sample-types` |
| GET | `/data/chip_antigen` | `list-antigens` |
| GET | `/data/cell_type` | `list-cell-types` |
| GET | `/data/experiment_types` | (hierarchy helper) |
| GET | `/data/ExperimentList.json` | (bulk list) |
| GET | `/data/exp_metadata.json` | `get-experiment` |
| GET | `/data/colo_analysis.json` | `get-colocalization-index` |
| GET | `/data/target_genes_analysis.json` | `get-target-genes-index` |
| GET | `/data/search` | `search-experiments` |
| GET | `/data/search_experiments` | fallback if `/data/search` 404 |
| GET | `/qvalue_range` | `get-qvalue-range` |
| POST | `/download` | `get-bed-url` |

Search parameters: `q`, optional `genome`, `limit` (1–100).

## Preferred access order

1. MCP (read-only tools above).
2. HTTP via `chipatlas_client.py`.
3. Deterministic URL templates via `resolve_chipatlas_urls.py`.
4. Archive FTP only when documented, requested, and validated.

Record `source_endpoint` and search endpoint choice in `run_metadata.json`.
