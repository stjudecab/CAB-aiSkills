#!/usr/bin/env python3
# Copyright (c) 2026 Wojciech Rosikiewicz && St Jude Children's Research Hospital.
# Part of the CAB-aiSkills `chip-atlas-explorer` skill.
"""Shared ChIP-Atlas client helpers, URL templates, and validation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union
from urllib.parse import urljoin

import requests

DEFAULT_BASE_URL = "https://chip-atlas.org"
DATA_HOST = "https://chip-atlas.dbcls.jp/data"

QVAL_CANONICAL = {"05", "10", "20", "50"}

# Maps user-facing q-value inputs to ChIP-Atlas threshold codes.
QVAL_ALIASES: Dict[str, str] = {
    "5": "05",
    "05": "05",
    "1e-5": "05",
    "1e-05": "05",
    "1E-05": "05",
    "1e-5.0": "05",
    "10": "10",
    "1e-10": "10",
    "1E-10": "10",
    "20": "20",
    "1e-20": "20",
    "50": "50",
    "1e-50": "50",
}


class ChipAtlasError(Exception):
    """Base error for ChIP-Atlas skill operations."""


class GenomeValidationError(ChipAtlasError):
    """Raised when a genome assembly is missing or unknown."""


class QvalValidationError(ChipAtlasError):
    """Raised when a q-value threshold is invalid for the genome."""


@dataclass
class EndpointResult:
    """HTTP response wrapper with provenance."""

    data: Any
    source_endpoint: str
    base_url: str

    def with_source(self) -> Dict[str, Any]:
        if isinstance(self.data, dict):
            out = dict(self.data)
            out.setdefault("source_endpoint", self.source_endpoint)
            out.setdefault("base_url", self.base_url)
            return out
        return {
            "data": self.data,
            "source_endpoint": self.source_endpoint,
            "base_url": self.base_url,
        }


def normalize_qval(raw: Optional[str]) -> str:
    """Normalize user q-value input to ChIP-Atlas threshold code (05, 10, 20, 50).

    Args:
        raw: User-supplied threshold string.

    Returns:
        Canonical two-digit string code.

    Raises:
        QvalValidationError: When the value cannot be mapped.
    """
    if raw is None or str(raw).strip() == "":
        return "05"
    key = str(raw).strip()
    if key in QVAL_ALIASES:
        return QVAL_ALIASES[key]
    lowered = key.lower()
    if lowered in QVAL_ALIASES:
        return QVAL_ALIASES[lowered]
    if re.fullmatch(r"0[0-9]", key):
        return key
    raise QvalValidationError(f"Unrecognized q-value threshold: {raw}")


def experiment_bigwig_url(genome: str, expid: str) -> str:
    """Build individual experiment bigWig URL (ChIP/ATAC/DNase)."""
    return f"{DATA_HOST}/{genome}/eachData/bw/{expid}.bw"


def experiment_bed_url(genome: str, expid: str, qval: str) -> str:
    """Build individual experiment peak BED URL."""
    q = normalize_qval(qval)
    return f"{DATA_HOST}/{genome}/eachData/bed{q}/{expid}.{q}.bed"


def experiment_bigbed_url(genome: str, expid: str, qval: str) -> str:
    """Build individual experiment BigBed URL."""
    q = normalize_qval(qval)
    return f"{DATA_HOST}/{genome}/eachData/bb{q}/{expid}.{q}.bb"


def bisulfite_methyl_bigwig_url(genome: str, expid: str) -> str:
    return f"{DATA_HOST}/{genome}/eachData/bs/methyl/{expid}.bw"


def bisulfite_cover_bigwig_url(genome: str, expid: str) -> str:
    return f"{DATA_HOST}/{genome}/eachData/bs/cover/{expid}.bw"


def target_genes_url(genome: str, protein: str, distance: str = "10kb") -> str:
    return f"{DATA_HOST}/{genome}/target/{protein}.{distance}.tsv"


def colocalization_url(genome: str, protein: str, cell_type_class: str) -> str:
    safe_cell = cell_type_class.replace(" ", "_")
    return f"{DATA_HOST}/{genome}/colo/{protein}.{safe_cell}.tsv"


class ChipAtlasHTTPClient:
    """Thin HTTP client for official ChIP-Atlas REST endpoints."""

    def __init__(self, base_url: str = DEFAULT_BASE_URL, timeout_seconds: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout_seconds
        self._session = requests.Session()
        self._genomes_cache: Optional[List[str]] = None
        self._search_endpoint_used: Optional[str] = None

    def _get(self, path: str, params: Optional[Dict[str, Any]] = None) -> EndpointResult:
        url = urljoin(self.base_url + "/", path.lstrip("/"))
        response = self._session.get(url, params=params, timeout=self.timeout)
        response.raise_for_status()
        try:
            payload = response.json()
        except json.JSONDecodeError:
            payload = response.text
        return EndpointResult(payload, url, self.base_url)

    def _post_json(self, path: str, body: Dict[str, Any]) -> EndpointResult:
        url = urljoin(self.base_url + "/", path.lstrip("/"))
        response = self._session.post(url, json=body, timeout=self.timeout)
        response.raise_for_status()
        payload = response.json()
        return EndpointResult(payload, url, self.base_url)

    def list_genomes(self) -> EndpointResult:
        return self._get("/data/list_of_genome.json")

    def get_genomes(self) -> List[str]:
        if self._genomes_cache is None:
            result = self.list_genomes()
            genomes = result.data
            if not isinstance(genomes, list):
                raise ChipAtlasError(f"Unexpected genome list payload: {type(genomes)}")
            self._genomes_cache = [str(g) for g in genomes]
        return list(self._genomes_cache)

    def validate_genome(self, genome: str) -> str:
        if not genome or not str(genome).strip():
            raise GenomeValidationError(
                "Reference genome assembly is required for downloads, intersections, or signal "
                "analysis. ChIP-Atlas separates files by genome assembly, and cross-assembly "
                "intersections are invalid. Provide one of the available assemblies, e.g. hg38 "
                "or hg19 for human."
            )
        g = str(genome).strip()
        available = self.get_genomes()
        if g not in available:
            raise GenomeValidationError(
                f"Unknown genome assembly '{g}'. Available: {', '.join(available)}"
            )
        return g

    def list_experiment_types(self) -> EndpointResult:
        return self._get("/data/list_of_experiment_types.json")

    def list_sample_types(self, genome: str, ag_class: str) -> EndpointResult:
        genome = self.validate_genome(genome)
        return self._get(
            "/data/sample_types",
            params={"genome": genome, "agClass": ag_class},
        )

    def list_antigens(self, genome: str, ag_class: str, cl_class: str) -> EndpointResult:
        genome = self.validate_genome(genome)
        return self._get(
            "/data/chip_antigen",
            params={"genome": genome, "agClass": ag_class, "clClass": cl_class},
        )

    def list_cell_types(self, genome: str, ag_class: str, cl_class: str) -> EndpointResult:
        genome = self.validate_genome(genome)
        return self._get(
            "/data/cell_type",
            params={"genome": genome, "agClass": ag_class, "clClass": cl_class},
        )

    def experiment_types_hierarchy(self, genome: str, cl_class: str) -> EndpointResult:
        genome = self.validate_genome(genome)
        return self._get(
            "/data/experiment_types",
            params={"genome": genome, "clClass": cl_class},
        )

    def get_experiment_list(self) -> EndpointResult:
        return self._get("/data/ExperimentList.json")

    def get_experiment_metadata(self, expid: str) -> EndpointResult:
        return self._get("/data/exp_metadata.json", params={"expid": expid})

    def get_colocalization_index(self, genome: str) -> EndpointResult:
        genome = self.validate_genome(genome)
        return self._get("/data/colo_analysis.json", params={"genome": genome})

    def get_target_genes_index(self) -> EndpointResult:
        return self._get("/data/target_genes_analysis.json")

    def get_qvalue_range(self, genome: str) -> EndpointResult:
        genome = self.validate_genome(genome)
        return self._get("/qvalue_range", params={"genome": genome})

    def validate_qval_for_genome(self, genome: str, qval: str) -> str:
        normalized = normalize_qval(qval)
        result = self.get_qvalue_range(genome)
        allowed = result.data
        if isinstance(allowed, list):
            allowed_set = {str(x) for x in allowed}
            if normalized not in allowed_set:
                raise QvalValidationError(
                    f"q-value '{qval}' (normalized {normalized}) not in genome {genome} "
                    f"allowed values: {sorted(allowed_set)}"
                )
        return normalized

    def search_experiments(
        self,
        query: str,
        genome: Optional[str] = None,
        limit: int = 20,
    ) -> EndpointResult:
        params: Dict[str, Any] = {"q": query, "limit": max(1, min(100, int(limit)))}
        if genome:
            params["genome"] = self.validate_genome(genome)
        try:
            result = self._get("/data/search", params=params)
            self._search_endpoint_used = result.source_endpoint
            return result
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 404:
                alt_params = {"query": query, "limit": params["limit"]}
                if genome:
                    alt_params["genome"] = params["genome"]
                result = self._get("/data/search_experiments", params=alt_params)
                self._search_endpoint_used = result.source_endpoint
                return result
            raise

    def get_bed_download_url(self, condition: Dict[str, str]) -> EndpointResult:
        genome = self.validate_genome(condition["genome"])
        body = {"condition": dict(condition)}
        body["condition"]["genome"] = genome
        if "qval" in body["condition"]:
            body["condition"]["qval"] = normalize_qval(body["condition"]["qval"])
        return self._post_json("/download", body)

    def health(self) -> EndpointResult:
        result = self.list_genomes()
        return EndpointResult(
            {"status": "ok", "genome_count": len(result.data) if isinstance(result.data, list) else None},
            result.source_endpoint,
            self.base_url,
        )


def parse_bed_line(line: str, line_number: int) -> Tuple[str, int, int, List[str]]:
    """Parse one BED line; return chrom, start, end, extra columns.

    Raises:
        ValueError: On malformed intervals.
    """
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or stripped.startswith("track"):
        raise ValueError("skip")
    parts = stripped.split("\t")
    if len(parts) < 3:
        raise ValueError(f"Line {line_number}: expected >=3 BED columns")
    chrom = parts[0]
    try:
        start = int(parts[1])
        end = int(parts[2])
    except ValueError as exc:
        raise ValueError(f"Line {line_number}: invalid coordinates") from exc
    if end < start:
        raise ValueError(f"Line {line_number}: end < start ({end} < {start})")
    if start < 0:
        raise ValueError(f"Line {line_number}: negative start coordinate")
    return chrom, start, end, parts


def load_bed_intervals(path: str) -> List[Dict[str, Any]]:
    """Load BED intervals from file."""
    intervals: List[Dict[str, Any]] = []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for idx, line in enumerate(handle, start=1):
            try:
                chrom, start, end, parts = parse_bed_line(line, idx)
            except ValueError as exc:
                if str(exc) == "skip":
                    continue
                raise
            intervals.append(
                {
                    "chrom": chrom,
                    "start": start,
                    "end": end,
                    "line": line.rstrip("\n"),
                    "parts": parts,
                }
            )
    return intervals


def intervals_overlap(a_start: int, a_end: int, b_start: int, b_end: int, min_bp: int = 1) -> bool:
    overlap = min(a_end, b_end) - max(a_start, b_start)
    return overlap >= min_bp


def fraction_overlap_query(q_start: int, q_end: int, r_start: int, r_end: int) -> float:
    q_len = max(q_end - q_start, 1)
    overlap = max(0, min(q_end, r_end) - max(q_start, r_start))
    return overlap / q_len


def write_output(payload: Any, output_path: Optional[str], fmt: str = "json") -> None:
    if not output_path:
        if fmt == "json":
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            raise ChipAtlasError("TSV output requires --output")
        return
    if fmt == "json":
        with open(output_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
    else:
        raise ChipAtlasError("Use script-specific TSV writers for table output")
