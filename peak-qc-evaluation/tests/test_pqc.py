#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: test_pqc.py
# Description:
# Tests for peak-qc-evaluation. Run from the skill directory: python -m pytest tests -q (or python -m unittest discover -s tests -v); needs numpy, pandas, scipy, matplotlib, pyBigWig, adjustText.
# Part of the CAB-aiSkills peak-qc-evaluation skill.
#########################################################################

"""Tests for peak-qc-evaluation. Run from the skill directory: python -m pytest tests -q (or python -m unittest discover -s tests -v); needs numpy, pandas, scipy, matplotlib, pyBigWig, adjustText."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

os.environ.setdefault("PEAK_QC_EVALUATION_SKIP_ENV_BOOTSTRAP", "1")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE if (HERE / "pqc_common.py").is_file() else HERE.parent / "scripts"))
import pqc_assess as pa  # noqa: E402
import pqc_common as pc  # noqa: E402
import pqc_context as pcx  # noqa: E402
import pqc_evaluate as pe  # noqa: E402
import pqc_inputs as pi  # noqa: E402
import pqc_peaks as pk  # noqa: E402
import pqc_plots as pl  # noqa: E402
import pqc_run as prun  # noqa: E402
import pqc_replicates as pr  # noqa: E402

TARGETS = pc.load_targets()
DOC = pc.load_thresholds()


class CommonTests(unittest.TestCase):
    def test_to_float_missing_and_percent(self):
        self.assertIsNone(pc.to_float("N/A"))
        self.assertIsNone(pc.to_float("skipped"))
        self.assertEqual(pc.to_float("99.5%"), 99.5)
        self.assertEqual(pc.to_float("1,234"), 1234.0)
        with self.assertRaises(ValueError):
            pc.to_float("abc")
        with self.assertRaises(ValueError):
            pc.to_float("inf")

    def test_histone_normalisation(self):
        self.assertEqual(pc.normalise_histone("1000011_GM12878_DMSO_H3K27me3.hg38"), "H3K27me3")
        self.assertEqual(pc.normalise_histone("x_K27ac_y"), "H3K27ac")
        self.assertIsNone(pc.normalise_histone("BRD4_rep1"))

    def test_inference_groups_replicates_and_controls(self):
        a = pc.infer_sample_fields("1000011_GM12878_DMSO_H3K27me3.hg38", TARGETS)
        b = pc.infer_sample_fields("1000012_GM12878_DMSO_H3K27me3.hg38", TARGETS)
        self.assertEqual((a["target"], a["condition"]), (b["target"], b["condition"]))
        self.assertEqual(a["target_class"], "histone_broad")
        c = pc.infer_sample_fields("input1", TARGETS)
        self.assertEqual(c["target_class"], "control")
        d = pc.infer_sample_fields("1000021_R1-DMSO_BRD4.hg38", TARGETS)
        self.assertEqual(d["target"], "unknown")
        self.assertEqual(d["inference_confidence"], "low")

    def test_assay_class_mapping(self):
        self.assertEqual(pc.assay_class("chip", "histone_broad"), "chip_histone_broad")
        self.assertEqual(pc.assay_class("cutrun", "control"), "cutrun_control")
        self.assertEqual(pc.assay_class("atac", "unknown"), "atac")

    def test_robust_z_constant_values(self):
        self.assertEqual(pc.robust_z([5, 5, 5, 5]), [0.0] * 4)
        z = pc.robust_z([10, 11, 10, 12, 50])
        self.assertGreater(z[-1], 3.5)


class PeakTests(unittest.TestCase):
    def setUp(self):
        self.a = pd.DataFrame({"chrom": ["chr1"] * 3, "start": [100, 500, 900], "end": [200, 600, 1000], "score": [3.0, 2.0, 1.0]})
        self.b = pd.DataFrame({"chrom": ["chr1"] * 2, "start": [150, 950], "end": [250, 1100], "score": [1.0, 2.0]})

    def test_fraction_overlapping(self):
        self.assertAlmostEqual(pk.fraction_overlapping(self.a, self.b), 2 / 3)
        self.assertAlmostEqual(pk.fraction_overlapping(self.b, self.a), 1.0)
        self.assertTrue(np.isnan(pk.fraction_overlapping(self.a.iloc[0:0], self.b)))

    def test_touching_intervals_do_not_overlap(self):
        t = pd.DataFrame({"chrom": ["chr1"], "start": [200], "end": [300], "score": [1.0]})
        self.assertEqual(pk.fraction_overlapping(self.a.iloc[[0]], t), 0.0)

    def test_bp_jaccard(self):
        j, inter, union, _ = pk.bp_jaccard(self.a, self.b)
        self.assertEqual(inter, 50 + 50)
        self.assertEqual(union, (100 + 100 + 100) + (100 + 150) - 100)
        self.assertAlmostEqual(j, inter / union)

    def test_support_counts_and_chaining(self):
        s = pk.support_counts({"s1": self.a, "s2": self.b})
        self.assertEqual(int((s["support"] == 2).sum()), 2)
        self.assertEqual(int(s["support"].max()), 2)

    def test_top_n_requires_scores(self):
        self.assertEqual(len(pk.top_n(self.a, 2)), 2)
        nan = self.a.copy()
        nan.loc[0, "score"] = np.nan
        self.assertIsNone(pk.top_n(nan, 2))

    def test_read_peaks_with_track_line(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x.narrowPeak"
            f.write_text('track name="x" description="y z"\nchr1\t10\t20\tn\t5\t.\t1\t7.5\t3\t4\n')
            df = pk.read_peaks(f, "narrow")
            self.assertEqual(len(df), 1)
            self.assertEqual(df.loc[0, "score"], 7.5)
            bad = Path(d) / "bad.bed"
            bad.write_text("chr1\t20\t10\n")
            with self.assertRaises(ValueError):
                pk.read_peaks(bad)


class RuleTests(unittest.TestCase):
    def row(self, **kw):
        base = {"sample": "s", "assay_class": "chip_tf", "is_control": False, "usable_fragments": 25e6, "mapping_pct": 95.0, "dup_pct": 10.0,
                "peaks_primary": 5000.0, "peaks_any": 5000.0, "rsc": 1.2, "nsc": 1.2, "frip": 0.05, "frip_context": "test", "frag_len": 200.0}
        base.update(kw)
        return pd.Series(base)

    def rules(self, row, genome=None):
        return {r["id"]: r for r in (pa.evaluate_rule(rule, row, DOC, genome, {"expected_peaks_cfg": pa.EXPECTED_PEAKS_DEFAULT}) for rule in DOC["rules"])}

    def test_tf_depth_tiers(self):
        self.assertEqual(self.rules(self.row())["depth"]["status"], "PASS")
        self.assertEqual(self.rules(self.row(usable_fragments=15e6))["depth"]["status"], "WARN")
        r = self.rules(self.row(usable_fragments=3e6))["depth"]
        self.assertEqual((r["status"], r["severity"]), ("FAIL", "critical"))

    def test_vendor_grade_never_fails(self):
        row = self.row(assay_class="cuttag_histone", dup_pct=95.0)
        self.assertEqual(self.rules(row)["duplication"]["status"], "WARN")

    def test_broad_mark_crosscorrelation_not_applicable(self):
        r = self.rules(self.row(assay_class="chip_histone_broad", rsc=0.1))["crosscorr"]
        self.assertFalse(r["applicable"])
        self.assertEqual(r["status"], "NA")

    def test_missing_metric_is_na_not_pass(self):
        r = self.rules(self.row(frip=np.nan))["frip"]
        self.assertEqual(r["status"], "NA")
        self.assertIn("not available", r["reason"])

    def test_no_peaks_is_critical(self):
        r = self.rules(self.row(peaks_any=0.0, peaks_primary=0.0))["no_peaks"]
        self.assertEqual((r["status"], r["severity"]), ("FAIL", "critical"))

    def test_atac_tss_requires_genome(self):
        row = self.row(assay_class="atac", tss_enrichment=6.0)
        self.assertEqual(self.rules(row)["tss_enrichment"]["status"], "NA")
        self.assertEqual(self.rules(row, "hg38")["tss_enrichment"]["status"], "WARN")
        self.assertEqual(self.rules(self.row(assay_class="atac", tss_enrichment=3.0), "hg38")["tss_enrichment"]["status"], "FAIL")

    def test_control_with_many_peaks_fails(self):
        row = self.row(assay_class="chip_control", is_control=True, peaks_primary=2500.0)
        self.assertEqual(self.rules(row)["peaks_control"]["status"], "FAIL")

    def test_verdict_policy(self):
        def res(status, sev="major", core=None):
            return {"id": core or "x", "status": status, "severity": sev, "applicable": True, "enrichment": False, "title": "t"}
        enrich = {"id": "peaks", "status": "PASS", "severity": "major", "applicable": True, "enrichment": True, "title": "p"}
        base = [res("PASS", core="depth"), res("PASS", core="mapping"), res("PASS", core="duplication"), enrich]
        self.assertEqual(pa.verdict_from(base, DOC)[0], "GOOD")
        self.assertEqual(pa.verdict_from(base + [res("WARN")], DOC)[0], "ACCEPTABLE")
        self.assertEqual(pa.verdict_from(base + [res("FAIL")], DOC)[0], "CAUTION")
        self.assertEqual(pa.verdict_from(base + [res("FAIL"), res("FAIL")], DOC)[0], "POOR")
        self.assertEqual(pa.verdict_from(base + [res("FAIL", "critical")], DOC)[0], "POOR")
        na_enrich = [dict(enrich, status="NA")]
        self.assertEqual(pa.verdict_from(base[:3] + na_enrich, DOC)[0], "INCONCLUSIVE")
        self.assertEqual(pa.verdict_from(base[:3] + na_enrich, DOC, is_control=True)[0], "GOOD")


class GroupTests(unittest.TestCase):
    def mats(self, m):
        return {"genomewide": {"spearman": np.array(m, float)}}

    def test_outlier_detected_with_three_replicates(self):
        m = [[1, .9, .2], [.9, 1, .2], [.2, .2, 1]]
        idx = {"a": 0, "b": 1, "c": 2}
        g = pr.analyse_group("g", ["a", "b", "c"], idx, self.mats(m), [], [], DOC["replicates"])
        self.assertEqual([o["sample"] for o in g["outliers"]], ["c"])
        self.assertEqual(g["verdict"], "OUTLIER_PRESENT")

    def test_two_replicates_cannot_name_outlier(self):
        m = [[1, .3], [.3, 1]]
        g = pr.analyse_group("g", ["a", "b"], {"a": 0, "b": 1}, self.mats(m), [], [], DOC["replicates"])
        self.assertEqual(g["outliers"], [])
        self.assertEqual(g["verdict"], "DISCORDANT")
        self.assertTrue(any("two replicates" in n for n in g["notes"]))

    def test_replicates_no_better_than_control_are_discordant(self):
        m = [[1, .75, .74], [.75, 1, .74], [.74, .74, 1]]
        g = pr.analyse_group("g", ["a", "b"], {"a": 0, "b": 1, "ctl": 2}, self.mats(m), [], ["ctl"], DOC["replicates"])
        self.assertEqual(g["verdict"], "DISCORDANT")

    def test_top_share_and_curves(self):
        x = np.zeros(1000)
        x[0] = 1
        self.assertAlmostEqual(pr.top_share(x, 0.01), 1.0)
        self.assertTrue(np.isnan(pr.top_share(np.zeros(10), 0.1)))
        m = np.column_stack([x, np.ones(1000)])
        curves = pr.signal_curves(m, ["peaky", "flat"], points=50)
        peaky = curves[curves["sample"] == "peaky"]
        self.assertTrue((np.diff(peaky["cum_signal_fraction"].to_numpy()) >= -1e-12).all())
        self.assertAlmostEqual(float(peaky["cum_signal_fraction"].iloc[0]), 1.0)
        flat = curves[curves["sample"] == "flat"]
        self.assertAlmostEqual(float(flat["cum_signal_fraction"].iloc[-1]), 1.0, places=6)
        prof = pr.signal_profile(m, ["peaky", "flat"], {})
        self.assertIn("top01_share", prof.columns)

    def test_methods_template_complete(self):
        import pqc_report as prep
        tpl = prep.load_methods()
        for m in tpl["methods"]:
            for k in m.get("refs", []):
                self.assertIn(k, tpl["references"], k)
            for key in ("title", "what", "how", "example", "reading", "limits"):
                self.assertTrue(m.get(key), (m.get("id"), key))
        self.assertEqual(prep.signal_reading(0.2, 0.5, tpl["bands"]).split()[0], "more")
        self.assertTrue(prep.signal_reading(0.2, 0.00001, tpl["bands"]).startswith("degenerate"))
        self.assertIn("similar", prep.signal_reading(0.0, 0.5, tpl["bands"]))
        self.assertIn("less", prep.signal_reading(-0.3, 0.5, tpl["bands"]))

    def test_gini(self):
        self.assertAlmostEqual(pr.gini(np.ones(100)), 0.0, places=6)
        x = np.zeros(100)
        x[0] = 1
        self.assertGreater(pr.gini(x), 0.95)


def write_bigwig(path: Path, chroms: dict[str, int], signal: dict[str, np.ndarray], step: int = 100) -> None:
    import pyBigWig
    bw = pyBigWig.open(str(path), "w")
    bw.addHeader(list(chroms.items()))
    for c, n in chroms.items():
        arr = signal[c]
        starts = np.arange(0, n - step + 1, step, dtype=np.int64)
        bw.addEntries([c] * len(starts), [int(s) for s in starts], ends=[int(s + step) for s in starts], values=[float(v) for v in arr[: len(starts)]])
    bw.close()


class IngestSchemaTests(unittest.TestCase):
    def test_peakqc_both_generations_and_legacy_frip(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "Stats").mkdir()
            (root / "Peaks").mkdir()
            (root / "Peaks" / "sampleA.narrow_HiQ.filter.narrowPeak").write_text("chr1\t10\t90\tn\t5\t.\t1\t5\t3\t40\n")
            (root / "Peaks" / "noC_sampleA.narrow_HiQ.filter.narrowPeak").write_text("chr1\t10\t90\tn\t5\t.\t1\t5\t3\t40\nchr1\t200\t300\tm\t5\t.\t1\t4\t3\t40\n")
            legacy = ("sampleName\tpeakType\tactuallyPeakCalled\tfragSize\tantigen\tcellType\tgroup\tReads\tMapped\tNonDupMapped\tMpd%\tDup%\tFinalFragment\tQtag\tRSC\tnarrow_noC_HiQ\tbroad_noC_HiQ\tFRiP_primary\n"
                      "sampleA\tnarrow\tnarrow\t180\tCTCF\tn/a\tIP\t30000000\t29000000\t26000000\t96.7\t10.5\t25000000\t2\t1.5\t2\tn/a\t0.04\n")
            (root / "Stats" / "summary_statistics.tsv").write_text(legacy)
            df, rep = pi.ingest(root, None, None, None, None, "auto", None, None)
            r = df.iloc[0]
            self.assertEqual(rep["layout"]["layout"], "peakqc")
            self.assertEqual(r["target"], "CTCF")
            self.assertEqual(r["usable_fragments"], 25000000)
            self.assertEqual(r["peaks_primary"], 1)  # control-paired file wins and the file is counted, not the table
            self.assertEqual(r["peaks_noc"], 2)
            (root / "Stats" / "summary_statistics.extended.tsv").write_text(
                "sample_name\tantigen\tcontrol_sample_name\ttotal_read_records\tnonduplicate_mapped_reads\tmapping_pct\tduplicate_pct\teligible_extended_read_records\tnsc\trsc\tnarrow_noC_HiQ\tnarrow_ctrl_HiQ\tfrip_narrow_no_control\tfrip_narrow_paired_control\n"
                "sampleA\tCTCF\tN/A\t30000000\t26000000\t96.7\t10.5\t25000000\t1.2\t1.5\t2\t1\tN/A\t0.07\n")
            df2, _ = pi.ingest(root, None, None, None, None, "auto", None, None)
            self.assertEqual(df2.iloc[0]["frip"], 0.07)
            self.assertIn("ctrl", df2.iloc[0]["frip_context"])

    def test_dangling_symlink_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "Stats").mkdir()
            (root / "Peaks").mkdir()
            (root / "Stats" / "sampleA.hg38.StatsAll.dat").write_text("Sample\tReads\tMapped\tNonDupMapped\tMpd%\tDup%\t\tFinalRead\tFragmentSize\tQtag\tRSC\nsampleA.hg38\t10\t9\t8\t90%\t5%\t\t7\t200\t1\t1.0\n")
            (root / "Peaks" / "sampleA.hg38.macs2.filter.narrowPeak").symlink_to(root / "nowhere.narrowPeak")
            pi.BROKEN_LINKS.clear()
            df, rep = pi.ingest(root, "chip", None, None, None, "auto", None, None)
            self.assertEqual(len(rep["broken_symlinks"]), 1)
            self.assertTrue(any("dangling" in w for w in rep["warnings"]))
            pi.BROKEN_LINKS.clear()


class ProtocolLayoutTests(unittest.TestCase):
    def make(self, root: Path, header: str, rows: list[str], peaks: list[str], bws: list[str], html: str) -> None:
        for sub in ("Stats", "Peaks", "Coverage"):
            (root / sub).mkdir(parents=True, exist_ok=True)
        (root / html).write_text("<html></html>")
        for r in rows:
            (root / "Stats" / f"{r.split(chr(9))[0]}.StatsAll.dat").write_text(header + "\n" + r + "\n")
        for f in peaks:
            (root / "Peaks" / f).write_text("chr1\t10\t90\tn\t5\t.\t1\t5\t3\t40\n")
        for f in bws:
            (root / "Coverage" / f).write_text("")

    def test_cutrun_prefers_crall_bigwig_and_fragment_depth(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            hdr = "Sample\tReads\tMapped\tNonDupMapped\tMpd%\tDup%\t\tFinal_Fragments\t<2kb\t<120bp\t>150bp\t\t\tchrM_Reads\tchrM_Mapped\tchrM_NonDupMapped"
            row = "1000031_K27Ac_WT_Tn_1\t80000000\t79000000\t65000000\t99.0%\t18.0%\t\t31000000\t30900000\t1000000\t29000000\t\t\t2311\t2298\t1871"
            self.make(root, hdr, [row], ["noC_1000031_K27Ac_WT_Tn_1.macs2.filter.narrowPeak", "noC_1000031_K27Ac_WT_Tn_1.FDR50.macs2.filter.narrowPeak"],
                      ["1000031_K27Ac_WT_Tn_1.b150bp.bw", "1000031_K27Ac_WT_Tn_1.CRall.bw", "1000031_K27Ac_WT_Tn_1.s120bp.bw"], "X.STDrep.Cut-and-Run.html")
            pi.BROKEN_LINKS.clear()
            df, rep = pi.ingest(root, None, None, None, None, "auto", None, None)
            r = df.iloc[0]
            self.assertEqual(rep["protocol"], "cutrun")
            self.assertTrue(r["bigwig"].endswith(".CRall.bw"))
            self.assertEqual(r["usable_fragments"], 30900000)
            self.assertIn("<2kb", r["depth_basis"])
            self.assertEqual(r["peak_context"], "narrow no-control HiQ")
            self.assertAlmostEqual(r["mito_pct"], 100 * 2298 / 79000000)
            df2, _ = pi.ingest(root, None, None, None, None, "auto", None, None, ".s120bp.bw")
            self.assertTrue(df2.iloc[0]["bigwig"].endswith(".s120bp.bw"))

    def test_atac_depth_excludes_mitochondrial_and_target_is_assay(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            hdr = "Sample\tReads\tMapped\tNonDupMapped\tMpd%\tDup%\t\tFinal_Fragments\t<2kb\t\tchrM_Reads\tchrM_Mapped\tchrM_NonDupMapped\tPerM"
            row = "WT_rep1\t60000000\t57000000\t50000000\t95.0%\t8.0%\t\t20000000\t19900000\t\t7000000\t6900000\t5000000\t12.1"
            self.make(root, hdr, [row], ["WT_rep1.free_macs2.filter.narrowPeak", "WT_rep1.FDR50_free_peaks.narrowPeak"], ["WT_rep1.free.bw", "WT_rep1.nuc.bw"], "X.STDrep.ATAC-Seq.html")
            pi.BROKEN_LINKS.clear()
            df, rep = pi.ingest(root, None, None, None, None, "auto", None, None)
            r = df.iloc[0]
            self.assertEqual(rep["protocol"], "atac")
            self.assertEqual(r["usable_fragments"], 45000000)
            self.assertEqual(r["target"], "ATAC")
            self.assertEqual(r["assay_class"], "atac")
            self.assertEqual(r["mito_pct"], 12.1)
            self.assertAlmostEqual(r["mito_nondup_pct"], 10.0)  # chrM_NonDupMapped / NonDupMapped
            self.assertTrue(r["bigwig"].endswith(".free.bw"))
            self.assertEqual(r["peak_context"], "narrow no-control HiQ")

    def test_sample_sheet_overrides_and_rejects_unknown_samples(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            hdr = "Sample\tReads\tMapped\tNonDupMapped\tMpd%\tDup%\t\tFinalRead\tFragmentSize\tQtag\tRSC"
            rows = [f"{n}.hg38\t10\t9\t8\t90%\t5%\t\t7\t200\t1\t1.0" for n in ("1000021_R1-DMSO_BRD4", "1000022_R2-DMSO_BRD4")]
            self.make(root, hdr, rows, [], [], "X.STDrep.ChIP-Seq.html")
            sheet = root / "sheet.tsv"
            sheet.write_text("sample\ttarget\tcondition\n1000021_R1-DMSO_BRD4.hg38\tBRD4\tDMSO\n1000022_R2-DMSO_BRD4.hg38\tBRD4\tDMSO\n")
            df, _ = pi.ingest(root, None, None, None, None, "auto", sheet, None)
            self.assertEqual(set(df["target"]), {"BRD4"})
            self.assertEqual(set(df["replicate_group"]), {"BRD4|DMSO"})
            self.assertTrue(all(c.startswith("user") for c in df["inference_confidence"]))
            sheet.write_text("sample\ttarget\nnot_a_sample\tBRD4\n")
            with self.assertRaises(ValueError):
                pi.ingest(root, None, None, None, None, "auto", sheet, None)


class SparsityAndContextTests(unittest.TestCase):
    def test_sparse_bins_give_na_not_low(self):
        m = np.array([[1, .05], [.05, 1]])
        mats = {"genomewide": {"spearman": m}}
        g = pr.analyse_group("g", ["a", "b"], {"a": 0, "b": 1}, mats, [], [], DOC["replicates"], {"genomewide": {"a": 0.004, "b": 0.006}})
        self.assertEqual(g["band_by_bin_set"]["genomewide"], "NA")
        self.assertEqual(g["verdict"], "INSUFFICIENT_DATA")
        self.assertIn("genomewide", g["uninformative_bin_sets"])
        dense = pr.analyse_group("g", ["a", "b"], {"a": 0, "b": 1}, mats, [], [], DOC["replicates"], {"genomewide": {"a": 0.9, "b": 0.9}})
        self.assertEqual(dense["verdict"], "DISCORDANT")

    def test_best_of_both_bin_sets_prevents_false_discordance(self):
        gw = np.array([[1, .2], [.2, 1]])
        pb = np.array([[1, .85], [.85, 1]])
        mats = {"genomewide": {"spearman": gw}, "peak_bins": {"spearman": pb}}
        g = pr.analyse_group("g", ["a", "b"], {"a": 0, "b": 1}, mats, [], [], DOC["replicates"], None)
        self.assertEqual(g["verdict"], "CONCORDANT")
        self.assertEqual(g["primary_bin_set"], "peak_bins")

    def test_context_evaluation_levels(self):
        cfg = DOC["context"]
        exp = {"expected": ["promoter_active", "enhancer"], "depleted": ["polycomb"]}
        ok = pcx.evaluate({"promoter_active": 0.5, "enhancer": 0.3, "polycomb": 0.05}, {"promoter_active": 10, "enhancer": 8}, exp, cfg)
        self.assertEqual(ok["status"], "PASS")
        one = pcx.evaluate({"promoter_active": 0.3, "enhancer": 0.3, "polycomb": 0.05}, {"promoter_active": 10, "enhancer": 8}, exp, cfg)
        self.assertEqual(one["status"], "PASS" if one["expected_fraction"] >= 0.5 else "WARN")
        bad = pcx.evaluate({"promoter_active": 0.05, "enhancer": 0.05, "polycomb": 0.7}, {"promoter_active": 0.5, "enhancer": 0.4}, exp, cfg)
        self.assertEqual(bad["status"], "FAIL")
        self.assertEqual(pcx.evaluate({}, {}, {"expected": []}, cfg)["status"], "NA")

    def test_roadmap_numbered_states_are_named(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "s.bed"
            lines = ['track name="x" description="y z"'] + [f"chr1\t{i * 100}\t{i * 100 + 100}\t{i + 1}\t0\t.\t0\t0\t0,0,0" for i in range(15)]
            f.write_text("\n".join(lines) + "\n")
            st, mapping, warns = pcx.load_states(f, "auto", None, TARGETS)
            self.assertEqual(mapping["1"], "TssA")
            self.assertEqual(mapping["15"], "Quies")
            self.assertTrue(warns)
            f.write_text("chr1\t0\t10\tweird\n")
            with self.assertRaises(ValueError):
                pcx.load_states(f, "custom", None, TARGETS)


class ReviewRegressionTests(unittest.TestCase):
    """Regressions for defects found by the independent code review."""

    def rules(self, **kw):
        base = {"sample": "s", "assay_class": "cuttag_histone", "is_control": False, "usable_fragments": 5e6, "mapping_pct": 95.0, "dup_pct": 70.0,
                "peaks_primary": 5000.0, "peaks_any": 5000.0, "frip": 0.2, "frip_context": "t", "nrf": 0.4, "pbc1": 0.4, "pbc2": 0.8}
        base.update(kw)
        row = pd.Series(base)
        return {r["id"]: r for r in (pa.evaluate_rule(rule, row, DOC, None, {"expected_peaks_cfg": pa.EXPECTED_PEAKS_DEFAULT, "gini_delta": kw.get("gini_delta")}) for rule in DOC["rules"])}

    def test_nrf_pbc_only_for_chip_and_atac(self):
        r = self.rules()
        for rid in ("nrf", "pbc1", "pbc2"):
            self.assertFalse(r[rid]["applicable"])
        self.assertEqual(self.rules(assay_class="chip_tf")["nrf"]["status"], "FAIL")

    def test_nan_signal_delta_is_na_not_pass(self):
        r = self.rules(assay_class="chip_tf", gini_delta=float("nan"))["signal_concentration"]
        self.assertEqual(r["status"], "NA")

    def test_million_suffix_columns_are_scaled_and_fractional_alignment_rejected(self):
        raw = pd.DataFrame({"Sample": ["a", "b"], "Final_Fragments_M": ["25.3", "30.1"], "Mpd%": ["95%", "96%"], "Dup%": ["5%", "6%"]})
        df, warns = pi.canonicalise(raw, "chip", "t")
        self.assertEqual(list(df["usable_fragments"]), [25.3e6, 30.1e6])
        self.assertTrue(any("multiplied by 1e6" in w for w in warns))
        bad = pd.DataFrame({"Sample": ["a"], "Mpd%": ["0.95"], "Dup%": ["0.1"]})
        with self.assertRaises(ValueError):
            pi.canonicalise(bad, "chip", "t")

    def test_bare_numbers_are_replicates_only_before_ip(self):
        a = pc.infer_sample_fields("2000001_HL60_H3K27ac_24", TARGETS)
        b = pc.infer_sample_fields("2000002_HL60_H3K27ac_48", TARGETS)
        self.assertNotEqual(a["condition"], b["condition"])
        c = pc.infer_sample_fields("1000041_DMSO_BRD4_1_IP.hg38", TARGETS)
        d = pc.infer_sample_fields("1000042_DMSO_BRD4_2_IP.hg38", TARGETS)
        self.assertEqual(c["condition"], d["condition"])

    def test_histone_names_without_k_are_classified(self):
        self.assertEqual(pc.classify_target("H2A.Z", TARGETS)[0], "histone_narrow")
        self.assertEqual(pc.classify_target("H2Bub", TARGETS)[0], "histone_broad")

    def test_only_worst_candidate_is_outlier_and_dead_replicate_is_flagged(self):
        m = np.array([[1, .9, .9], [.9, 1, .4], [.9, .4, 1]])
        g = pr.analyse_group("g", ["a", "b", "c"], {"a": 0, "b": 1, "c": 2}, {"genomewide": {"spearman": m}}, [], [], DOC["replicates"])
        self.assertLessEqual(len(g["outliers"]), 1)
        dead = np.array([[1, .9, np.nan], [.9, 1, np.nan], [np.nan, np.nan, 1]])
        g2 = pr.analyse_group("g", ["a", "b", "c"], {"a": 0, "b": 1, "c": 2}, {"genomewide": {"spearman": dead}}, [], [], DOC["replicates"])
        self.assertEqual([o["sample"] for o in g2["outliers"]], ["c"])
        self.assertEqual(g2["verdict"], "OUTLIER_PRESENT")

    def test_partly_covered_bins_are_zero_filled(self):
        with tempfile.TemporaryDirectory() as d:
            import pyBigWig
            f = Path(d) / "x.bw"
            bw = pyBigWig.open(str(f), "w")
            bw.addHeader([("chr1", 2000)])
            bw.addEntries(["chr1", "chr1"], [0, 500], ends=[100, 1000], values=[10.0, 10.0])
            bw.close()
            _, vec, _ = pr.read_blocks(("s", str(f), [("chr1", 0, 2000)], 500))
            self.assertEqual([round(float(v), 3) for v in vec], [2.0, 10.0, 0.0, 0.0])

    def test_tiny_genome_fraction_keeps_one_block(self):
        blocks = pr.plan_blocks({"chr1": 3_000_000}, ["chr1"], 500, 0.0001, 1)
        self.assertEqual(len(blocks), 1)

    def test_touching_peaks_are_not_shared_support(self):
        a = pd.DataFrame({"chrom": ["chr1"], "start": [0], "end": [100], "score": [1.0]})
        b = pd.DataFrame({"chrom": ["chr1"], "start": [100], "end": [200], "score": [1.0]})
        sup = pk.support_counts({"a": a, "b": b})
        self.assertEqual(sorted(sup["support"]), [1, 1])

    def test_context_enrichment_ignores_expected_groups_without_peaks(self):
        exp = {"expected": ["heterochromatin", "znf_repeats", "quiescent"], "depleted": ["promoter_active"]}
        cfg = {**DOC["context"], **DOC["context"]["perClass"]["histone_broad"]}
        ev = pcx.evaluate({"quiescent": .7, "heterochromatin": .3}, {"quiescent": 3.0, "heterochromatin": 3.0, "znf_repeats": 0.0}, exp, cfg)
        self.assertEqual(ev["status"], "PASS")

    def test_excluded_samples_are_not_assessed(self):
        df = pd.DataFrame([{"sample": s, "assay_class": "chip_tf", "is_control": False, "target": "T", "condition": "c", "replicate_group": "T|c", "control_sample": "",
                            "usable_fragments": 3e7, "mapping_pct": 95.0, "dup_pct": 5.0, "peaks_primary": n, "peaks_any": n, "excluded_by_user": ex}
                           for s, n, ex in (("a", 5000, False), ("b", 5200, False), ("c", 5100, False), ("d", 100, True))])
        out = pa.assess(df, DOC, None, None, None)
        self.assertNotIn("d", out["samples"])
        self.assertFalse(any(f["sample"] == "d" for f in out["peer_findings"]))


class BetaHardeningTests(unittest.TestCase):
    """Regressions for the issues met on the first real CUT&Tag run (lab IDs, unknown target_class, mito, cache)."""

    HDR = "Sample\tReads\tMapped\tNonDupMapped\tMpd%\tDup%\t\tFinal_Fragments\t<2kb\t<120bp\t>150bp\t\t\tnoXYM_Reads\tnoXYM_Mapped\tnoXYM_NonDupMapped\tnoXYM_Mpd%\tnoXYM_Dup%\t\tchrM_Reads\tchrM_Mapped\tchrM_NonDupMapped\tchrM_Mpd%\tchrM_Dup%"

    def make_report(self, base: Path, names: list[str]) -> Path:
        root = base / "report"
        for sub in ("Stats", "Peaks", "Coverage"):
            (root / sub).mkdir(parents=True)
        (root / "X.STDrep.Cut-and-Run.html").write_text("<html></html>")
        for n in names:
            row = f"{n}\t26000000\t25000000\t3600000\t98.0%\t85.0%\t\t1200000\t1190000\t300000\t700000\t\t\t16000000\t15900000\t3000000\t99.0%\t81.0%\t\t9300000\t9000000\t540000\t99.0%\t94.0%"
            (root / "Stats" / f"{n}.StatsAll.dat").write_text(self.HDR + "\n" + row + "\n")
        return root

    def test_mito_uses_nondup_fraction_and_keeps_raw_as_info(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.make_report(Path(d), ["CUTANA_i701_x_CUTANA_i501_S247"])
            pi.BROKEN_LINKS.clear()
            df, _ = pi.ingest(root, "cuttag", None, None, None, "auto", None, None)
            r = df.iloc[0].copy()
            self.assertAlmostEqual(r["mito_pct"], 100 * 9000000 / 25000000)
            self.assertAlmostEqual(r["mito_nondup_pct"], 100 * 540000 / 3600000)
            r["assay_class"] = "cuttag_histone"  # target unknown in the bare report; the rule needs a class
            res = {x["id"]: x for x in (pa.evaluate_rule(rule, r, DOC, None, {"expected_peaks_cfg": pa.EXPECTED_PEAKS_DEFAULT}) for rule in DOC["rules"] if rule["id"].startswith("mito"))}
            self.assertEqual(res["mito"]["status"], "PASS")  # 15% of non-duplicate reads is below the 20% reference
            self.assertNotEqual(res["mito_raw"]["status"], "FAIL")
            self.assertEqual(res["mito_raw"]["grade"], "I")

    def test_unknown_target_class_in_sheet_does_not_override_target(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.make_report(Path(d), ["CUTANA_i702_x_CUTANA_i501_S248"])
            sheet = Path(d) / "sheet.tsv"
            sheet.write_text("sample\ttarget\ttarget_class\ncUTANA\tH3K4me3\tunknown\n".replace("cUTANA", "CUTANA_i702_x_CUTANA_i501_S248"))
            pi.BROKEN_LINKS.clear()
            df, _ = pi.ingest(root, "cuttag", None, None, None, "auto", sheet, None)
            self.assertEqual(df.iloc[0]["target_class"], "histone_narrow")
            self.assertEqual(df.iloc[0]["assay_class"], "cuttag_histone")

    def test_no_rules_evaluated_finding_names_target_class(self):
        df = pd.DataFrame([{"sample": "a", "assay_class": "cuttag_unknown", "target_class": "unknown", "is_control": False, "target": "X", "condition": "c",
                            "replicate_group": "X|c", "control_sample": ""}])
        out = pa.assess(df, DOC, None, None, None)
        self.assertTrue(any(f["rule"] == "no_rules_evaluated" and "target_class" in f["message"] for f in out["dataset_findings"]))

    def test_lab_ids_label_figures_and_suggest_metadata(self):
        names = [f"CUTANA_i70{i}_x_CUTANA_i501_S{246 + i}" for i in range(1, 5)]
        labs = ["IgG_S247", "H3K4me3_S248", "Gata2_CST_S249", "Gata2_Kirby_S250"]
        with tempfile.TemporaryDirectory() as d:
            root = self.make_report(Path(d), names)
            lab = Path(d) / "report_LabIDs" / "Stats"
            lab.mkdir(parents=True)
            for lid in labs:
                (lab / f"{lid}.StatsAll.dat").write_text("x\n")
            pi.BROKEN_LINKS.clear()
            df, rep = pi.ingest(root, "cuttag", None, None, None, "auto", None, None)
            self.assertEqual(list(df["lab_id"]), labs)
            self.assertEqual(list(df["target"]), ["IgG", "H3K4me3", "Gata2", "Gata2"])
            self.assertEqual(list(df["condition"]), ["unspecified", "unspecified", "CST", "Kirby"])
            self.assertEqual(df.iloc[2]["target_source"], "lab ID (suggested)")
            self.assertEqual(len(set(df["replicate_group"])), 4)  # the two antibodies are not merged
            pi.write_outputs(df, rep, Path(d) / "inputs")
            draft = pd.read_csv(Path(d) / "inputs" / "sampleSheet.draft.tsv", sep="\t", dtype=str).fillna("")
            self.assertTrue(all(draft.loc[draft["is_control"] == "no", "control_sample"] == names[0]))
            pc.set_lab_ids(dict(zip(df["sample"], df["lab_id"])))
            try:
                self.assertIn("(Gata2_CST_S249)", pl.short_names(names)[names[2]])
                self.assertTrue(pl.short_names(names)[names[2]].startswith("CUTANA_i703"))
            finally:
                pc.set_lab_ids({})

    def test_explicit_lab_id_map_and_ambiguity(self):
        names = ["CUTANA_i701_x_CUTANA_i501_S247", "CUTANA_i702_x_CUTANA_i501_S248"]
        with tempfile.TemporaryDirectory() as d:
            root = self.make_report(Path(d), names)
            m = Path(d) / "map.tsv"
            m.write_text("sample\tlab_id\n" + names[0] + "\tIgG_S247\n")
            found, src = pi.find_lab_ids(root, names, m)
            self.assertEqual(found, {names[0]: "IgG_S247"})
            self.assertIn("labIdMap", src)
            bad = Path(d) / "map2.tsv"
            bad.write_text("name\tx\n")
            with self.assertRaises(ValueError):
                pi.find_lab_ids(root, names, bad)

    def test_bin_cache_is_reused_and_invalidated(self):
        chroms = {"chr1": 400_000}
        with tempfile.TemporaryDirectory() as d:
            paths = {}
            for i, n in enumerate(("a", "b")):
                write_bigwig(Path(d) / f"{n}.bw", chroms, {"chr1": np.random.default_rng(i).random(4000)})
                paths[n] = str(Path(d) / f"{n}.bw")
            log = pc.get_logger("t")
            cache = Path(d) / "cache"
            m1, _, _ = pr.read_bin_matrix(paths, 1000, None, 1.0, 1, 1, None, log, cache)
            self.assertEqual(len(list(cache.glob("*.npz"))), 2)
            orig = pr.read_blocks
            pr.read_blocks = lambda *a, **k: (_ for _ in ()).throw(AssertionError("bigWig was reread"))
            try:
                m2, _, _ = pr.read_bin_matrix(paths, 1000, None, 1.0, 1, 1, None, log, cache)
                self.assertTrue(np.array_equal(m1, m2))
                with self.assertRaises(AssertionError):
                    pr.read_bin_matrix(paths, 2000, None, 1.0, 1, 1, None, log, cache)  # different bin width: key differs
            finally:
                pr.read_blocks = orig

    def test_run_wrapper_builds_parameters_and_command(self):
        class A:  # minimal namespace
            resultsDir = Path("/r"); sampleSheet = Path("/s.tsv"); protocol = "cuttag"; genome = "hg38"; threads = 4; genomeFraction = None
            binSize = bigwigSuffix = coverageSet = seed = cellType = stateBed = stateNames = expectedStates = expectedPeakCounts = None
            blacklistBed = thresholds = labIdMap = None; skipSignal = False; noCache = True
        params = prun.passthrough_parameters(A)
        self.assertEqual(params, {"protocol": "cuttag", "genome": "hg38", "threads": 4, "noCache": True})
        cmd = prun.driver_command(A, Path("/q"), True)
        self.assertIn("--sampleSheet", cmd)
        self.assertIn("--noCache", cmd)
        self.assertNotIn("--genomeFraction", cmd)


class EndToEndTests(unittest.TestCase):
    """Synthetic standard report: three H3K4me3 replicates (one signal-discordant) and an input."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name) / "report"
        for sub in ("Stats", "Peaks", "Coverage"):
            (root / sub).mkdir(parents=True)
        (root / "X.STDrep.ChIP-Seq.html").write_text("<html></html>")
        chroms = {"chr1": 4_000_000, "chr2": 3_000_000}
        rng = np.random.default_rng(1)
        true_peaks = {c: rng.choice(n // 100 - 40, 120, replace=False) for c, n in chroms.items()}
        other_peaks = {c: rng.choice(n // 100 - 40, 120, replace=False) for c, n in chroms.items()}

        def signal(peaks, noise_seed, amp=20.0):
            r = np.random.default_rng(noise_seed)
            out = {}
            for c, n in chroms.items():
                s = r.gamma(2.0, 0.25, n // 100)
                for p in peaks[c]:
                    s[p:p + 30] += amp * (0.7 + 0.6 * r.random())
                out[c] = s
            return out

        names = {"1000001_Cell_A_H3K4me3": (true_peaks, 11), "1000002_Cell_A_H3K4me3": (true_peaks, 12), "1000003_Cell_A_H3K4me3": (other_peaks, 13)}
        rows = []
        for n, (pk_, seed) in names.items():
            write_bigwig(root / "Coverage" / f"{n}.hg38.bw", chroms, signal(pk_, seed))
            lines = []
            for c in chroms:
                for i, p in enumerate(sorted(pk_[c])):
                    lines.append(f"{c}\t{p * 100}\t{p * 100 + 3000}\tp{i}\t100\t.\t5\t{20 - 0.01 * i:.2f}\t10\t1500")
            (root / "Peaks" / f"{n}.hg38.macs2.filter.narrowPeak").write_text("\n".join(lines) + "\n")
            rows.append(f"{n}.hg38\t40000000\t39000000\t34000000\t97.5%\t12%\t\t30000000\t190\t2\t1.4")
        write_bigwig(root / "Coverage" / "1000004_Cell_A_Input.hg38.bw", chroms, signal({c: np.array([], int) for c in chroms}, 14))
        rows.append("1000004_Cell_A_Input.hg38\t40000000\t39000000\t35000000\t97.5%\t10%\t\t31000000\t200\t0\t0.5")
        for r in rows:
            sample = r.split("\t")[0]
            (root / "Stats" / f"{sample}.StatsAll.dat").write_text("Sample\tReads\tMapped\tNonDupMapped\tMpd%\tDup%\t\tFinalRead\tFragmentSize\tQtag\tRSC\n" + r + "\n")
        cls.root, cls.names = root, list(names)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_review_gate_then_run(self):
        out = Path(self.tmp.name) / "run"
        code = pe.main(["--resultsDir", str(self.root), "--outDir", str(out)])
        self.assertEqual(code, pe.EXIT_REVIEW)
        self.assertTrue((out / "inputs" / "sampleSheet.draft.tsv").is_file())
        self.assertFalse((out / "report" / "report.html").exists())
        sheet = out / "sheet.tsv"
        draft = pd.read_csv(out / "inputs" / "sampleSheet.draft.tsv", sep="\t")
        draft["control_sample"] = ""
        draft.to_csv(sheet, sep="\t", index=False)
        code = pe.main(["--resultsDir", str(self.root), "--outDir", str(out), "--sampleSheet", str(sheet), "--binSize", "500", "--threads", "1", "--overwrite"])
        self.assertEqual(code, 0)
        rep = json.loads((out / "replicates" / "replicates.json").read_text())
        group = next(iter(rep["targets"]["H3K4me3"]["groups"].values()))
        self.assertEqual([o["sample"] for o in group["outliers"]], [f"{self.names[2]}.hg38"])
        self.assertEqual(group["verdict"], "OUTLIER_PRESENT")
        asm = json.loads((out / "assessment" / "assessment.json").read_text())
        ok = asm["samples"][f"{self.names[0]}.hg38"]
        bad = asm["samples"][f"{self.names[2]}.hg38"]
        self.assertTrue(any(i["id"] == "replicate_outlier" for i in bad["issues"]))
        self.assertNotIn(ok["verdict"], {"POOR"})
        self.assertNotEqual(bad["verdict"], "GOOD")
        self.assertTrue((out / "report" / "report.html").is_file())
        html = (out / "report" / "report.html").read_text()
        blob = json.loads(html.split("window.QCDATA=", 1)[1].split(";</script>", 1)[0].replace("<\\/", "</"))
        self.assertTrue(blob["peakRep"])
        self.assertTrue(blob["limitations"])
        self.assertEqual(len(blob["samples"]), 4)
        self.assertIn("QCX.replicates", html)
        self.assertIn('class="logo"', html)
        summary = json.loads((out / "report" / "summary.json").read_text())
        self.assertEqual(summary["n_samples"], 4)
        self.assertEqual(summary["parameters"]["metadata_source"], "reviewed sample sheet")
        # published layout (QC_results) like expression-qc-evaluation
        import pqc_report as prep
        pub = Path(self.tmp.name) / "QC_results"
        prep.build(out, pub)
        for rel in ("QC_report.html", "QC_report.md", "summary.json", "tables/rule_results.tsv", "tables/sample_metrics.tsv", "tables/sample_verdicts.tsv",
                    "tables/replicates/replicates.json"):
            self.assertTrue((pub / rel).is_file(), rel)
        self.assertTrue(json.loads((pub / "summary.json").read_text())["files"]["html"].endswith("QC_report.html"))
        self.assertIn("tables/sample_verdicts.tsv", (pub / "QC_report.html").read_text())

    def test_refuses_to_overwrite_a_finished_run(self):
        out = Path(self.tmp.name) / "run2"
        (out / "report").mkdir(parents=True)
        (out / "report" / "report.html").write_text("x")
        self.assertEqual(pe.main(["--resultsDir", str(self.root), "--outDir", str(out), "--acceptInferred"]), 2)


class PeakModeTests(unittest.TestCase):
    """Peak-calling mode expectation (broad, mixed, narrow), mode rules, clustering and label modes."""

    def row(self, **kw):
        base = {"sample": "s", "assay_class": "chip_histone_broad", "target_class": "histone_broad", "is_control": False,
                "peak_mode_expected": "broad", "peak_type": "narrow", "peak_mode_match": 0.0, "narrow_cluster_frac3": None,
                "usable_fragments": 50e6, "mapping_pct": 95.0, "dup_pct": 10.0, "peaks_primary": 5000.0, "peaks_any": 5000.0,
                "frip": 0.05, "frip_context": "test", "peaks_ctrl": 9000.0, "peaks_noc": 800.0, "ctrl_noc_peak_ratio": 11.25}
        base.update(kw)
        return pd.Series(base)

    def rules(self, row):
        return {r["id"]: r for r in (pa.evaluate_rule(rule, row, DOC, None, {"expected_peaks_cfg": pa.EXPECTED_PEAKS_DEFAULT}) for rule in DOC["rules"])}

    def test_expected_mode_from_bundled_lists(self):
        self.assertEqual(pc.expected_peak_mode("H3K36me3", "histone_broad")[0], "broad")
        self.assertEqual(pc.expected_peak_mode("H3K36me2-DMSO-rep1", "histone_broad")[0], "broad")
        self.assertEqual(pc.expected_peak_mode("H3K4me1", "histone_mixed")[0], "mixed")
        self.assertEqual(pc.expected_peak_mode("BRD4", "tf")[0], "mixed")
        self.assertEqual(pc.expected_peak_mode("NSD1", "tf")[0], "mixed")
        self.assertEqual(pc.expected_peak_mode("NSD2", "tf")[0], "narrow")  # not in either list
        self.assertEqual(pc.expected_peak_mode("H3K4me3", "histone_narrow")[0], "narrow")
        self.assertEqual(pc.expected_peak_mode("biotin", "unknown")[0], "narrow")
        self.assertEqual(pc.expected_peak_mode("IgG", "control")[0], "control")
        self.assertEqual(pc.expected_peak_mode("unknown", "unknown")[0], "unknown")

    def test_sample_sheet_mode_overrides_lists(self):
        self.assertEqual(pc.expected_peak_mode("H3K36me3", "histone_broad", "narrow"), ("narrow", "sample sheet (peak_mode)"))
        self.assertEqual(pc.expected_peak_mode("H3K4me3", "histone_narrow", "not-a-mode")[0], "narrow")

    def test_mode_mismatch_fails_on_lab_grade(self):
        r = self.rules(self.row())["peak_mode"]
        self.assertEqual((r["status"], r["grade"]), ("FAIL", "L"))
        self.assertIn("narrow", r["message"])
        self.assertEqual(self.rules(self.row(peak_mode_match=1.0, peak_type="broad"))["peak_mode"]["status"], "PASS")

    def test_mode_rule_not_applicable_to_controls(self):
        r = self.rules(self.row(assay_class="chip_control", is_control=True, target_class="control"))["peak_mode"]
        self.assertFalse(r["applicable"])

    def test_clustering_rule_only_when_measured(self):
        self.assertFalse(self.rules(self.row(narrow_cluster_frac3=None))["peak_clustering"]["applicable"])
        r = self.rules(self.row(narrow_cluster_frac3=0.8))["peak_clustering"]
        self.assertEqual((r["status"], r["grade"]), ("WARN", "L"))

    def test_cluster_summary_chains_nearby_peaks(self):
        df = pd.DataFrame({"chrom": ["c1"] * 5 + ["c2"], "start": [0, 500, 900, 10000, 50000, 100],
                           "end": [300, 700, 1100, 10300, 50300, 200], "score": [1.0] * 6})
        s = pk.cluster_summary(df, gap=1000)
        self.assertEqual((s["n_peaks"], s["n_clusters"]), (6, 4))
        self.assertAlmostEqual(s["frac_in_clusters"], 0.5)
        self.assertIsNone(pk.cluster_summary(df.iloc[0:0])["frac_in_clusters"])

    def test_control_dependent_calls_note_is_info_only(self):
        df = pd.DataFrame([self.row(sample="ip"), self.row(sample="ctl", is_control=True, peak_mode_expected="control")])
        out = {"samples": {"ip": {"issues": [], "role": "IP"}, "ctl": {"issues": [], "role": "control"}}}
        pa.add_control_dependent_calls(df, DOC, out)
        issues = out["samples"]["ip"]["issues"]
        self.assertEqual([i["id"] for i in issues], ["control_dependent_calls"])
        self.assertEqual(issues[0]["status"], "INFO")
        self.assertEqual(out["samples"]["ctl"]["issues"], [])

    def test_broad_peak_files_are_recognised(self):
        ip = pi.classify_peak_file(Path("1000051_dmso_k36me2_1.hg38.macs2.filter.broadPeak"), "1000051_dmso_k36me2_1.hg38")
        noc = pi.classify_peak_file(Path("noC_1000051_dmso_k36me2_1.hg38.macs2.filter.broadPeak"), "1000051_dmso_k36me2_1.hg38")
        self.assertEqual(ip, ("broad", "ctrl", "HiQ"))
        self.assertEqual(noc, ("broad", "noc", "HiQ"))
        self.assertIsNone(pi.classify_peak_file(Path("1000051_dmso_k36me2_1.hg38.macs2.FDR50.filter.broadPeak"), "1000051_dmso_k36me2_1.hg38"))

    def test_label_modes(self):
        names = ["2591478_AA_DMSO_IgG.hg38", "2591479_AA_DMSO_H4.hg38"]
        saved = dict(pc.LAB_IDS)
        try:
            pc.set_lab_ids({names[0]: "IgG-AA-DMSO", names[1]: "H3K4me3-AA-DMSO"})
            pl.set_label_mode("labId")
            self.assertEqual(pl.id_labels(names), {names[0]: "IgG-AA-DMSO", names[1]: "H3K4me3-AA-DMSO"})
            pl.set_label_mode("both")
            self.assertEqual(pl.id_labels(names)[names[1]], "H3K4me3-AA-DMSO\n2591479_AA_DMSO_H4")
            pl.set_label_mode("sample")
            self.assertEqual(pl.id_labels(names)[names[1]], "2591479_AA_DMSO_H4")
            with self.assertRaises(ValueError):
                pl.set_label_mode("barcode")
        finally:
            pl.set_label_mode("labId")
            pc.set_lab_ids(saved)


class MissingPeakFileTests(unittest.TestCase):
    """A sample without a peak file is a SERIOUS integrity finding; its severity depends on the other statistics."""

    def results(self, **kw):
        base = {"sample": "s", "assay_class": "chip_histone_broad", "target_class": "histone_broad", "is_control": False,
                "peak_mode_expected": "broad", "peak_type": None, "peak_mode_match": None, "narrow_cluster_frac3": None,
                "usable_fragments": 50e6, "mapping_pct": 95.0, "dup_pct": 10.0, "peaks_primary": None, "peaks_any": None,
                "frip": None, "frip_context": "none", "peaks_ctrl": None, "peaks_noc": None, "ctrl_noc_peak_ratio": None}
        base.update(kw)
        row = pd.Series(base)
        return [pa.evaluate_rule(rule, row, DOC, None, {"expected_peaks_cfg": pa.EXPECTED_PEAKS_DEFAULT}) for rule in DOC["rules"]]

    def test_missing_peaks_with_normal_library_is_serious_and_points_to_calling(self):
        res = self.results()
        integ = pa.peak_file_integrity(res, 0)
        self.assertTrue(integ["peak_files_missing"])
        self.assertTrue(integ["other_metrics_in_range"])
        out = {"samples": {"s": {"integrity": integ, "verdict": "INCONCLUSIVE"}}, "dataset_findings": []}
        pa.add_integrity_findings(out)
        f = out["dataset_findings"][0]
        self.assertEqual(f["severity"], "SERIOUS")
        self.assertIn("peak-calling", f["message"])
        self.assertIn("not to the library", f["message"])

    def test_missing_peaks_with_off_library_is_serious_and_names_library(self):
        res = self.results(dup_pct=80.0)
        integ = pa.peak_file_integrity(res, 0)
        self.assertFalse(integ["other_metrics_in_range"])
        self.assertTrue(integ["other_flags"])
        out = {"samples": {"s": {"integrity": integ}}, "dataset_findings": []}
        pa.add_integrity_findings(out)
        self.assertIn("also outside", out["dataset_findings"][0]["message"])

    def test_present_or_unchecked_peak_files_give_no_finding(self):
        res = self.results()
        self.assertIsNone(pa.peak_file_integrity(res, 3))
        self.assertIsNone(pa.peak_file_integrity(res, None))
        self.assertIsNone(pa.peak_file_integrity(res, float("nan")))

    def test_recorded_zero_peaks_without_file_is_not_missing(self):
        # PeakQC delivers only non-empty HiQ filtered files: a recorded 0 (IgG with all peaks in the blacklist) is graded
        res = self.results(peaks_any=0)
        self.assertIsNone(pa.peak_file_integrity(res, 0, 0))
        self.assertIsNone(pa.peak_file_integrity(res, 0, 0.0))
        self.assertTrue(pa.peak_file_integrity(res, 0, None)["peak_files_missing"])
        self.assertTrue(pa.peak_file_integrity(res, 0, float("nan"))["peak_files_missing"])

    def test_peak_based_rules_do_not_count_as_other_statistics(self):
        res = self.results(dup_pct=10.0)
        integ = pa.peak_file_integrity(res, 0)
        evaluated_other = [r["id"] for r in res if r["applicable"] and r["status"] in {"PASS", "WARN", "FAIL"} and r["id"] not in pa.PEAK_BASED_RULES]
        self.assertEqual(integ["n_other_evaluated"], len(evaluated_other))
        self.assertGreaterEqual(integ["n_other_evaluated"], 1)


class LayoutAndInteractivityTests(unittest.TestCase):
    """Interactive heatmap, adjustText labels, ChIP-R gating, sticky contents and Methods placement."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_cluster_order_is_a_permutation_and_groups_similar_samples(self):
        m = np.array([[1, 0.9, 0.1, 0.12], [0.9, 1, 0.11, 0.1], [0.1, 0.11, 1, 0.85], [0.12, 0.1, 0.85, 1]], dtype=float)
        order = pl.cluster_order(m)
        self.assertEqual(sorted(order), [0, 1, 2, 3])
        # The two correlated pairs must stay adjacent in the leaf order.
        pos = {v: i for i, v in enumerate(order)}
        self.assertEqual(abs(pos[0] - pos[1]), 1)
        self.assertEqual(abs(pos[2] - pos[3]), 1)

    def test_interactive_heatmap_embeds_data_and_toggles(self):
        import re as _re
        m = np.array([[1, 0.5, np.nan], [0.5, 1, 0.2], [np.nan, 0.2, 1]], dtype=float)
        path = pl.interactive_heatmap(self.out, "CTCF", ["a", "b", "c"], m, 0.0)
        html = Path(path).read_text()
        self.assertIn("ihm-row", html)
        self.assertIn("ihm-col", html)
        blob = _re.search(r"var D = (\{.*?\});\n", html, flags=_re.S).group(1)
        data = json.loads(blob)
        self.assertEqual(data["labels"], ["a", "b", "c"])
        self.assertIsNone(data["m"][0][2])
        self.assertEqual(sorted(data["rowCluster"]), [0, 1, 2])
        self.assertEqual(data["rowDefault"], [0, 1, 2])

    def test_label_default_is_full_sample_name(self):
        pl.set_label_mode("sample")
        names = ["3498975_DMSO_1.hg38", "3498976_DMSO_2.hg38"]
        self.assertEqual(list(pl.id_labels(names).values()), ["3498975_DMSO_1", "3498976_DMSO_2"])
        self.assertEqual(pl.LABEL_MODE, "sample")

    def test_chipr_is_not_run_without_skill_script(self):
        import logging
        import pqc_chipr as pch
        rec = pch.run_all({("CTCF", "DMSO"): {"a": "/nope/a.narrowPeak", "b": "/nope/b.narrowPeak"}}, self.out, "/nonexistent/reproducible_peaks.py", None, logging.getLogger("t"))
        self.assertEqual(rec["status"], "NOT_RUN")
        self.assertIn("not found", rec["reason"])
        self.assertEqual(rec["groups"], [])

    def test_chipr_group_keys_are_per_target_and_condition(self):
        import pqc_chipr as pch
        self.assertEqual(pch.safe_name("CTCF / DMSO"), "CTCF_DMSO")

    def test_peak_modes_cover_expected_modes(self):
        import pqc_inputs as pi
        files = {("narrow", "noc"): "a.narrowPeak", ("narrow", "ctrl"): "b.narrowPeak"}
        row = {"peak_mode_expected": "mixed", "peak_type": "narrow", "is_control": False}
        pi.add_peak_mode_metrics(row, files)
        self.assertEqual(row["peak_modes_called"], "narrow")
        self.assertEqual(row["peak_modes_missing"], "broad")
        self.assertAlmostEqual(row["peak_modes_match"], 0.5)
        row = {"peak_mode_expected": "narrow", "peak_type": "narrow", "is_control": False}
        pi.add_peak_mode_metrics(row, files)
        self.assertEqual(row["peak_modes_match"], 1.0)
        row = {"peak_mode_expected": "control", "peak_type": "narrow", "is_control": True}
        pi.add_peak_mode_metrics(row, files)
        self.assertIsNone(row["peak_modes_match"])

    def test_atrx_is_a_known_broad_target(self):
        import pqc_common as pcm
        self.assertEqual(pcm.expected_peak_mode("ATRX", "tf")[0], "broad")
        self.assertEqual(pcm.expected_peak_mode("DAXX", "tf")[0], "mixed")

    def test_broad_non_histone_protein_assay_class(self):
        import pqc_common as pcm
        self.assertEqual(pcm.assay_class("chip", "tf", "broad"), "chip_tf_broad")
        self.assertEqual(pcm.assay_class("chip", "tf", "mixed"), "chip_tf")
        self.assertEqual(pcm.assay_class("chip", "tf"), "chip_tf")
        self.assertEqual(pcm.assay_class("chip", "histone_broad", "broad"), "chip_histone_broad")
        self.assertEqual(pcm.assay_class("cutrun", "tf", "broad"), "cutrun_tf")
        th = json.loads((Path(__file__).resolve().parent.parent / "assets" / "thresholds.json").read_text())
        self.assertIn("chip_tf_broad", th["assayClasses"])
        rules = {r["id"]: r for r in th["rules"]}
        self.assertIn("chip_tf_broad", rules["crosscorr"]["notApplicable"])
        self.assertEqual(rules["frip"]["perAssay"]["chip_tf_broad"]["warn"], 0.05)
        self.assertEqual(rules["depth"]["perAssay"]["chip_tf_broad"]["warn"], 20000000)

    def test_shared_dashboard_core_matches_manifest(self):
        import hashlib
        root = Path(__file__).resolve().parent.parent
        manifest = json.loads((root / "assets" / "core_manifest.json").read_text())
        for rel, digest in manifest["files"].items():
            self.assertEqual(hashlib.sha256((root / rel).read_bytes()).hexdigest(), digest, rel + " differs from the shared core manifest")

    def test_every_rule_axis_contains_its_limits(self):
        doc = json.loads((Path(__file__).resolve().parent.parent / "assets" / "thresholds.json").read_text())
        for r in doc["rules"]:
            if "axis" not in r:
                continue
            specs = list(r.get("perAssay", {}).values()) + list(r.get("perGenome", {}).values())
            for sp in specs:
                for k in ("warn", "fail", "critical", "low", "high"):
                    if sp.get(k) is not None:
                        self.assertTrue(r["axis"][0] <= sp[k] <= r["axis"][1], (r["id"], k, sp[k]))

if __name__ == "__main__":
    unittest.main()
