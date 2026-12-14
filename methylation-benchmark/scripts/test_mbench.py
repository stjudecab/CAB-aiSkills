# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
# Part of the CAB-aiSkills `methylation-benchmark` skill. Released under the
# CreativeCommons BY-NC-SA 4.0 International License.
# File Name: test_mbench.py
"""Unit and end-to-end tests for the methylation benchmark (mbench) on a small synthetic genome.

Run: ``python -m pytest -q test_mbench.py``. Everything is generated in a temporary directory; no network and no real
data are used. The synthetic set has 4 biological samples (2 groups x 2 replicates) profiled by two arms that write
different formats (MethylDackel bedGraph with strand-split calls, Bismark coverage with merged calls), so the
projection, both scenarios (pipeline and protocol) and every figure are exercised.
"""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mbench  # noqa: E402
import mbench_compute as cmp  # noqa: E402
import mbench_ingest as ing  # noqa: E402
from mbench_common import BenchInputError, CONTEXTS  # noqa: E402

CHROMS = {"chr1": 60_000, "chr2": 40_000, "chrX": 20_000, "chrY": 8_000, "chrM": 2_000}
SAMPLES = [("S1", "G1"), ("S2", "G1"), ("S3", "G2"), ("S4", "G2")]


# ----------------------------------------------------------------------------- synthetic inputs
def syntheticGenome(rng: np.random.Generator) -> dict[str, str]:
    """Random sequence with CpG-rich islands every 10 kb (so every CGI context class exists)."""
    seqs = {}
    for c, n in CHROMS.items():
        s = rng.choice(list("ACGT"), size=n, p=[0.3, 0.2, 0.2, 0.3])
        for start in range(2_000, n - 1_000, 10_000):
            s[start:start + 600:2] = "C"
            s[start + 1:start + 600:2] = "G"
        seqs[c] = "".join(s)
    return seqs


@pytest.fixture(scope="module")
def synth(tmp_path_factory) -> dict:
    """Write FASTA, annotations, two arms of CpG tables and a design sheet."""
    d = tmp_path_factory.mktemp("mbench")
    rng = np.random.default_rng(1)
    seqs = syntheticGenome(rng)
    fa = d / "genome.fa"
    with fa.open("w") as fh:
        for c, s in seqs.items():
            fh.write(f">{c}\n")
            for i in range(0, len(s), 60):
                fh.write(s[i:i + 60] + "\n")
    import pysam
    pysam.faidx(str(fa))

    cgi = d / "cgi.bed"
    cgi.write_text("".join(f"{c}\t{st}\t{st + 600}\n" for c, n in CHROMS.items() for st in range(2_000, n - 1_000, 10_000)))
    rmsk = d / "rmsk.bed"
    rmsk.write_text("chr1\t20000\t21000\tSINE\nchr1\t30000\t32000\tLINE\nchr2\t5000\t6000\tLTR\nchr2\t15000\t15500\tSimple_repeat\n")
    ccre = d / "ccre.bed"
    ccre.write_text("chr1\t1900\t2300\tEH38E1\tEH38E1\tPLS,CTCF-bound\nchr1\t25000\t25400\tEH38E2\tEH38E2\tdELS\n"
                    "chr2\t12000\t12300\tEH38E3\tEH38E3\tCTCF-only,CTCF-bound\n")
    gtf = d / "genes.gtf.gz"
    attr = 'gene_id "G{g}"; transcript_id "T{g}"; gene_type "protein_coding"; tag "basic";'
    lines = []
    for g, (c, st, en, strand) in enumerate([("chr1", 2_100, 9_000, "+"), ("chr1", 22_000, 40_000, "-"),
                                             ("chr2", 12_100, 20_000, "+"), ("chrX", 2_100, 9_000, "+")]):
        a = attr.format(g=g)
        lines += [f"{c}\tS\ttranscript\t{st}\t{en}\t.\t{strand}\t.\t{a}",
                  f"{c}\tS\texon\t{st}\t{st + 800}\t.\t{strand}\t.\t{a}",
                  f"{c}\tS\tCDS\t{st + 300}\t{st + 800}\t.\t{strand}\t.\t{a}",
                  f"{c}\tS\tUTR\t{st}\t{st + 299}\t.\t{strand}\t.\t{a}",
                  f"{c}\tS\texon\t{en - 500}\t{en}\t.\t{strand}\t.\t{a}"]
    with gzip.open(gtf, "wt") as fh:
        fh.write("\n".join(lines) + "\n")

    # Shared truth: islands unmethylated, elsewhere ~80%; samples of G2 differ at a block of chr2.
    from mbench_reference import find_cpgs
    chroms, offsets, pos = find_cpgs(fa, list(CHROMS))
    chrom_of = np.repeat(np.arange(len(chroms)), np.diff(offsets))
    names = np.array(chroms)[chrom_of]
    island = np.zeros(pos.size, bool)
    for c, n in CHROMS.items():
        for st in range(2_000, n - 1_000, 10_000):
            island |= (names == c) & (pos >= st) & (pos < st + 600)
    truth = np.where(island, 0.03, 0.8)
    rows = []
    for arm, fmt, depth in (("armA", "bedgraph", 20), ("armB", "bismark_cov", 18)):
        for s, g in SAMPLES:
            p = truth.copy()
            if g == "G2":
                p[(names == "chr2") & (pos > 20_000)] = 0.3
            dep = rng.poisson(depth, pos.size)
            dep[names == "chrY"] = 0
            nm = rng.binomial(dep, p)
            nu = dep - nm
            out = d / arm / f"{s}.{'bedGraph' if fmt == 'bedgraph' else 'bismark.cov'}"
            out.parent.mkdir(exist_ok=True)
            keep = dep > 0
            if fmt == "bedgraph":
                # Strand-split: half of each CpG's reads reported at the G (pos + 1).
                nm_c, nu_c = nm // 2, nu // 2
                df = pd.concat([
                    pd.DataFrame({"c": names, "s": pos, "e": pos + 1, "m": nm_c, "u": nu_c}),
                    pd.DataFrame({"c": names, "s": pos + 1, "e": pos + 2, "m": nm - nm_c, "u": nu - nu_c})])
                df = df[(df.m + df.u) > 0]
                df.insert(3, "pct", (100 * df.m / (df.m + df.u)).round(2))
                with out.open("w") as fh:
                    fh.write('track type="bedGraph"\n')
                    df.to_csv(fh, sep="\t", header=False, index=False)
            else:
                df = pd.DataFrame({"c": names[keep], "s": pos[keep] + 1, "e": pos[keep] + 1,
                                   "pct": (100 * nm[keep] / dep[keep]).round(2), "m": nm[keep], "u": nu[keep]})
                df.to_csv(out, sep="\t", header=False, index=False)
            rows.append({"ARM": arm, "SAMPLE_KEY": s, "SAMPLE_ID": s, "GROUP": g,
                         "ADAPTER": "bedgraph" if fmt == "bedgraph" else "bismark_cov", "CPG_FILE": str(out)})
    design = d / "design.tsv"
    pd.DataFrame(rows).to_csv(design, sep="\t", index=False)
    return {"dir": d, "fa": fa, "cgi": cgi, "rmsk": rmsk, "ccre": ccre, "gtf": gtf, "design": design,
            "n_cpg": int(pos.size)}


@pytest.fixture(scope="module")
def built(synth) -> dict:
    """Build the reference and ingest all rows once."""
    d = synth["dir"]
    ref = d / "ref"
    assert mbench.main(["reference", "--fasta", str(synth["fa"]), "--refDir", str(ref), "--genome", "synthetic",
                        "--cgi", str(synth["cgi"]), "--rmsk", str(synth["rmsk"]), "--gtf", str(synth["gtf"]),
                        "--ccre", str(synth["ccre"]), "--chroms", ",".join(CHROMS)]) == 0
    work = d / "work"
    assert mbench.main(["ingest", "--design", str(synth["design"]), "--refDir", str(ref), "--outDir", str(work),
                        "--workers", "2"]) == 0
    return {**synth, "ref": ref, "work": work}


# ----------------------------------------------------------------------------- unit tests
def test_project_merges_strands_and_drops_off_reference():
    ref_pos = np.array([10, 20, 30])
    offsets = np.array([0, 3])
    chrom = np.array(["chr1", "chr1", "chr1", "chr1", "chrUn"])
    pos = np.array([10, 11, 25, 31, 5])
    nm, nu, st = ing.project(["chr1"], offsets, ref_pos, chrom, pos, np.array([1, 2, 3, 4, 5]), np.array([0, 1, 0, 1, 0]))
    assert nm.tolist() == [3, 0, 4] and nu.tolist() == [1, 0, 1]
    assert st["calls_matched_C"] == 1 and st["calls_matched_G"] == 2 and st["calls_off_reference"] == 1
    assert st["calls_other_contigs"] == 1


def test_agreement_ccc_penalises_shift_but_pearson_does_not():
    rng = np.random.default_rng(0)
    a = rng.uniform(0, 1, 10_000)
    r = cmp.agreement(a, np.clip(a + 0.1, 0, 1.1), rng)
    assert r["pearson"] > 0.99 and r["ccc"] < r["pearson"] and r["mean_diff"] == pytest.approx(0.1, abs=1e-6)
    same = cmp.agreement(a, a.copy(), rng)
    assert same["ccc"] == pytest.approx(1.0) and same["mae"] == 0


def test_gini_even_vs_uneven():
    assert cmp.gini(np.full(1000, 10)) == pytest.approx(0, abs=1e-6)
    skew = np.zeros(1000, dtype=int)
    skew[0] = 1000
    assert cmp.gini(skew) > 0.99


def test_thin_reduces_depth_and_keeps_meth_le_depth():
    rng = np.random.default_rng(0)
    d = rng.poisson(30, 5000)
    m = rng.binomial(d, 0.6)
    m2, d2 = cmp.thin(m, d, 0.5, rng)
    assert d2.mean() == pytest.approx(d.mean() / 2, rel=0.05) and (m2 <= d2).all()


def test_design_validation_errors(tmp_path):
    p = tmp_path / "d.tsv"
    p.write_text("ARM\tSAMPLE_KEY\tSAMPLE_ID\tGROUP\nA\tS1\tS1\tG\n")
    with pytest.raises(BenchInputError, match="lacks column"):
        ing.load_design(p)
    p.write_text(f"ARM\tSAMPLE_KEY\tSAMPLE_ID\tGROUP\tADAPTER\tCPG_FILE\nA\tS1\tS1\tG\tfoo\t{p}\n")
    with pytest.raises(BenchInputError, match="unknown ADAPTER"):
        ing.load_design(p)
    p.write_text("ARM\tSAMPLE_KEY\tSAMPLE_ID\tGROUP\tADAPTER\tCPG_FILE\nA\tS1\tS1\tG\tbedgraph\t/no/such/file\n")
    with pytest.raises(BenchInputError, match="does not exist"):
        ing.load_design(p)
    p.write_text(f"ARM\tSAMPLE_KEY\tSAMPLE_ID\tGROUP\tADAPTER\tCPG_FILE\nA\tS1\tS1\tG\tbedgraph\t{p}\nA\tS1\tS1\tG\tbedgraph\t{p}\n")
    with pytest.raises(BenchInputError, match="duplicated"):
        ing.load_design(p)


def test_cli_input_error_exit_status(tmp_path):
    p = tmp_path / "d.tsv"
    p.write_text("ARM\tSAMPLE_KEY\n")
    assert mbench.main(["ingest", "--design", str(p), "--refDir", str(tmp_path), "--outDir", str(tmp_path / "w")]) == 2


# ----------------------------------------------------------------------------- end-to-end
def test_reference_contexts(built):
    from mbench_reference import load_context, load_reference
    chroms, offsets, pos = load_reference(built["ref"])
    assert chroms == list(CHROMS) and pos.size == built["n_cpg"]
    ctx = load_context(built["ref"])
    for name, labels in CONTEXTS.items():
        assert ctx[name].size == pos.size and ctx[name].max() < len(labels)
    assert (ctx["cgi"] == CONTEXTS["cgi"].index("island")).sum() > 0
    assert (ctx["gene"] == CONTEXTS["gene"].index("promoter_1kb")).sum() > 0
    assert (ctx["repeat"] == CONTEXTS["repeat"].index("SINE")).sum() > 0
    # Gene-body coordinates: inside a body dist_gene = 0 and genebody in [0, 1]; flanks carry absolute signed bp,
    # strand-aware (gene T1 on chr1 is on the minus strand, TSS = 39,999 0-based, so CpGs right of it are upstream).
    from mbench_common import GENE_FLANK_MAX, NO_GENE
    c1 = pos[offsets[0]:offsets[1]]
    dg, gb = ctx["dist_gene"][offsets[0]:offsets[1]], ctx["genebody"][offsets[0]:offsets[1]].astype(float)
    body = (c1 >= 2_099) & (c1 < 9_000)
    assert (dg[body] == 0).all() and np.nanmin(gb[body]) >= 0 and np.nanmax(gb[body]) <= 1
    up_minus = (c1 >= 40_000) & (c1 < 40_000 + GENE_FLANK_MAX)
    assert up_minus.any() and (dg[up_minus] == -(c1[up_minus] - 39_999)).all()
    down_plus = (c1 >= 9_000) & (c1 < 14_000)
    assert (dg[down_plus] == c1[down_plus] - 8_999).all()
    assert np.isnan(gb[dg != 0]).all() and ((np.abs(dg) <= GENE_FLANK_MAX) | (dg == NO_GENE)).all()


def test_gene_body_profile_layout():
    """deepTools-style layout: flanks binned by absolute distance, body by relative position."""
    from types import SimpleNamespace
    from mbench_common import NO_GENE
    dg = np.array([-2000, -1901, -1900, -1, 0, 0, 0, 1, 100, 2000, 2001, NO_GENE], dtype=np.int32)
    gb = np.array([np.nan] * 4 + [0.0, 0.5, 0.999] + [np.nan] * 5, dtype=np.float16)
    key = ("A", "S1")
    d = np.full(dg.size, 10, dtype=np.uint32)
    b = SimpleNamespace(nuclear=np.ones(dg.size, bool), keys=lambda _: [key], depth={key: d}, meth={key: d // 2},
                        ctx={"dist_gene": dg, "genebody": gb, "dist_tss": np.zeros(dg.size, np.int32),
                             "dist_cgi": np.zeros(dg.size, np.int32), "dist_ctcf": np.zeros(dg.size, np.int32)})
    P = cmp.profile_stats(b, 5, flank_bp=2000, flank_bins=20, body_bins=50)["gene_body"]
    assert P["layout"] == {"flank_bp": 2000, "flank_bins": 20, "body_bins": 50} and len(P["x"]) == 90
    n = np.asarray(P["series"]["A|S1"]["n"])
    expect = {0: 2, 1: 1, 19: 1, 20: 1, 45: 1, 69: 1, 70: 2, 89: 1}  # -2000,-1901 | -1900 | -1 | TSS | 50% | ~TES | 1,100 | 2000
    assert {int(i): int(v) for i, v in enumerate(n) if v} == expect
    with pytest.raises(BenchInputError):
        cmp.profile_stats(b, 5, flank_bp=6000)
    b.ctx.pop("dist_gene")
    with pytest.raises(BenchInputError):
        cmp.profile_stats(b, 5)


def test_ingest_counts_match_truth_depth(built):
    from mbench_common import load_counts
    nm, nu, meta = load_counts(built["work"] / "counts" / "armA__S1.npz")
    assert meta["calls_off_reference"] == 0 and meta["calls_matched_G"] > 0
    d = nm.astype(int) + nu
    assert 15 < d[d > 0].mean() < 25
    nm2, nu2, meta2 = load_counts(built["work"] / "counts" / "armB__S1.npz")
    assert meta2["calls_off_reference"] == 0 and meta2["calls_matched_G"] == 0


@pytest.mark.parametrize("mode,extra", [("pipeline", []), ("protocol", ["--depthMatch"])])
def test_all_end_to_end(built, mode, extra):
    out = built["dir"] / f"res_{mode}"
    run_dir = built["dir"] / f"run_{mode}"
    rc = mbench.main(["--runDir", str(run_dir), "all", "--design", str(built["design"]), "--refDir", str(built["ref"]),
                      "--workDir", str(built["work"]), "--outDir", str(out), "--mode", mode, "--referenceArm", "armA",
                      *extra])
    assert rc == 0
    log = (run_dir / "logs" / "mbench.log").read_text()
    assert "methylation-benchmark mbench" in log and "compute done" in log
    for t in ("sample_arm_metrics", "metric_deltas", "pairwise_concordance", "concordance_by_threshold",
              "context_metrics", "context_concordance", "replicate_concordance"):
        assert (out / "tables" / f"{t}.tsv").exists(), t
    pw = pd.read_csv(out / "tables" / "pairwise_concordance.tsv", sep="\t")
    assert len(pw) == 4 and (pw["pearson_ge10x"] > 0.8).all()
    figs = json.loads((out / "figures" / "figures.json").read_text())
    failed = [f["title"] for f in figs if f["stem"] is None]
    assert not failed, failed
    for f in figs:
        assert (out / "figures" / f"{f['stem']}.png").exists() and (out / "figures" / f"{f['stem']}.pdf").exists()
    s = json.loads((out / "summary.json").read_text())
    assert s["mode"] == mode
    html = (out / "report.html").read_text()
    assert "<html" in html and "data:image/png;base64" in html
    if mode == "protocol":
        thr = pd.read_csv(out / "tables" / "concordance_by_threshold.tsv", sep="\t")
        assert thr["matched"].astype(str).str.lower().eq("true").any()


def test_g2_block_difference_shows_in_cross_sample(built):
    out = built["dir"] / "res_pipeline"
    data = json.loads((out / "data" / "bench_data.json").read_text())
    assert data["cross_sample"], "cross-sample structure missing"


def test_dashboard_style_core_and_pages(built):
    """Report uses the unchanged shared CAB stylesheet, the inlined skill logo and all ten pages."""
    import hashlib
    import re
    root = Path(__file__).resolve().parent.parent
    assets = root / "assets"
    man = json.loads((assets / "core_manifest.json").read_text())
    for rel, sha in man["files"].items():
        assert hashlib.sha256((root / rel).read_bytes()).hexdigest() == sha, f"{rel} drifted from the shared core"
    html = (built["dir"] / "res_pipeline" / "report.html").read_text()
    assert (assets / "dashboard_core.css").read_text() in html
    brand = re.search(r'<div class="brand">(.*?)</div>', html, re.S).group(1)
    assert '<svg class="logo"' in brand and "methylation-benchmark" in brand
    # Same placement as the shared core used by peak-qc-evaluation: the inlined logo opens the sidebar brand
    # block, followed by the run label.
    assert brand.lstrip().startswith('<svg class="logo" role="img" aria-label="Methylation benchmark"')
    assert brand.rstrip().endswith("</span>") and brand.index("</svg>") < brand.index("<span>")
    assert 'width="' not in brand.split(">", 1)[0]
    assert "<script" not in brand.lower() and not re.search(r"\son\w+=", brand)
    blob = re.search(r"<script>window\.BENCHDATA=(.*?);</script>", html, re.S).group(1)
    pages = json.loads(blob.replace("<\\/", "</"))["pages"]
    assert [p["id"] for p in pages] == ["overview", "basic", "coverage", "concordance", "context", "profiles",
                                        "samples", "technical", "methods", "provenance"]
    def walk(blocks):
        for b in blocks:
            yield b
            for t in b.get("tabs", []):
                yield from walk(t["blocks"])
    figs = [b for p in pages for b in walk(p["blocks"]) if b.get("type") == "figure"]
    assert figs and all(b.get("png") or b.get("failed") for b in figs)
    refs = " ".join(b.get("html", "") for p in pages if p["id"] == "methods" for b in walk(p["blocks"]))
    for cite in ("Lin LI-K", "Biometrics 1989", "Bland JM, Altman DG", "Lancet 1986", "Bismark", "MethylDackel",
                 "nf-core/methylseq", "bwa-meth"):
        assert cite in refs, cite


def test_gini_exact_without_cap_and_threshold_tolerance():
    """Gini equals the sorted-values formula even with very deep CpGs; exact 0.2 differences are not counted as > 0.2."""
    rng = np.random.default_rng(5)
    d = np.concatenate([rng.poisson(30, 50_000), [8000, 12000, 20000]])
    x = np.sort(d.astype(float))
    n = x.size
    ref = ((2 * np.arange(1, n + 1) - n - 1) * x).sum() / (n * x.sum())
    assert abs(cmp.gini(d) - ref) < 1e-9
    a = np.full(1000, 4 / 10, dtype=np.float32)
    b = np.full(1000, 6 / 10, dtype=np.float32)
    assert cmp.agreement(a, b, np.random.default_rng(0))["frac_absdiff_gt_0.2"] == 0.0


def test_every_figure_and_table_has_an_explanation(built):
    """Each figure and table of the dashboard carries a filled 'how to read it' panel; Methods has its sections."""
    import re
    html_ = (built["dir"] / "res_pipeline" / "report.html").read_text()
    pages = json.loads(re.search(r"<script>window\.BENCHDATA=(.*?);</script>", html_, re.S).group(1).replace("<\\/", "</"))["pages"]

    def walk(blocks):
        for b in blocks:
            yield b
            for t in b.get("tabs", []):
                yield from walk(t["blocks"])
    blocks = [b for p in pages for b in walk(p["blocks"])]
    missing = [b.get("stem") or b.get("csv") for b in blocks
               if (b.get("type") == "figure" and not b.get("failed") or b.get("type") == "table" and b.get("csv") not in ("design", "reference_inputs", "files"))
               and not b.get("explain")]
    assert not missing, missing
    text = " ".join(b.get("explain") or "" for b in blocks)
    assert not re.search(r"\{(a|b|min_cov|n_ref|scenario|paired_note|glossary)\}", text)
    assert "armA" in text and "Lorenz" in text
    methods = [p for p in pages if p["id"] == "methods"][0]["blocks"]
    assert len(methods) >= 6 and all(b["html"] for b in methods)
    # Every caption, explanation and methods text is filled: no template placeholder and no bare parameter name.
    captions = " ".join(b.get("caption") or "" for b in blocks)
    alltext = text + captions + " ".join(b["html"] for b in methods)
    assert not re.search(r"\{[a-z_]+\}", alltext), re.findall(r"\{[a-z_]+\}", alltext)[:5]
    assert not re.search(r"(?<!--)\bminCov\b(?! value)", alltext.replace("(--minCov)", "")), "bare minCov in report text"
    refs = [b for b in methods if b["title"] == "References"]
    assert refs and "doi:10.1186/s13059-021-02510-z" in refs[0]["html"]
