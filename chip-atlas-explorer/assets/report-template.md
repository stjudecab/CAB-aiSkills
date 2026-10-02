# ChIP-Atlas exploration report

**Run ID:** {{run_id}}  
**Genome:** {{genome}} (required on every table)

## Question

{{user_request}}

## Methods

- Data source: ChIP-Atlas ({{access_mode}})
- q-value threshold: {{qval}}
- Antigen / class: {{agClass}} / {{agSubClass}}
- Cell type: {{clClass}} / {{clSubClass}}

## Results

{{results_summary}}

## Files

| Artifact | Path |
|----------|------|
| URL manifest | {{resolved_urls}} |
| Intersection summary | {{aggregate_summary}} |

## Limitations

{{limitations}}

## Provenance

- `run_metadata.json`: {{run_metadata_path}}
- Endpoints: {{source_endpoints}}
