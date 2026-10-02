# Project delivery layout (GPFS / report folders)

The skill examples use `agentResults/genomic-set-analysis-<runId>/` for audit-friendly runs.
**Project deliveries** (e.g. next to `Peaks_MEA`) use the same script flags with a different parent directory.

## Pattern: adjacent to MEA output

Example (Sathish2026 Cut&Run STDrep):

```
.../report/
  Peaks/                    # input narrowPeak files (maxdepth 1)
  Peaks_MEA/                # homer-mea-nextflow-cbd delivery
  Peaks_intersection/       # this skill
    peaks_manifest.tsv      # optional: built by build_manifest_from_peaks.sh
    agent_request.txt
    agent_workflow.md
    Sathish2026_STDrep_peaks.intervene/
      Sathish2026_STDrep_peaks_upset.pdf
      Sathish2026_STDrep_peaks_venn.pdf
      Sathish2026_STDrep_peaks.mergedPeaks_matrix.tsv
      setsCounted/          # per-sector BEDs (counts in filename prefix)
      pairwiseSignificance/
      run_metadata.json
      setLabelsManifest.tsv
      logs/
```

## CLI

```bash
OUT=/path/to/Peaks_intersection
python scripts/intervene_peaks_combine.py \
  -i "$OUT/peaks_manifest.tsv" \
  -o Sathish2026_STDrep_peaks \
  --outputDir "$OUT" \
  --toPlot upset,pairwise \
  --runId <UTC> \
  --agentRequestFile "$OUT/agent_request.txt" \
  --agentWorkflowFile "$OUT/agent_workflow.md" \
  --overwrite
```

**`--outputDir`** is the parent; the tool creates **`${outputPrefix}.intervene/`** inside it.

## Reproducibility files

Still write **`agent_request.txt`** and **`agent_workflow.md`** under the project folder (or pass via CLI — copies land in `.intervene/`). Record the exact command in the agent summary.

## Six-way (all-sample) intersection

After a 6-set run, the sector where every sample has a peak is typically:

`setsCounted/*__111111_<label1>_<label2>_....bed`

The integer prefix is the number of merged union regions in that sector (e.g. `000002084__111111_...` → 2,084 peaks shared by all six).
