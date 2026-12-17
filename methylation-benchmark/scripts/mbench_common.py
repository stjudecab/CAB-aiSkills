# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
# Part of the CAB-aiSkills `methylation-benchmark` skill. Released under the
# CreativeCommons BY-NC-SA 4.0 International License.
# File Name: mbench_common.py
"""Shared constants, logging, palettes and array I/O for the methylation benchmark (mbench) scripts.

The benchmark compares two or more *arms* (pipelines, protocols, kits, labs) that profiled the same biological
samples. Every per-sample CpG table is projected onto one reference CpG index (all CpG dinucleotides of the
primary chromosomes of the genome build, strands merged, 0-based coordinate of the C on the + strand), so every
comparison is made position by position on identical CpG sets.

Units used throughout:
    depth / coverage: number of informative reads (methylated + unmethylated calls) at a CpG, strands merged.
    beta: methylated / (methylated + unmethylated), a fraction in [0, 1]; percentages are only used for display.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import numpy as np

LOG = logging.getLogger("mbench")

# Okabe-Ito colour-blind-safe palette (arm colours cycle through it).
OKABE_ITO = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#F0E442", "#000000"]
GREY = "#8C8C8C"

PRIMARY_CHROMS_HUMAN = [f"chr{i}" for i in range(1, 23)] + ["chrX", "chrY", "chrM"]
PRIMARY_CHROMS_MOUSE = [f"chr{i}" for i in range(1, 20)] + ["chrX", "chrY", "chrM"]

# Coverage thresholds (reads) used for coverage curves and concordance-vs-threshold analyses.
DEPTH_THRESHOLDS = (1, 3, 5, 10, 15, 20, 30)
CURVE_MAX_DEPTH = 100

# Categorical genomic-context codes stored in the reference annotation (uint8 arrays, one value per CpG).
CONTEXTS: dict[str, list[str]] = {
    # CpG island neighbourhood (UCSC cpgIslandExt): shores = 0-2 kb from the island, shelves = 2-4 kb.
    "cgi": ["open_sea", "shelf", "shore", "island"],
    # Exclusive gene-structure class by priority (GENCODE basic transcripts of protein-coding and lncRNA genes):
    # promoter (TSS -1 kb..+500 bp) > 5'UTR > 3'UTR > CDS exon > other exon > intron > upstream (TSS -5..-1 kb) > intergenic.
    "gene": ["intergenic", "upstream_1to5kb", "intron", "exon_other", "cds", "utr3", "utr5", "promoter_1kb"],
    # RepeatMasker class (UCSC rmsk repClass), first class painted wins in the order of REPEAT_ORDER.
    "repeat": ["none", "SINE", "LINE", "LTR", "DNA", "Satellite", "Simple_low_complexity", "other_repeat"],
    # ENCODE SCREEN V3 cCRE class (first token of the classification).
    "ccre": ["none", "PLS", "pELS", "dELS", "CTCF-only", "DNase-H3K4me3"],
    # Local CpG density: number of other CpGs within +-50 bp (100 bp window).
    "density": ["0", "1", "2-3", "4-6", "7-10", "11+"],
    # Singleton (no other CpG within +-10 bp) versus clustered CpGs, as in Liu et al. 2021 (Genome Biology 22:295).
    "neighbour": ["singleton", "non_singleton"],
}
DENSITY_EDGES = (0, 1, 2, 4, 7, 11)  # lower edges of the density classes above
# Gene-body metaprofile: flanks are stored up to this distance (bp); NO_GENE marks CpGs farther from any gene.
GENE_FLANK_MAX = 5000
NO_GENE = 2_147_483_647


def setup_logging(verbose: bool = False, log_file: Path | None = None) -> None:
    """Configure logging: timestamped messages to stderr and, optionally, to a plain-text log file.

    Args:
        verbose (bool): Use DEBUG level instead of INFO.
        log_file (Path | None): Also write the log here (for example ``<runDir>/logs/mbench.log``);
            parent directories are created. ``None`` logs to stderr only.

    Returns:
        None.
    """
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if log_file is not None:
        log_file = Path(log_file)
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, handlers=handlers, force=True,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s", datefmt="%Y-%m-%dT%H:%M:%S")
    for noisy in ("fontTools", "matplotlib"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


class BenchInputError(Exception):
    """Raised for missing or malformed benchmark inputs (exit status 2 in the CLI)."""


def write_json(path: Path, obj: object) -> None:
    """Write an object as indented JSON, creating parent directories.

    Args:
        path (Path): Output file.
        obj (object): JSON-serialisable object.

    Returns:
        None.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


def check_finite(name: str, stage: str, arr: np.ndarray) -> None:
    """Fail fast when a float array contains NaN or Inf where finite values are required.

    Args:
        name (str): Variable or artifact name for the error message.
        stage (str): Processing stage for the error message.
        arr (np.ndarray): Array to check.

    Returns:
        None.

    Raises:
        FloatingPointError: When any element is not finite.
    """
    bad = ~np.isfinite(arr)
    if bad.any():
        raise FloatingPointError(f"non-finite values in {name} during {stage}: {int(bad.sum())} of {arr.size}")


def save_counts(path: Path, n_meth: np.ndarray, n_unmeth: np.ndarray, meta: dict) -> None:
    """Save per-CpG methylated and unmethylated counts aligned to the reference CpG index.

    Args:
        path (Path): Output ``.npz`` file.
        n_meth (np.ndarray): Methylated read counts, shape [n_ref_cpg], uint32.
        n_unmeth (np.ndarray): Unmethylated read counts, shape [n_ref_cpg], uint32.
        meta (dict): Provenance (source file, adapter, counts of off-reference records).

    Returns:
        None.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, nM=n_meth.astype(np.uint32), nU=n_unmeth.astype(np.uint32), meta=json.dumps(meta))


def load_counts(path: Path) -> tuple[np.ndarray, np.ndarray, dict]:
    """Load counts written by :func:`save_counts`.

    Args:
        path (Path): ``.npz`` file.

    Returns:
        tuple[np.ndarray, np.ndarray, dict]: nM [n_ref_cpg], nU [n_ref_cpg], metadata.
    """
    with np.load(path, allow_pickle=False) as z:
        return z["nM"], z["nU"], json.loads(str(z["meta"]))


def arm_colours(arms: list[str]) -> dict[str, str]:
    """Assign Okabe-Ito colours to arms in their declared order.

    Args:
        arms (list[str]): Arm labels.

    Returns:
        dict[str, str]: Arm label to hex colour.
    """
    return {a: OKABE_ITO[i % len(OKABE_ITO)] for i, a in enumerate(arms)}


def all_rows(meta: dict) -> list[dict]:
    """Design rows plus pooled (ARM, GROUP) rows when the benchmark paired arms by group (``--pairBy group``).

    Args:
        meta (dict): bench_data meta.

    Returns:
        list[dict]: Rows with SAMPLE_KEY, LABEL, GROUP and ROLE.
    """
    return list(meta["design_rows"]) + list(meta.get("pooled_design_rows") or [])
