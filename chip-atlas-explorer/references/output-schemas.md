# Output schemas

## Dataset search (agent-facing table)

| Column | Description |
|--------|-------------|
| srx, geo, sra | Experiment accessions |
| genome | Assembly (required) |
| agClass, agSubClass | Antigen hierarchy |
| clClass, clSubClass | Cell type hierarchy |
| title, metadata_summary | Descriptive text (untrusted) |
| matched_terms | Query terms matched |
| bigwig_url, bed05_url, bed10_url, bed20_url | Optional resolved URLs |
| source_endpoint | API URL used |

## URL manifest (`resolved_urls.tsv`)

Columns: `record_id`, `genome`, `data_type`, `assay_class`, `antigen`, `cell_type_class`, `cell_type_subclass`, `qval`, `expid`, `url`, `url_protocol`, `status`, `content_length`, `validation_method`, `notes`.

## Download manifest

`download_manifest.tsv` — per-URL status, local path, optional `sha256`, `dry_run` / `blocked_large` states.

## Intersection

Files: `overlaps.bed`, `query_interval_summary.tsv`, `aggregate_summary.json`, `no_overlap_intervals.bed`.

`aggregate_summary.json` keys include: `genome`, `query_intervals_total`, `query_intervals_with_overlap`, `fraction_query_intervals_with_overlap`, `chipatlas_peak_file`, `qval_threshold`, `agClass`, `agSubClass`, `clClass`, `clSubClass`, `coordinate_system`.

## bigWig summary

JSON: `genome`, `bigwig`, `intervals[]` with `mean`, `max`, `sum`, `coverage_fraction`, `valid_bases`, `status`.

## run_metadata.json

Skill name, `run_id`, `script`, UTC timestamp, command line, plus script-specific fields (`source_endpoint`, `genome`, workflow steps).
