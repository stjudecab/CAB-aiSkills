# Citations and layered attribution

## Contents

- Layer 1: skill package
- Layer 2: bundled scripts
- Layer 3: data sources and external tools
- Copy-paste methods text

Follow the repository three-layer policy: [../../docs/attribution.md](../../docs/attribution.md).

## Layer 1: skill package

CAB-aiSkills `igenomes-reference` skill: credit the skill author(s) in [../../AUTHORS.md](../../AUTHORS.md) and
`metadata.author` in [SKILL.md](../SKILL.md). This credits the catalog, URL builder, and fetch workflow only.

## Layer 2: bundled scripts

- `scripts/igenomes_url.py`, `scripts/igenomes_fetch.py`, `scripts/run_logging.py`: Copyright Wojciech Rosikiewicz &&
  St Jude (see file headers).
- `assets/igenomes-catalog.tsv`: curated subset of the Illumina iGenomes table; sizes from HTTP HEAD probes on 2026-12-14.

## Layer 3: data sources and external tools

There is no method paper for iGenomes; cite the resources by name and URL, and cite the underlying assembly and
annotation providers for the build you used.

| Resource | Citation | Key |
|----------|----------|-----|
| **Illumina iGenomes** | Illumina, Inc. iGenomes: ready-to-use reference sequences and annotations. [support.illumina.com/sequencing/sequencing_software/igenome.html](https://support.illumina.com/sequencing/sequencing_software/igenome.html); tarball host `igenomes.illumina.com.s3-website-us-east-1.amazonaws.com` | `illumina-igenomes` |
| **AWS iGenomes** | Ewels P, et al. AWS-iGenomes: Illumina iGenomes on AWS S3 (`s3://ngi-igenomes/igenomes/`, region eu-west-1). [github.com/ewels/AWS-iGenomes](https://github.com/ewels/AWS-iGenomes) | `aws-igenomes` |
| **Assembly providers** | UCSC Genome Browser ([genome.ucsc.edu](https://genome.ucsc.edu/)), NCBI ([ncbi.nlm.nih.gov/datasets/genome](https://www.ncbi.nlm.nih.gov/datasets/genome/)), Ensembl ([ensembl.org](https://www.ensembl.org/)): cite the provider matching the `source` folder | `assembly-provider` |
| **Bowtie2** (indexes shipped in bundles) | Langmead B, Salzberg SL. Fast gapped-read alignment with Bowtie 2. *Nature Methods* 2012;9(4):357-359. [doi:10.1038/nmeth.1923](https://doi.org/10.1038/nmeth.1923) | `bowtie2` |
| **AWS CLI** (optional, folder sync) | Amazon Web Services. AWS Command Line Interface. [aws.amazon.com/cli](https://aws.amazon.com/cli/) | `aws-cli` |

Use of the downloaded data is governed by Illumina's and the original providers' terms; this skill does not
redistribute reference data. iGenomes annotation snapshots are frozen (many are several years old); state the bundle
and source in methods.

## Copy-paste methods text

> Reads were aligned to the UCSC hg38 reference and Bowtie2 index from Illumina iGenomes
> (https://support.illumina.com/sequencing/sequencing_software/igenome.html), downloaded on <date> with the CAB-aiSkills
> `igenomes-reference` skill (skill author(s) per AUTHORS.md; repository URL). The archive URL and size are recorded in
> `run_metadata.json`.

Do not cite the skill author(s) as authors of the reference data.
