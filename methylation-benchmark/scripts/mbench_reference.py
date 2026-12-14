# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
# Part of the CAB-aiSkills `methylation-benchmark` skill. Released under the
# CreativeCommons BY-NC-SA 4.0 International License.
# File Name: mbench_reference.py
"""Build the reference CpG index and per-CpG genomic-context annotation used by every benchmark comparison.

Outputs (in ``<refDir>``):
    cpg_index.npz      chroms, offsets [n_chrom+1], pos [n_cpg] (0-based C of each + strand CpG).
    cpg_context.npz    one uint8 class array per context in ``mbench_common.CONTEXTS``, plus signed distances (bp,
                       int32) to the nearest TSS (strand-aware: negative = upstream), CGI centre, CTCF cCRE centre,
                       the scaled gene-body coordinate (float16: 0 = TSS, 1 = TES, NaN outside gene bodies) and
                       dist_gene (int32: 0 inside a gene body, else signed bp to the nearest TSS (negative, upstream)
                       or TES (positive, downstream) up to GENE_FLANK_MAX; NO_GENE further away).
    reference_manifest.json   input files, SHA-256, counts per class.

Annotation sources (hg38 defaults documented in references/annotations.md): UCSC cpgIslandExt and rmsk, GENCODE
GTF (basic transcripts of protein_coding and lncRNA genes), ENCODE SCREEN V3 cCREs.
"""

from __future__ import annotations

import gzip
import hashlib
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pysam

from mbench_common import CONTEXTS, DENSITY_EDGES, GENE_FLANK_MAX, LOG, NO_GENE, BenchInputError, write_json


def sha256(path: Path) -> str:
    """Return the SHA-256 hex digest of a file.

    Args:
        path (Path): File to hash.

    Returns:
        str: Hex digest.
    """
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def find_cpgs(fasta: Path, chroms: list[str]) -> tuple[list[str], np.ndarray, np.ndarray]:
    """Locate every CG dinucleotide on the + strand of the requested chromosomes.

    Args:
        fasta (Path): Indexed reference FASTA (``.fai`` required).
        chroms (list[str]): Chromosomes to scan, in output order.

    Returns:
        tuple[list[str], np.ndarray, np.ndarray]: chromosome names, offsets [n_chrom+1] into pos, pos [n_cpg]
        (int32, 0-based C coordinate).

    Raises:
        BenchInputError: When a chromosome is absent from the FASTA.
    """
    fa = pysam.FastaFile(str(fasta))
    have = set(fa.references)
    pos_all, offsets = [], [0]
    for c in chroms:
        if c not in have:
            raise BenchInputError(f"chromosome {c} not found in {fasta}; present: {len(have)} contigs")
        seq = np.frombuffer(fa.fetch(c).upper().encode(), dtype=np.uint8)
        # A CpG starts where base i is C and base i+1 is G (soft-masked bases were upper-cased).
        idx = np.flatnonzero((seq[:-1] == ord("C")) & (seq[1:] == ord("G"))).astype(np.int32)
        pos_all.append(idx)
        offsets.append(offsets[-1] + idx.size)
        LOG.info("CpGs on %s: %d", c, idx.size)
    return chroms, np.asarray(offsets, dtype=np.int64), np.concatenate(pos_all)


def paint(cls: np.ndarray, pos: np.ndarray, starts: np.ndarray, ends: np.ndarray, value: int,
          only_if: int | None = None) -> None:
    """Set ``cls[i] = value`` for CpGs whose position lies in any half-open interval [start, end).

    Uses a difference array over CpG ranks, so the cost is O(n_cpg + n_intervals log n_cpg).

    Args:
        cls (np.ndarray): Class array for one chromosome, modified in place, shape [n_cpg_chrom].
        pos (np.ndarray): Sorted CpG positions of the chromosome, shape [n_cpg_chrom].
        starts (np.ndarray): Interval starts (0-based).
        ends (np.ndarray): Interval ends (exclusive).
        value (int): Class code to write.
        only_if (int | None): When given, only CpGs currently holding this code are changed (priority painting).

    Returns:
        None.
    """
    if starts.size == 0:
        return
    lo = np.searchsorted(pos, starts, side="left")
    hi = np.searchsorted(pos, ends, side="left")
    diff = np.zeros(pos.size + 1, dtype=np.int32)
    np.add.at(diff, lo, 1)
    np.add.at(diff, hi, -1)
    inside = np.cumsum(diff[:-1]) > 0
    if only_if is not None:
        inside &= cls == only_if
    cls[inside] = value


def read_cgi(path: Path) -> pd.DataFrame:
    """Read UCSC cpgIslandExt (with bin column) or a 3-column BED of CpG islands.

    Args:
        path (Path): cpgIslandExt.txt[.gz] or BED.

    Returns:
        pd.DataFrame: chrom, start, end.
    """
    df = pd.read_csv(path, sep="\t", header=None, comment="#")
    if df.shape[1] >= 10 and str(df.iloc[0, 4]).startswith("CpG"):
        df = df.iloc[:, 1:4]
    else:
        df = df.iloc[:, 0:3]
    df.columns = ["chrom", "start", "end"]
    return df


def read_rmsk(path: Path) -> pd.DataFrame:
    """Read UCSC rmsk.txt[.gz] (genoName col 5, genoStart 6, genoEnd 7, repClass 11) or BED with class in column 4.

    Args:
        path (Path): Repeat annotation file.

    Returns:
        pd.DataFrame: chrom, start, end, cls (one of CONTEXTS['repeat'] except 'none').
    """
    df = pd.read_csv(path, sep="\t", header=None, comment="#", low_memory=False)
    if df.shape[1] >= 17:
        df = df[[5, 6, 7, 11]]
    else:
        df = df.iloc[:, [0, 1, 2, 3]]
    df.columns = ["chrom", "start", "end", "cls"]
    mapping = {"SINE": "SINE", "LINE": "LINE", "LTR": "LTR", "DNA": "DNA", "Satellite": "Satellite",
               "Simple_repeat": "Simple_low_complexity", "Low_complexity": "Simple_low_complexity"}
    df["cls"] = df["cls"].astype(str).str.rstrip("?").map(lambda c: mapping.get(c, "other_repeat"))
    return df


def read_ccre(path: Path) -> pd.DataFrame:
    """Read ENCODE SCREEN cCRE BED (classification in the last column, e.g. ``pELS,CTCF-bound``).

    Args:
        path (Path): cCRE BED.

    Returns:
        pd.DataFrame: chrom, start, end, cls (first token), ctcf_bound (bool).
    """
    df = pd.read_csv(path, sep="\t", header=None, comment="#")
    lab = df.iloc[:, -1].astype(str)
    out = pd.DataFrame({"chrom": df[0], "start": df[1], "end": df[2], "cls": lab.str.split(",").str[0],
                        "ctcf_bound": lab.str.contains("CTCF")})
    return out


GTF_ATTR = re.compile(r'(\S+) "([^"]*)"')


def read_gtf(path: Path, gene_types: tuple[str, ...] = ("protein_coding", "lncRNA")) -> dict[str, pd.DataFrame]:
    """Read GENCODE GTF features of basic transcripts of the requested gene types.

    Args:
        path (Path): GTF (gzip allowed).
        gene_types (tuple[str, ...]): gene_type values to keep (``lincRNA`` and ``antisense`` are mapped to lncRNA
            for older GENCODE releases).

    Returns:
        dict[str, pd.DataFrame]: ``transcript``, ``exon``, ``CDS``, ``UTR`` tables (chrom, start, end, strand,
        transcript_id, gene_id); UTR rows carry ``utr`` = 5 or 3.
    """
    keep_types = set(gene_types) | ({"lincRNA", "antisense"} if "lncRNA" in gene_types else set())
    rows: dict[str, list] = {"transcript": [], "exon": [], "CDS": [], "UTR": []}
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt") as fh:
        for line in fh:
            if line.startswith("#"):
                continue
            f = line.rstrip("\n").split("\t")
            feat = f[2]
            if feat not in ("transcript", "exon", "CDS", "UTR", "five_prime_UTR", "three_prime_UTR"):
                continue
            attrs = f[8]
            if 'tag "basic"' not in attrs:
                continue
            a = dict(GTF_ATTR.findall(attrs))
            if a.get("gene_type", a.get("gene_biotype")) not in keep_types:
                continue
            key = "UTR" if "UTR" in feat else feat
            rows[key].append((f[0], int(f[3]) - 1, int(f[4]), f[6], a.get("transcript_id"), a.get("gene_id"), feat))
    out = {k: pd.DataFrame(v, columns=["chrom", "start", "end", "strand", "transcript_id", "gene_id", "feat"])
           for k, v in rows.items()}
    tx = out["transcript"]
    # Classify generic GENCODE "UTR" rows as 5' or 3' by comparing with the CDS span of their transcript.
    utr = out["UTR"]
    if not utr.empty:
        cds_span = out["CDS"].groupby("transcript_id").agg(cs=("start", "min"), ce=("end", "max"))
        utr = utr.join(cds_span, on="transcript_id")
        plus = utr["strand"] == "+"
        is5 = np.where(plus, utr["end"] <= utr["cs"], utr["start"] >= utr["ce"])
        is5 = np.where(utr["feat"] == "five_prime_UTR", True, np.where(utr["feat"] == "three_prime_UTR", False, is5))
        utr["utr"] = np.where(is5, 5, 3)
        out["UTR"] = utr
    LOG.info("GTF: %d basic transcripts, %d exons, %d CDS, %d UTR", len(tx), len(out["exon"]), len(out["CDS"]), len(utr))
    return out


def signed_nearest(pos: np.ndarray, centres: np.ndarray, strands: np.ndarray | None = None,
                   cap: int = 10_000_000) -> np.ndarray:
    """Signed distance from each CpG to the nearest feature centre.

    Args:
        pos (np.ndarray): Sorted CpG positions, shape [n].
        centres (np.ndarray): Feature anchor positions (any order).
        strands (np.ndarray | None): '+'/'-' per centre; for '-' features the sign is flipped so negative always
            means upstream (5') of the feature.
        cap (int): Distance stored when the chromosome has no feature.

    Returns:
        np.ndarray: int32 distances, shape [n] (CpG - centre, strand-oriented).
    """
    if centres.size == 0:
        return np.full(pos.size, cap, dtype=np.int32)
    order = np.argsort(centres, kind="stable")
    c = centres[order].astype(np.int64)
    s = strands[order] if strands is not None else None
    j = np.searchsorted(c, pos)
    jl = np.clip(j - 1, 0, c.size - 1)
    jr = np.clip(j, 0, c.size - 1)
    dl = pos - c[jl]
    dr = pos - c[jr]
    use_r = np.abs(dr) < np.abs(dl)
    k = np.where(use_r, jr, jl)
    d = np.where(use_r, dr, dl)
    if s is not None:
        d = np.where(s[k] == "-", -d, d)
    return np.clip(d, -cap, cap).astype(np.int32)


def build_reference(fasta: Path, out_dir: Path, chroms: list[str], cgi: Path, rmsk: Path, gtf: Path,
                    ccre: Path | None, genome: str) -> dict:
    """Create the CpG index and context annotation files.

    Args:
        fasta (Path): Reference FASTA with ``.fai``.
        out_dir (Path): Output directory (created).
        chroms (list[str]): Chromosomes to include.
        cgi (Path): CpG islands (UCSC cpgIslandExt or BED).
        rmsk (Path): RepeatMasker (UCSC rmsk or BED with class).
        gtf (Path): GENCODE GTF.
        ccre (Path | None): ENCODE cCRE BED; context 'ccre' is 'none' everywhere when absent.
        genome (str): Genome label recorded in the manifest.

    Returns:
        dict: The manifest written to ``reference_manifest.json``.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    chroms, offsets, pos = find_cpgs(fasta, chroms)
    n = pos.size
    np.savez(out_dir / "cpg_index.npz", chroms=np.array(chroms), offsets=offsets, pos=pos)

    cgi_df, rmsk_df, gtf_t = read_cgi(cgi), read_rmsk(rmsk), read_gtf(gtf)
    ccre_df = read_ccre(ccre) if ccre else pd.DataFrame(columns=["chrom", "start", "end", "cls", "ctcf_bound"])
    ctx = {k: np.zeros(n, dtype=np.uint8) for k in CONTEXTS}
    ctx["ctcf_bound"] = np.zeros(n, dtype=np.uint8)
    dist_tss = np.zeros(n, dtype=np.int32)
    dist_cgi = np.zeros(n, dtype=np.int32)
    dist_ctcf = np.zeros(n, dtype=np.int32)
    genebody = np.full(n, np.nan, dtype=np.float16)
    dist_gene = np.full(n, NO_GENE, dtype=np.int32)
    code = {k: {v: i for i, v in enumerate(vals)} for k, vals in CONTEXTS.items()}

    for ci, c in enumerate(chroms):
        a, b = offsets[ci], offsets[ci + 1]
        p = pos[a:b].astype(np.int64)
        # CGI neighbourhood: paint widest first (shelf), then shore, then island.
        g = cgi_df[cgi_df.chrom == c]
        cls = np.zeros(p.size, dtype=np.uint8)
        for lab, flank in (("shelf", 4000), ("shore", 2000)):
            paint(cls, p, (g.start - flank).clip(lower=0).to_numpy(), (g.end + flank).to_numpy(), code["cgi"][lab])
        paint(cls, p, g.start.to_numpy(), g.end.to_numpy(), code["cgi"]["island"])
        ctx["cgi"][a:b] = cls
        dist_cgi[a:b] = signed_nearest(p, ((g.start + g.end) // 2).to_numpy())

        # Gene structure: paint lowest priority first so higher-priority classes overwrite.
        tx = gtf_t["transcript"][gtf_t["transcript"].chrom == c]
        tss = np.where(tx.strand == "+", tx.start, tx.end - 1)
        up_s = np.where(tx.strand == "+", tss - 5000, tss + 1000)
        up_e = np.where(tx.strand == "+", tss - 1000, tss + 5000)
        cls = np.zeros(p.size, dtype=np.uint8)
        paint(cls, p, np.clip(up_s, 0, None), up_e, code["gene"]["upstream_1to5kb"])
        paint(cls, p, tx.start.to_numpy(), tx.end.to_numpy(), code["gene"]["intron"])
        ex = gtf_t["exon"][gtf_t["exon"].chrom == c]
        paint(cls, p, ex.start.to_numpy(), ex.end.to_numpy(), code["gene"]["exon_other"])
        cds = gtf_t["CDS"][gtf_t["CDS"].chrom == c]
        paint(cls, p, cds.start.to_numpy(), cds.end.to_numpy(), code["gene"]["cds"])
        utr = gtf_t["UTR"][gtf_t["UTR"].chrom == c]
        if not utr.empty:
            u3, u5 = utr[utr.utr == 3], utr[utr.utr == 5]
            paint(cls, p, u3.start.to_numpy(), u3.end.to_numpy(), code["gene"]["utr3"])
            paint(cls, p, u5.start.to_numpy(), u5.end.to_numpy(), code["gene"]["utr5"])
        pr_s = np.where(tx.strand == "+", tss - 1000, tss - 500)
        pr_e = np.where(tx.strand == "+", tss + 500, tss + 1000)
        paint(cls, p, np.clip(pr_s, 0, None), pr_e, code["gene"]["promoter_1kb"])
        ctx["gene"][a:b] = cls
        dist_tss[a:b] = signed_nearest(p, tss, tx.strand.to_numpy())

        # Scaled gene body for metagene profiles: one representative (longest) transcript per gene.
        # genebody = relative position inside the body (0 = TSS, 1 = TES); dist_gene = 0 inside a body, otherwise the
        # signed distance (bp) to the nearest TSS (negative, upstream) or TES (positive, downstream) within
        # GENE_FLANK_MAX. Bodies take precedence over flanks; overlapping bodies: the gene that starts first.
        if not tx.empty:
            t2 = tx.assign(length=tx.end - tx.start).sort_values("length", ascending=False).drop_duplicates("gene_id")
            t2 = t2.sort_values("start")
            gb = np.full(p.size, np.nan, dtype=np.float32)
            dg = np.full(p.size, NO_GENE, dtype=np.int64)
            spans = list(zip(t2.start.to_numpy(), t2.end.to_numpy(), t2.strand.to_numpy()))
            for st, en, sd in spans:
                lo, hi = np.searchsorted(p, st), np.searchsorted(p, en)
                if hi <= lo:
                    continue
                rel = (p[lo:hi] - st) / max(en - st, 1)
                if sd == "-":
                    rel = 1.0 - rel
                free = dg[lo:hi] == NO_GENE
                gb[lo:hi][free] = rel[free]
                dg[lo:hi][free] = 0
            for st, en, sd in spans:
                for a0, a1, ref_bp, left in ((st - GENE_FLANK_MAX, st, st, True), (en, en + GENE_FLANK_MAX, en - 1, False)):
                    lo, hi = np.searchsorted(p, max(a0, 0)), np.searchsorted(p, a1)
                    if hi <= lo:
                        continue
                    d = p[lo:hi] - ref_bp  # left side: negative; right side: positive
                    if sd == "-":
                        d = -d  # on the minus strand the left side is downstream of the TES
                    cur = dg[lo:hi]
                    take = (cur != 0) & (np.abs(d) < np.abs(cur))
                    cur[take] = d[take]
            genebody[a:b] = gb.astype(np.float16)
            dist_gene[a:b] = dg.astype(np.int32)

        # Repeats: paint in reverse priority so SINE (most frequent CpG-bearing) wins on overlaps.
        r = rmsk_df[rmsk_df.chrom == c]
        cls = np.zeros(p.size, dtype=np.uint8)
        for lab in reversed(CONTEXTS["repeat"][1:]):
            rr = r[r.cls == lab]
            paint(cls, p, rr.start.to_numpy(), rr.end.to_numpy(), code["repeat"][lab])
        ctx["repeat"][a:b] = cls

        # ENCODE cCREs.
        e = ccre_df[ccre_df.chrom == c]
        cls = np.zeros(p.size, dtype=np.uint8)
        for lab in reversed(CONTEXTS["ccre"][1:]):
            ee = e[e.cls == lab]
            paint(cls, p, ee.start.to_numpy(), ee.end.to_numpy(), code["ccre"][lab])
        ctx["ccre"][a:b] = cls
        cb = np.zeros(p.size, dtype=np.uint8)
        eb = e[e.ctcf_bound.astype(bool)]
        paint(cb, p, eb.start.to_numpy(), eb.end.to_numpy(), 1)
        ctx["ctcf_bound"][a:b] = cb
        dist_ctcf[a:b] = signed_nearest(p, ((eb.start + eb.end) // 2).to_numpy())

        # Local CpG density (+-50 bp) and singleton status (+-10 bp), from the CpG positions themselves.
        n50 = np.searchsorted(p, p + 51) - np.searchsorted(p, p - 50) - 1
        ctx["density"][a:b] = (np.searchsorted(np.asarray(DENSITY_EDGES), n50, side="right") - 1).astype(np.uint8)
        n10 = np.searchsorted(p, p + 11) - np.searchsorted(p, p - 10) - 1
        ctx["neighbour"][a:b] = (n10 > 0).astype(np.uint8)
        LOG.info("annotated %s", c)

    np.savez(out_dir / "cpg_context.npz", dist_tss=dist_tss, dist_cgi=dist_cgi, dist_ctcf=dist_ctcf,
             genebody=genebody, dist_gene=dist_gene, **ctx)
    counts = {k: {lab: int((ctx[k] == i).sum()) for i, lab in enumerate(CONTEXTS[k])} for k in CONTEXTS}
    manifest = {"genome": genome, "n_cpg": int(n), "chroms": chroms, "gene_flank_max_bp": GENE_FLANK_MAX,
                "inputs": {k: {"path": str(v), "sha256": sha256(v)} for k, v in
                           (("fasta_fai", Path(str(fasta) + ".fai")), ("cgi", cgi), ("rmsk", rmsk), ("gtf", gtf),
                            ("ccre", ccre)) if v},
                "context_counts": counts, "contexts": CONTEXTS,
                "definitions": {"cgi": "island = UCSC CGI; shore = 0-2 kb; shelf = 2-4 kb; open_sea = rest",
                                "gene": "exclusive by priority promoter_1kb (TSS-1000..+500) > utr5 > utr3 > cds > "
                                        "exon_other > intron > upstream_1to5kb > intergenic; GENCODE basic "
                                        "protein_coding+lncRNA transcripts",
                                "density": "other CpGs within +-50 bp", "neighbour": "singleton = no CpG within +-10 bp"}}
    write_json(out_dir / "reference_manifest.json", manifest)
    return manifest


def load_reference(ref_dir: Path) -> tuple[list[str], np.ndarray, np.ndarray]:
    """Load the CpG index.

    Args:
        ref_dir (Path): Directory written by :func:`build_reference`.

    Returns:
        tuple[list[str], np.ndarray, np.ndarray]: chroms, offsets [n_chrom+1], pos [n_cpg].

    Raises:
        BenchInputError: When the index is missing.
    """
    f = ref_dir / "cpg_index.npz"
    if not f.exists():
        raise BenchInputError(f"reference CpG index not found: {f} (run `mbench.py reference` first)")
    with np.load(f) as z:
        return [str(c) for c in z["chroms"]], z["offsets"], z["pos"]


def load_context(ref_dir: Path) -> dict[str, np.ndarray]:
    """Load the per-CpG context arrays.

    Args:
        ref_dir (Path): Reference directory.

    Returns:
        dict[str, np.ndarray]: Context name to array, shape [n_cpg] each.
    """
    with np.load(ref_dir / "cpg_context.npz") as z:
        return {k: z[k] for k in z.files}
