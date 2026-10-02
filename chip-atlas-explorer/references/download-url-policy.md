# Download and URL policy

## Assembled peak BED

- MCP: `chipatlas_get_bed_url`
- HTTP: `POST /download` with JSON `{"condition": {"genome", "agClass", "agSubClass", "clClass", "clSubClass", "qval"}}`
- Returns `{"url": "https://chip-atlas.dbcls.jp/..."}` or `{"url": null}` when the combination is invalid.

## q-value encoding

Discover allowed values with `GET /qvalue_range?genome=...` or MCP equivalent.

| User input | Normalized |
|------------|------------|
| `5`, `05`, `1e-5`, `1E-05` | `05` |
| `10`, `1e-10` | `10` |
| `20`, `1e-20` | `20` |
| `50`, `1e-50` | `50` (only if listed) |

## Per-experiment templates (HTTPS)

**bigWig (ChIP/ATAC/DNase):**

`https://chip-atlas.dbcls.jp/data/{genome}/eachData/bw/{expid}.bw`

**Peak BED / BigBed:**

`https://chip-atlas.dbcls.jp/data/{genome}/eachData/bed{q}/{expid}.{q}.bed`

`https://chip-atlas.dbcls.jp/data/{genome}/eachData/bb{q}/{expid}.{q}.bb`

**Bisulfite:**

- Methyl: `.../eachData/bs/methyl/{expid}.bw`
- Coverage: `.../eachData/bs/cover/{expid}.bw`

**Target genes:**

`https://chip-atlas.dbcls.jp/data/{genome}/target/{protein}.{distance}.tsv`

**Colocalization:**

`https://chip-atlas.dbcls.jp/data/{genome}/colo/{protein}.{cell_type_class}.tsv` (spaces → `_`)

## FTP

Prefer current HTTPS URLs from ChIP-Atlas. Do not fabricate FTP links. If the user requests FTP, map only known archive paths (e.g. `ftp://ftp.biosciencedbc.jp/archive/chip-atlas/`) and validate before reporting success.

## Large files

- Default: resolve and validate; **do not** download unless requested.
- Downloads require `--execute`, respect `--maxBytes`, and `--confirmLargeDownloads` above the size threshold.
- Do not overwrite without `--overwrite`.
