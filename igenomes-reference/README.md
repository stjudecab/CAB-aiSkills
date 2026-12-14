<p align="center">
  <img src="assets/CAB-aiSkills_igenomes-reference.svg" alt="igenomes-reference skill badge" width="520" />
</p>

# iGenomes reference — Agent Skill

Portable **Agent Skill** for locating, size-checking, and (only after explicit confirmation) downloading Illumina
iGenomes reference bundles, with optional per-file access to the AWS iGenomes mirror. It reports the Bowtie2 index
prefix that alignment workflows need. Agent-facing instructions: [SKILL.md](SKILL.md).

## Environment

| Item | Value |
|------|-------|
| Runtime | Python 3.6+ standard library only (tested with 3.6 and 3.13) |
| Persistent environment | not needed (no third-party packages or binaries) |
| Network | HTTP(S) to the Illumina iGenomes S3 website host and/or `ngi-igenomes.s3.amazonaws.com` |
| Optional | AWS CLI for folder-level `aws s3 sync --no-sign-request` |
| Disk | archive size x ~2.2 during download + extraction (see `assets/igenomes-catalog.tsv`) |

## Install

Copy or symlink this folder into your agent's skills directory (for example `.cursor/skills/igenomes-reference/`).

## Layout

| Path | Role |
|------|------|
| [SKILL.md](SKILL.md) | Agent workflow |
| [scripts/igenomes_url.py](scripts/igenomes_url.py) | Read-only: catalog, URLs (Illumina + AWS), HEAD probe |
| [scripts/igenomes_fetch.py](scripts/igenomes_fetch.py) | Dry-run-by-default download, resume, safe extraction, Bowtie2 check, audit trail |
| [scripts/run_logging.py](scripts/run_logging.py) | Reproducibility helpers |
| [assets/igenomes-catalog.tsv](assets/igenomes-catalog.tsv) | 20 common builds with sizes and AWS availability (probed 2026-12-14) |
| [references/citations.md](references/citations.md) | Data sources, terms, citations |
| [examples/evaluation-prompts.md](examples/evaluation-prompts.md) | Trigger and behaviour cases |
| [tests/](tests/) | Offline pytest suite |

## Example usage

```bash
cd igenomes-reference
python scripts/igenomes_url.py --list-catalog
python scripts/igenomes_url.py --species-dir Homo_sapiens --source UCSC --build hg38 --probe --extract-root /data/refs
# plan only (no download):
python scripts/igenomes_fetch.py --species-dir Homo_sapiens --source UCSC --build hg38 --dest /data/refs \
  --outputDir agentResults/igenomes-reference-RUNID --runId RUNID
# after the user approves ~15 GiB:
python scripts/igenomes_fetch.py --species-dir Homo_sapiens --source UCSC --build hg38 --dest /data/refs \
  --outputDir agentResults/igenomes-reference-RUNID --runId RUNID --confirmDownload
```

Smallest real end-to-end check: `Saccharomyces_cerevisiae UCSC sacCer3` (68 MiB archive, about 3 s on a fast link).

## Testing

```bash
python -m pytest tests -q
```

10 tests, all offline: a synthetic iGenomes-shaped tarball is served through `file://` to exercise the dry run,
confirmed download + extraction, Bowtie2 detection, and path-traversal rejection.

## Citation

- Illumina iGenomes: https://support.illumina.com/sequencing/sequencing_software/igenome.html
- AWS iGenomes: https://github.com/ewels/AWS-iGenomes
- The assembly provider of the build used (UCSC, NCBI, or Ensembl); Bowtie2 (Langmead & Salzberg 2012) if its index is used
- Skill package: CAB-aiSkills `igenomes-reference`, author(s) per [AUTHORS.md](../AUTHORS.md)

Details: [references/citations.md](references/citations.md).

## License

Skill packaging and scripts: [CC BY-NC-SA 4.0](../LICENSE.txt). Reference data are not redistributed; their use follows
Illumina's and the original providers' terms.

Maintainer: Wojciech Rosikiewicz. Changes: [CHANGELOG.md](CHANGELOG.md).
