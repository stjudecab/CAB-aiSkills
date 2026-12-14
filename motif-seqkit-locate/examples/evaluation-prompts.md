# Evaluation prompts — motif-seqkit-locate

## Should trigger

- "Find every GATA motif (WGATAR) in hg38.fa and give me a BED file."
- "Where are the EcoRI sites (GAATTC) in this plasmid FASTA? Forward strand only."
- "Locate CTCF core motif CCCTC on both strands genome-wide and merge overlapping hits."

## Should not trigger

- De novo motif discovery or known-motif enrichment in peaks (use a motif enrichment tool such as HOMER or MEME-ChIP).
- Scanning with position weight matrices (PWMs) and p-value thresholds (use FIMO or HOMER `scanMotifGenomeWide.pl`).
- Overlapping existing BED files (use bedtools or the `genomic-set-analysis` skill).

## Behavioral cases

- Standard: `examples/synthetic_genome.fa` + `examples/motifs.fa` -> 8 BED rows, 4 per motif.
- Missing genome build or FASTA: ask for the FASTA path; never guess a reference.
- Invalid pattern (for example containing `*` or a regex): the script exits 2 with an explicit message.
- Existing outputs: the script refuses to overwrite without `--overwrite`.
- Reproducibility: the run directory contains `run_metadata.json`, `logs/motif_locate.log`,
  `logs/commands.log`, `agent_request.txt`, `agent_workflow.md`.
