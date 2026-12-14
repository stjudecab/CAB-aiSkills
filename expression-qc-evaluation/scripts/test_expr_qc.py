#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: test_expr_qc.py
# Description:
# Tests for expression-qc-evaluation (synthetic fixtures only; no real data, no network).
#########################################################################
"""Tests for expression-qc-evaluation (synthetic fixtures only; no real data, no network)."""

from __future__ import annotations

import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

os.environ.setdefault("EXPRESSION_QC_EVALUATION_SKIP_ENV_BOOTSTRAP", "1")
HERE = Path(__file__).resolve().parent
PKG = HERE.parent
sys.path.insert(0, str(PKG / "scripts"))

import expr_qc  # noqa: E402
import expr_qc_assess as assess  # noqa: E402
import expr_qc_inputs as inputs  # noqa: E402
import expr_qc_interactive as ix  # noqa: E402
import expr_qc_metrics as met  # noqa: E402
from expr_qc_common import QCInputError, load_rules  # noqa: E402

RULES_PATH = PKG / "assets" / "rules.json"
RULES = load_rules(RULES_PATH)
BY_ID = {r["id"]: r for r in RULES["rules"]}

SAMPLES = ["S_A1", "S_A2", "S_A3", "S_B1", "S_B2", "S_C1"]
GROUPS = {"S_A1": "A", "S_A2": "A", "S_A3": "A", "S_B1": "B", "S_B2": "B", "S_C1": "C"}


def report_text(overrides: dict[str, dict] | None = None) -> str:
    cols = ["SAMPLE", "STATUS", "MAPPED (%)", "DUPLICATION (%)", "REVERSE_STRANDED (%)", "FORWARD_STRANDED (%)", "BASE_CODING (%)",
            "BASE_UTR (%)", "BASE_INTRON (%)", "BASE_INTERGENIC (%)", "BASE_RIBOSOMAL (%)", "READS_RAW", "READS_MAPPED"]
    lines = ["Some header line", "", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for s in SAMPLES:
        r = {"mapped": 95.0, "dup": 40.0, "rev": 96.0, "fwd": 1.0, "coding": 30.0, "utr": 27.0, "intron": 33.0, "inter": 9.0,
             "rrna": 0.1, "raw": 160e6, "aligned": 150e6, "status": "PASS"}
        r.update((overrides or {}).get(s, {}))
        vals = [s, r["status"], r["mapped"], r["dup"], r["rev"], r["fwd"], r["coding"], r["utr"], r["intron"], r["inter"], r["rrna"],
                int(r["raw"]), int(r["aligned"])]
        lines.append("| " + " | ".join(str(v) for v in vals) + " |")
    return "\n".join(lines) + "\n"


def make_counts(seed: int = 3, genes: int = 9000, shift: dict | None = None) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    lam = rng.gamma(2.0, 500.0, size=genes) + 1
    data = rng.poisson(lam[:, None], size=(genes, len(SAMPLES)))
    df = pd.DataFrame(data, columns=SAMPLES)
    for s, (rows, factor) in (shift or {}).items():
        df.loc[rows, s] = (df.loc[rows, s] * factor).astype(int)
    df.insert(0, "annotationLevel", 2)
    biotype = ["protein_coding"] * genes
    symbols = [f"GENE{i}" for i in range(genes)]
    symbols[0], symbols[1], biotype[0] = "TARGETX", "MT-ND1", "protein_coding"
    biotype[2] = "rRNA"
    df.insert(0, "bioType", biotype)
    df.insert(0, "geneSymbol", symbols)
    df.insert(0, "geneID", [f"ENSG{i:011d}" for i in range(genes)])
    return df


def write_run(root: Path, counts: pd.DataFrame, overrides: dict | None = None) -> Path:
    srm = root / "srm"
    srm.mkdir()
    (srm / "RUN.2026-01-01_00-00-00.report").write_text(report_text(overrides), encoding="utf-8")
    counts.to_csv(srm / "RUN_RSEM_gene_count.2026-01-01_00-00-00.txt", sep="\t", index=False)
    return srm


def write_sheet(root: Path, strand: dict | None = None, **extra) -> Path:
    rows = []
    for s in SAMPLES:
        row = {"ID": s, "NAME": f"name_{s}", "GROUP": GROUPS[s], "EXPECTED_STRAND": (strand or {}).get(s, "reverse"),
               "TARGET": "TARGETX_KD" if s in ("S_B1", "S_B2") else "SCR", "TREATMENT": "DMSO" if s in ("S_A1", "S_A2", "S_B1") else "SYN",
               "INCLUDED": "no" if s == "S_C1" else "yes"}
        row.update(extra.get(s, {}))
        rows.append(row)
    path = root / "sheet.tsv"
    pd.DataFrame(rows).to_csv(path, sep="\t", index=False)
    return path


# ------------------------------------------------------------------ rule engine ----

class JudgeTests(unittest.TestCase):
    cap = RULES["failCap"]

    def test_depth_below_standard_warns_then_fails(self):
        r = BY_ID["depth"]
        self.assertEqual(assess.judge(r, 35e6, self.cap)["status"], "PASS")
        self.assertEqual(assess.judge(r, 25e6, self.cap)["status"], "WARN")
        self.assertEqual(assess.judge(r, 8e6, self.cap)["status"], "FAIL")

    def test_critical_line_marks_result(self):
        res = assess.judge(BY_ID["mapping"], 15.0, self.cap)
        self.assertEqual(res["status"], "FAIL")
        self.assertTrue(res["critical"])
        self.assertEqual(res["grade"], "A")  # GTEx mapping-rate criterion

    def test_per_line_grades_cap_community_lines(self):
        res = assess.judge(BY_ID["mapping"], 50.0, self.cap)  # below the grade-V fail line only
        self.assertEqual(res["status"], "WARN")
        self.assertIn("capped", res["message"])

    def test_cab_criteria_lines(self):
        cases = [("cab_reads_raw", 80e6, "WARN"), ("cab_reads_raw", 95e6, "PASS"), ("cab_reads_mapped", 55e6, "WARN"),
                 ("cab_reads_mapped", 60e6, "PASS"), ("duplication", 51.0, "WARN"), ("duplication", 50.0, "PASS"), ("rrna", 15.5, "WARN"),
                 ("rrna", 15.0, "PASS"), ("strand_fraction", 74.9, "WARN"), ("strand_fraction", 75.0, "PASS")]
        for rid, value, expected in cases:
            res = assess.judge(BY_ID[rid], value, self.cap)
            self.assertEqual(res["status"], expected, (rid, value))
            if expected == "WARN":
                self.assertEqual(res["grade"], "C", rid)

    def test_consortium_fail_lines(self):
        for rid, value in (("rrna", 35.0), ("intergenic", 35.0), ("depth", 8e6)):
            res = assess.judge(BY_ID[rid], value, self.cap)
            self.assertEqual((res["status"], res["grade"]), ("FAIL", "A"), rid)

    def test_duplication_fail_line_is_lab_style(self):
        res = assess.judge(BY_ID["duplication"], 95.0, self.cap)
        self.assertEqual((res["status"], res["grade"]), ("FAIL", "L"))

    def test_missing_value_is_not_pass(self):
        res = assess.judge(BY_ID["mapping"], float("nan"), self.cap)
        self.assertEqual((res["status"], res["missing"]), ("NA", True))

    def test_not_applicable_is_not_missing(self):
        res = assess.judge(BY_ID["strand_protocol"], "n/a", self.cap)
        self.assertEqual((res["status"], res["missing"]), ("NA", False))

    def test_boolean_rule_fails_on_false_only(self):
        self.assertEqual(assess.judge(BY_ID["strand_protocol"], False, self.cap)["status"], "FAIL")
        self.assertEqual(assess.judge(BY_ID["strand_protocol"], np.bool_(True), self.cap)["status"], "PASS")

    def test_grade_v_is_capped_at_warn(self):
        res = assess.judge(BY_ID["mito"], 60.0, self.cap)
        self.assertEqual(res["status"], "WARN")
        self.assertIn("capped", res["message"])

    def test_grade_i_never_changes_verdict(self):
        res = assess.judge(BY_ID["dominance"], 90.0, self.cap)
        self.assertEqual(res["status"], "INFO")

    def test_replicate_type_overrides_lines(self):
        iso = assess.judge(BY_ID["replicate"], 0.85, self.cap, "isogenic")
        aniso = assess.judge(BY_ID["replicate"], 0.85, self.cap, "anisogenic")
        self.assertEqual((iso["status"], aniso["status"]), ("WARN", "PASS"))


def result(status, severity="major", core=False, missing=False, critical=False):
    return {"status": status, "severity": severity, "core": core, "missing": missing, "critical": critical, "rule": "x"}


class VerdictPolicyTests(unittest.TestCase):
    def test_policy_table(self):
        cases = [
            ([result("PASS", core=True)], "GOOD"),
            ([result("WARN")], "ACCEPTABLE"),
            ([result("WARN"), result("WARN")], "ACCEPTABLE"),
            ([result("WARN")] * 3, "CAUTION"),
            ([result("FAIL")], "CAUTION"),
            ([result("FAIL"), result("FAIL")], "POOR"),
            ([result("FAIL", severity="critical")], "POOR"),
            ([result("NA", core=True, missing=True)], "INCONCLUSIVE"),
            ([result("NA", core=True, missing=True), result("FAIL")], "CAUTION"),
            ([result("NA", core=False, missing=True)], "GOOD"),
            ([result("INFO")], "GOOD"),
        ]
        for results, expected in cases:
            self.assertEqual(assess.verdict(results)[0], expected, [r["status"] for r in results])


# --------------------------------------------------------------------- parsers ----

PE = '''This is PairEnd Data
Fraction of reads failed to determine: 0.0172
Fraction of reads explained by "1++,1--,2+-,2-+": 0.0246
Fraction of reads explained by "1+-,1-+,2++,2--": 0.9582
'''
SE = '''This is SingleEnd Data
Fraction of reads failed to determine: 0.0170
Fraction of reads explained by "++,--": 0.4903
Fraction of reads explained by "+-,-+": 0.4927
'''


class ParserTests(unittest.TestCase):
    def test_infer_experiment_paired_reverse(self):
        r = inputs.parse_infer_experiment(PE)
        self.assertTrue(r["paired"])
        self.assertEqual(r["strand"], "reverse")
        self.assertAlmostEqual(r["dominant_fraction"], 0.9582 / (0.9582 + 0.0246), places=4)

    def test_infer_experiment_single_end_unstranded(self):
        r = inputs.parse_infer_experiment(SE)
        self.assertFalse(r["paired"])
        self.assertEqual(r["strand"], "unstranded")

    def test_infer_experiment_rejects_other_text(self):
        with self.assertRaises(QCInputError):
            inputs.parse_infer_experiment("hello")

    def test_tin_summary(self):
        text = "Bam_file\tTIN(mean)\tTIN(median)\tTIN(stdev)\nx.bam\t71.2\t74.5\t12.0\n"
        self.assertAlmostEqual(inputs.parse_tin_summary(text), 74.5)

    def test_report_first_sample_table_is_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "x.report"
            f.write_text(report_text(), encoding="utf-8")
            rep = inputs.parse_automapper_report(f)
            self.assertEqual(list(rep.index), SAMPLES)
            self.assertEqual(rep.loc["S_A1", "STATUS"], "PASS")

    def test_sample_sheet_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "s.tsv"
            pd.DataFrame([{"ID": "a", "GROUP": "g", "EXPECTED_STRAND": "stranded"}]).to_csv(bad, sep="\t", index=False)
            with self.assertRaises(QCInputError):
                inputs.load_sample_sheet(bad)
            ok = Path(tmp) / "ok.tsv"
            pd.DataFrame([{"ID": "a", "GROUP": "g", "EXPECTED_STRAND": "reverse"}]).to_csv(ok, sep="\t", index=False)
            sheet = inputs.load_sample_sheet(ok)
            self.assertEqual(sheet.loc["a", "INCLUDED"], "yes")
            self.assertEqual(sheet.loc["a", "NAME"], "a")


# --------------------------------------------------------------------- metrics ----

class MetricTests(unittest.TestCase):
    def sheet(self):
        with tempfile.TemporaryDirectory() as tmp:
            return inputs.load_sample_sheet(write_sheet(Path(tmp)))

    def test_replicate_stats_pair_and_triplet(self):
        sheet = self.sheet()
        cor = pd.DataFrame(np.eye(6), index=SAMPLES, columns=SAMPLES)
        cor.loc["S_A1", "S_A2"] = cor.loc["S_A2", "S_A1"] = 0.99
        cor.loc["S_A1", "S_A3"] = cor.loc["S_A3", "S_A1"] = 0.70
        cor.loc["S_A2", "S_A3"] = cor.loc["S_A3", "S_A2"] = 0.72
        cor.loc["S_B1", "S_B2"] = cor.loc["S_B2", "S_B1"] = 0.95
        groups, per_sample, excl = met.replicate_stats(cor, sheet)
        self.assertEqual(groups.loc["C", "n"], 1)
        self.assertAlmostEqual(per_sample["S_B1"], 0.95)
        self.assertTrue(math.isnan(per_sample["S_C1"]))
        self.assertAlmostEqual(per_sample["S_A3"], 0.71)
        rule = BY_ID["replicate"]
        verdicts = assess.group_verdicts(groups, per_sample, excl, rule)
        self.assertEqual(verdicts.loc["A", "verdict"], "OUTLIER_PRESENT")
        self.assertEqual(verdicts.loc["A", "outliers"], "S_A3")
        self.assertEqual(verdicts.loc["B", "verdict"], "CONCORDANT")
        self.assertEqual(verdicts.loc["C", "verdict"], "NO_REPLICATE")

    def test_pair_below_warn_line_names_no_outlier(self):
        sheet = self.sheet()
        cor = pd.DataFrame(np.eye(6), index=SAMPLES, columns=SAMPLES)
        cor.loc["S_B1", "S_B2"] = cor.loc["S_B2", "S_B1"] = 0.85
        groups, per_sample, excl = met.replicate_stats(cor, sheet)
        verdicts = assess.group_verdicts(groups, per_sample, excl, BY_ID["replicate"])
        self.assertEqual(verdicts.loc["B", "verdict"], "MODERATE")
        self.assertEqual(verdicts.loc["B", "outliers"], "")
        self.assertIn("cannot be named", verdicts.loc["B", "note"])

    def test_pca_outlier_ratio_needs_three_members(self):
        scores = pd.DataFrame({"PC1": [0.0, 0.1, 0.2, 5.0], "PC2": [0.0, 0.1, 0.0, 5.0]}, index=list("abcd"))
        out = met.pca_outlier_ratio(scores, pd.Series({"a": "G", "b": "G", "c": "G", "d": "G"}))
        self.assertEqual(out.idxmax(), "d")
        self.assertGreater(out["d"], 3.0)
        pair = met.pca_outlier_ratio(scores, pd.Series({"a": "G", "b": "G", "c": "H", "d": "H"}))
        self.assertTrue((pair == "n/a").all())

    def test_downsampled_detection_is_deterministic_and_depth_capped(self):
        counts = make_counts().set_index("geneID")[SAMPLES]
        a, depth_a = met.downsampled_detection(counts, SAMPLES)
        b, depth_b = met.downsampled_detection(counts, SAMPLES)
        self.assertTrue(a.equals(b))
        self.assertLessEqual(depth_a, 5_000_000)

    def test_strand_from_fractions(self):
        self.assertEqual(met.strand_from_fractions(1.0, 96.0), (96 / 97, "reverse"))
        self.assertEqual(met.strand_from_fractions(48.0, 49.0)[1], "unstranded")
        self.assertEqual(met.strand_from_fractions(float("nan"), 3.0)[1], "unknown")


class InteractiveDataTests(unittest.TestCase):
    def test_json_is_script_safe_and_nan_becomes_null(self):
        text = ix.to_json({"a": float("nan"), "b": "</script>", "c": np.float64(1.5)})
        self.assertNotIn("</", text)
        self.assertEqual(json.loads(text.replace("<\\/", "</"))["a"], None)

    def test_cluster_order_is_a_permutation(self):
        rng = np.random.default_rng(0)
        m = np.corrcoef(rng.normal(size=(8, 30)))
        self.assertEqual(sorted(ix.cluster_order(m)), list(range(8)))


# ------------------------------------------------------------------ end to end ----

class EndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        overrides = {"S_B2": dict(mapped=62.0, dup=94.0, aligned=40e6, status="WARNING"), "S_A3": dict(rev=2.0, fwd=95.0, status="WARNING")}
        counts = make_counts(shift={"S_B1": ([0], 0.1), "S_B2": ([0], 0.1)})
        cls.srm = write_run(root, counts, overrides)
        cls.sheet = write_sheet(root)
        targets = root / "targets.tsv"
        pd.DataFrame([{"target": "TARGETX_KD", "gene_symbol": "TARGETX"}]).to_csv(targets, sep="\t", index=False)
        rseqc = root / "rseqc"
        rseqc.mkdir()
        (rseqc / "S_A1.infer_experiment.txt").write_text(PE, encoding="utf-8")
        cls.out = root / "out"
        cls.summary = expr_qc.run(cls.srm, cls.sheet, RULES_PATH, cls.out, targets=targets, rseqc_dir=rseqc, control="SCR")
        cls.v = pd.read_csv(cls.out / "tables" / "sample_verdicts.tsv", sep="\t", index_col=0, na_values=[""], keep_default_na=False)
        cls.m = pd.read_csv(cls.out / "tables" / "qc_metrics_per_sample.tsv", sep="\t", index_col=0)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_outputs_exist(self):
        for rel in ("QC_report.html", "QC_report.md", "summary.json", "tables/sample_verdicts.tsv", "tables/rule_results.tsv",
                    "tables/replicate_groups.tsv", "tables/knockdown_check.tsv", "figures/pca.png", "figures/pca.pdf", "figures/pca.web.png",
                    "figures/supplemental/correlation_heatmap.png", "figures/knockdown.png"):
            self.assertTrue((self.out / rel).is_file(), rel)

    def test_verdict_vocabulary(self):
        self.assertTrue(set(self.v["verdict"]) <= {"GOOD", "ACCEPTABLE", "CAUTION", "POOR", "INCONCLUSIVE"})

    def test_strand_protocol_mismatch_is_poor(self):
        self.assertEqual(self.v.loc["S_A3", "verdict"], "POOR")
        self.assertIn("strand_protocol:FAIL", self.v.loc["S_A3", "issues"])

    def test_low_mapping_sample_is_flagged(self):
        self.assertIn("mapping:WARN", self.v.loc["S_B2", "issues"])
        self.assertIn(self.v.loc["S_B2", "verdict"], ("CAUTION", "POOR"))

    def test_clean_sample_is_good(self):
        self.assertEqual(self.v.loc["S_A1", "verdict"], "GOOD")

    def test_singleton_group_is_not_evaluated_for_replicates(self):
        groups = pd.read_csv(self.out / "tables" / "replicate_groups.tsv", sep="\t", index_col=0)
        self.assertEqual(groups.loc["C", "verdict"], "NO_REPLICATE")
        self.assertIn("Replicate concordance", self.v.loc["S_C1", "not_evaluated"])

    def test_rseqc_overrides_automapper_strand_for_sample_with_file(self):
        self.assertEqual(self.m.loc["S_A1", "strand_source"], "RSeQC")
        self.assertEqual(self.m.loc["S_A2", "strand_source"], "Automapper")
        self.assertAlmostEqual(self.m.loc["S_A1", "rseqc_dominant_fraction"], 0.9582 / (0.9582 + 0.0246), places=4)

    def test_knockdown_detected(self):
        knock = pd.read_csv(self.out / "tables" / "knockdown_check.tsv", sep="\t")
        self.assertTrue((knock["log2fc"] < -1).all())

    def dashboard_data(self):
        page = (self.out / "QC_report.html").read_text(encoding="utf-8")
        blob = page.split("window.QCDATA=", 1)[1].split(";</script>", 1)[0].replace("<\\/", "</")
        return page, json.loads(blob)

    def test_dashboard_is_self_contained_and_complete(self):
        page, data = self.dashboard_data()
        self.assertNotIn("src=", page.replace("src='data", ""))
        self.assertEqual(len(data["samples"]), len(self.v))
        self.assertIn('class="logo"', page)
        self.assertEqual(data["ui"]["pageLabels"]["library"], "Library quality")
        self.assertEqual(len(data["pairs"]["ids"]), len(self.v))
        self.assertTrue(data["knockdown"])
        self.assertTrue({t["id"] for t in data["inventory"]["tests"]} >= {"rseqc_infer", "replicate", "knockdown"})
        self.assertEqual(next(t for t in data["inventory"]["tests"] if t["id"] == "rseqc_infer")["status"]["S_A1"], "AVAILABLE")
        for rule in data["rules"]:
            lines = [v for ln in rule["lines"].values() for k, v in ln.items() if k in ("warn", "fail", "critical") and v is not None]
            if rule["scope"] != "knockdown" and lines:
                self.assertTrue(rule["axis"][0] <= min(lines) and max(lines) <= rule["axis"][1], rule["id"])
        for s in data["samples"]:
            self.assertEqual(s["lk"], s["rtype"])
            self.assertIn("PC1", s["metrics"])

    def test_shared_dashboard_core_matches_manifest(self):
        import hashlib
        root = Path(__file__).resolve().parent.parent
        manifest = json.loads((root / "assets" / "core_manifest.json").read_text())
        for rel, digest in manifest["files"].items():
            self.assertEqual(hashlib.sha256((root / rel).read_bytes()).hexdigest(), digest, rel + " differs from the shared core manifest")

    def test_dataset_findings_mention_excluded_sample_and_unknown_pairing(self):
        text = " ".join(f["message"] for f in self.summary["dataset_findings"])
        self.assertIn("INCLUDED=no", text)
        self.assertIn("PAIRED is unknown", text)

    def test_cab_status_agreement_is_reported(self):
        text = " ".join(f["message"] for f in self.summary["dataset_findings"])
        self.assertIn("agrees with the CAB mapping-status criteria", text)

    def test_cab_status_check_flags_disagreement(self):
        metrics = pd.DataFrame({"name": ["a", "b"], "report_status": ["PASS", "WARNING"], "reads_raw": [1e8, 1e8], "aligned_reads": [7e7, 7e7],
                                "rrna_pct": [1.0, 1.0], "dup_pct": [60.0, 10.0], "expected_strand_pct": [90.0, "n/a"]}, index=["a", "b"])
        out = assess.cab_status_check(metrics, RULES)
        self.assertEqual(out["compared"], 2)
        self.assertEqual(len(out["mismatches"]), 2)

    def test_name_mismatch_stops_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            srm = write_run(root, make_counts().rename(columns={"S_C1": "S_C9"}))
            with self.assertRaises(QCInputError):
                expr_qc.run(srm, write_sheet(root), RULES_PATH, root / "out")

    def test_cli_returns_2_on_input_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            srm = write_run(root, make_counts().rename(columns={"S_C1": "S_C9"}))
            code = expr_qc.main(["--srmDir", str(srm), "--sampleSheet", str(write_sheet(root)), "--rules", str(RULES_PATH),
                                 "--outDir", str(root / "out")])
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
