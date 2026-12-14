---
name: igenomes-reference
description: Find, check and (only with explicit confirmation) download Illumina iGenomes reference bundles (genome FASTA, Bowtie2/BWA indexes, annotation) for common species and builds such as hg38, hg19, GRCh38, mm10, mm9 and GRCm38. Lists a bundled catalog with archive sizes, builds Illumina tarball URLs and AWS iGenomes (s3://ngi-igenomes) per-file paths, HEAD-probes them, and runs a dry-run-by-default fetch with resume, safe tar extraction and a Bowtie2 index check. Use when an alignment or peak-calling workflow needs a standard reference or Bowtie2 index prefix and no local copy exists; there is no iGenomes API, so discovery uses the catalog and URL probes.
license: CC-BY-NC-SA-4.0
compatibility: Python 3.6+ standard library only (no persistent environment needed). Network access to the Illumina iGenomes S3 website host or the AWS iGenomes bucket for probes and downloads; the optional AWS CLI is only needed for folder-level aws s3 sync. Downloads need large free disk (bundles are 0.07-42 GiB plus extraction).
metadata:
  author: Wojciech Rosikiewicz <rosikiewicz@gmail.com>
  version: "0.2.0"
  status: draft
  generated_by: skill-forge
  last_reviewed: "2026-12-14"
allowed-tools: shell python
---

# iGenomes reference lookup and fetch

## Purpose

Give mapping and peak-calling workflows a standard, reproducible way to obtain an Illumina iGenomes reference (and its
Bowtie2 index prefix) without guessing URLs or starting multi-gigabyte downloads by accident.

## When to Use

- "Where do I get hg38 / mm10 Bowtie2 indexes?" or "find the iGenomes URL for GRCh38".
- Check whether an iGenomes build exists and how large it is before downloading.
- Download and extract a full iGenomes bundle into a reference root, then report the Bowtie2 index prefix.
- Fetch a single file or index folder from AWS iGenomes instead of a whole bundle.

## When Not to Use

- Building custom references or indexes from FASTA (`bowtie2-build`, STAR, HISAT2): different workflow.
- Builds that iGenomes does not provide (for example T2T-CHM13, mm39, GENCODE-current annotation): say so and point to
  UCSC/Ensembl/GENCODE downloads instead.
- A local or site mirror already exists: reuse it; do not download a second copy.
- Listing every object in the bucket: the Illumina host has no listing; use the catalog, the Illumina iGenomes page, or probes.

## Required Inputs

- **Species folder, source, build** (for example `Homo_sapiens`, `UCSC`, `hg38`). Never guess the build: UCSC (`chr1`)
  and Ensembl/NCBI (`1`) naming are not interchangeable downstream.
- For downloads: **destination reference root** and the user's **explicit confirmation** of size and location.

## Optional Inputs

- Mirror: `illumina` (full tarball, default) or `aws` (per-file; `--awsPath` such as `Sequence/Bowtie2Index/`).
- `--keep-archive`, `--skip-index-check`, `--ignoreSpaceCheck` (fetch).

## Workflow

1. **Pick the entry.** List the catalog (sizes probed 2026-12-14):
   `python scripts/igenomes_url.py --list-catalog`. For builds not in the catalog, take names from the
   [Illumina iGenomes page](https://support.illumina.com/sequencing/sequencing_software/igenome.html) or the AWS iGenomes
   README and probe them.
2. **Probe (read-only).**
   `python scripts/igenomes_url.py --species-dir Homo_sapiens --source UCSC --build hg38 --probe --extract-root <dest>`
   prints the archive URL, `http_status`, size, and the future `bowtie2_index_prefix`. Exit 2 means not HTTP 200: fix
   the spelling (for example `Canis_familiaris`, `GRCm38`) before anything else.
   AWS variant: add `--mirror aws --awsPath Sequence/Bowtie2Index/` to get the `s3://` URI, HTTPS URL and an anonymous
   `aws s3 sync|cp --no-sign-request` command.
3. **Plan the download (default dry run).** Prepare `agentResults/igenomes-reference-<runId>/` with `agent_request.txt`
   and `agent_workflow.md`, then:
   ```bash
   python scripts/igenomes_fetch.py --species-dir Homo_sapiens --source UCSC --build hg38 --dest <refRoot> \
     --outputDir agentResults/igenomes-reference-<runId> --runId <runId> \
     --agentRequestFile agentResults/igenomes-reference-<runId>/agent_request.txt
   ```
   This sends one HEAD request, checks free space (about 2.2x the archive for download + extraction), writes logs and
   `run_metadata.json` (`status: dry_run`), and downloads nothing.
4. **Ask the user to confirm** the size, destination, and time. Only after a clear "yes", rerun the same command with
   `--confirmDownload`. Long downloads belong on a machine/session that will not be interrupted (or a batch job); an
   interrupted `.part` file resumes on rerun.
5. **Verify and hand off.** Check `run_metadata.json` (`status: success`, `bowtie2_index_prefix`) and
   `test -f <prefix>.1.bt2`. Report the prefix and the reference root to the calling workflow.

## Scripts

- `scripts/igenomes_url.py` (read-only): `--species-dir`, `--source`, `--build`, `--list-catalog`, `--catalog`, `--probe`,
  `--extract-root`, `--mirror illumina|aws`, `--awsPath`, `--json`. Exit codes: 0 ok, 1 bad input, 2 probe not HTTP 200.
  No files written.
- `scripts/igenomes_fetch.py`: `--url` or `--species-dir/--source/--build`, `--dest`, `--confirmDownload`,
  `--keep-archive`, `--skip-index-check`, `--ignoreSpaceCheck`, plus `--outputDir`, `--runId`, `--agentRequest[File]`,
  `--agentWorkflow[File]`. Side effects only with `--confirmDownload`: writes into `--dest`, deletes the downloaded
  archive after successful extraction (unless `--keep-archive`), never deletes anything else. Rejects archive members
  that are absolute, contain `..`, or link outside `--dest`.
- `scripts/run_logging.py`: logging and `run_metadata.json` helpers.

## Output Format

- `igenomes_url.py`: archive URL on the first line, then `key=value` lines (`bowtie2_index_prefix`, `http_status`,
  `content_length`, `content_length_human`, AWS keys), or one JSON object with `--json`.
- `igenomes_fetch.py`: reference tree `<dest>/<Species>/<Source>/<Build>/{Sequence,Annotation}/...` (iGenomes layout)
  and the run directory below.

## Reproducibility and documentation (CRITICAL)

Every fetch run (dry or confirmed) writes to `--outputDir` (default `./agentResults/igenomes-reference-<runId>/`):
`run_metadata.json` (URL, HTTP status, size, free space, mode, status, parameters, extracted member count, Bowtie2
prefix, outputs, citation keys), `logs/igenomes_fetch.log`, `logs/commands.log`, and `agent_request.txt` /
`agent_workflow.md` when provided. The reference data itself lives under `--dest`, not in the run directory. Report the
run directory, mode, URL, size, destination, and Bowtie2 prefix.

## Quality Checks

- Probe returned HTTP 200 before any download; the build matches the user's stated assembly and naming.
- Download only after explicit confirmation; `run_metadata.json` shows `status: success` and the archive size matched Content-Length.
- `test -f <bowtie2_index_prefix>.1.bt2` succeeds when an index is expected.
- `run_metadata.json`, `logs/igenomes_fetch.log`, `logs/commands.log` exist; no `ERROR` in the log.

## Failure and Escalation

- `http_status=404`: wrong species/source/build spelling or a build not on that mirror (galGal5 is Illumina-only); check
  the catalog or Illumina page; never download without HTTP 200.
- `http_status=0` / `URL error`: no network or proxy blocked; run where outbound HTTP(S) is allowed.
- `Not enough free space`: choose another `--dest` (the probe shows the need) or, if the user insists, `--ignoreSpaceCheck`.
- `Downloaded N bytes but Content-Length was M`: interrupted transfer; rerun the same command to resume.
- `Refusing to extract ... unsafe member(s)`: do not extract; report the archive as untrusted.
- `No */Sequence/Bowtie2Index/genome.1.bt2`: the bundle lacks that index; report the tree and offer BWA/other indexes or another source.

## Resources

- `assets/igenomes-catalog.tsv`: species, source, build, archive size, AWS availability, notes (probed 2026-12-14; sizes can change).
- [references/citations.md](references/citations.md): Illumina iGenomes and AWS iGenomes sources and terms.
- [examples/evaluation-prompts.md](examples/evaluation-prompts.md): trigger and behaviour cases.

## Attribution

The reference data are third-party: credit **Illumina iGenomes** and, when the AWS copy is used, **AWS iGenomes**
(ewels/AWS-iGenomes) plus the original assembly providers (UCSC, NCBI, Ensembl). Credit the **skill package**
(CAB-aiSkills `igenomes-reference`, author in `metadata.author` and AUTHORS.md) separately. Details:
[references/citations.md](references/citations.md).
