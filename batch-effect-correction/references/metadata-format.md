# Matrix and metadata formats

## Matrix

- Tab-separated; first column = feature IDs (gene, peak region, ...); remaining columns = samples.
- Features as rows, samples as columns. Values must be numeric and finite (both scripts stop on NA/NaN/Inf).
- Use `--id-column N` (1-based) when the ID column is not first.

## Standard metadata (recommended)

Tab-separated with at least **sample** and **batch**. Optional **group** (biological condition to preserve) and
**contrast**.

```text
sample  batch   group
s1      runA    control
s2      runA    treated
s3      runB    control
s4      runB    treated
```

- Matrix column names must match `sample` exactly.
- Use `--sample-col`, `--batch-col`, `--group-col`, `--contrast-col` when headers differ.
- Optional **contrast** column: when it has more than one level, correction runs **within each contrast** on that
  contrast's samples. Matrix samples not listed in the metadata are passed through unchanged.

## Positional contrast design (`--design-format diffpeak`)

Four columns **in this order**; header names are ignored and replaced on read. This is the batch-design layout used by
some differential-peak pipelines.

```text
contrast            batch   group     sample
treated_vs_control  runA    treated   s3
treated_vs_control  runA    control   s1
treated_vs_control  runB    treated   s7
```

See `examples/positional_design.tsv`.
