#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: test_universal_inputs.py
# Description:
# Tests of the universal input layer (CAB, nf-core/MultiQC, generic manifest, per-sample quant files, missing metrics).
#########################################################################
"""Tests of the universal input layer on synthetic fixtures written to temporary folders (no real data, no network)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

os.environ.setdefault("EXPRESSION_QC_EVALUATION_SKIP_ENV_BOOTSTRAP", "1")
PKG = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PKG / "scripts"))

import expr_qc  # noqa: E402
import expr_qc_inputs as inputs  # noqa: E402
import expr_qc_layouts as layouts  # noqa: E402
from expr_qc_common import QCInputError  # noqa: E402
from test_expr_qc import SAMPLES, GROUPS, make_counts, write_run, write_sheet  # noqa: E402

RULES_PATH = PKG / "assets" / "rules.json"
PE = '''This is PairEnd Data
Fraction of reads failed to determine: 0.0172
Fraction of reads explained by "1++,1--,2+-,2-+": 0.0246
Fraction of reads explained by "1+-,1-+,2++,2--": 0.9582
'''


def generic_sheet(root: Path, header=("sample", "condition", "strandedness"), strand="ISR", extra: dict | None = None,
                  name="manifest.tsv") -> Path:
    """nf-core-style sample sheet (sample, condition, strandedness) plus optional columns."""
    rows = []
    for s in SAMPLES:
        row = {header[0]: s, header[1]: GROUPS[s], header[2]: strand, "replicate": s[-1], "batch": "b1" if s < "S_B" else "b2",
               "paired": "PE"}
        row.update((extra or {}).get(s, {}))
        rows.append(row)
    path = root / name
    pd.DataFrame(rows).to_csv(path, sep="\t", index=False)
    return path


def featurecounts_matrix(root: Path, genes: int = 9000) -> Path:
    """featureCounts output: program header line, annotation columns, BAM paths as sample columns."""
    counts = make_counts(genes=genes)
    fc = pd.DataFrame({"Geneid": counts["geneID"], "Chr": "chr1", "Start": 1, "End": 1000, "Strand": "+", "Length": 1000})
    for s in SAMPLES:
        fc[f"/data/align/{s}.Aligned.sortedByCoord.out.bam"] = counts[s]
    path = root / "featurecounts.txt"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write('# Program:featureCounts v2.0.6; Command:"featureCounts" "-s" "2"\n')
        fc.to_csv(fh, sep="\t", index=False)
    return path


def nfcore_tree(root: Path) -> Path:
    """Minimal nf-core/rnaseq results folder with a merged gene matrix and MultiQC tables."""
    res = root / "results"
    (res / "star_salmon").mkdir(parents=True)
    counts = make_counts(genes=4000)
    m = counts.rename(columns={"geneID": "gene_id", "geneSymbol": "gene_name"}).drop(columns=["bioType", "annotationLevel"])
    m.to_csv(res / "star_salmon" / "salmon.merged.gene_counts.tsv", sep="\t", index=False)
    mq = res / "multiqc" / "star_salmon" / "multiqc_data"
    mq.mkdir(parents=True)
    gs = []
    for s in SAMPLES:
        gs.append({"Sample": s, "STAR_mqc-generalstats-star-uniquely_mapped_percent": 88.0,
                   "STAR_mqc-generalstats-star-multimapped_percent": 6.0, "STAR_mqc-generalstats-star-uniquely_mapped": 4.0e7,
                   "Picard_mqc-generalstats-picard-PERCENT_DUPLICATION": 0.35})
        gs.append({"Sample": f"{s}_1", "FastQC_mqc-generalstats-fastqc-percent_duplicates": 70.0})
    pd.DataFrame(gs).to_csv(mq / "multiqc_general_stats.txt", sep="\t", index=False)
    pd.DataFrame([{"Sample": s, "total_reads": 5.0e7, "uniquely_mapped": 4.4e7, "multimapped": 3.0e6,
                   "uniquely_mapped_percent": 88.0, "multimapped_percent": 6.0} for s in SAMPLES]).to_csv(mq / "multiqc_star.txt", sep="\t", index=False)
    pd.DataFrame([{"Sample": s, "pe_sense": 0.02, "pe_antisense": 0.95, "failed": 0.03} for s in SAMPLES]).to_csv(
        mq / "multiqc_rseqc_infer_experiment.txt", sep="\t", index=False)
    pd.DataFrame([{"Sample": s, "cds_exons_tag_pct": 55.0, "5_utr_exons_tag_pct": 5.0, "3_utr_exons_tag_pct": 20.0,
                   "introns_tag_pct": 12.0, "other_intergenic_tag_pct": 4.0} for s in SAMPLES]).to_csv(
        mq / "multiqc_rseqc_read_distribution.txt", sep="\t", index=False)
    pd.DataFrame([{"Sample": s, "PERCENT_DUPLICATION": 0.35} for s in SAMPLES]).to_csv(mq / "multiqc_picard_dups.txt", sep="\t", index=False)
    return res


def read_log(out: Path) -> str:
    return (out / "logs" / "expr_qc.log").read_text(encoding="utf-8")


class SynonymTests(unittest.TestCase):
    def test_normalisation_and_multiqc_prefix(self):
        self.assertEqual(inputs.normalizeHeader("MAPPED (%)"), "mapped_pct")
        self.assertEqual(layouts.normalizeMetricName("STAR_mqc-generalstats-star-uniquely_mapped_percent"), ("uniquely_mapped_percent", True))
        self.assertEqual(inputs.normalizeHeader("5'-3' bias"), "5_3_bias")

    def test_synonym_table_is_unambiguous(self):
        doc = layouts.loadSynonyms()
        self.assertIn("mapped_pct", doc["canonical"])

    def test_clean_sample_names(self):
        self.assertEqual(layouts.cleanSampleName("/x/y/S1.Aligned.sortedByCoord.out.bam"), "S1")
        self.assertEqual(layouts.cleanSampleName("S1.markdup.sorted.bam"), "S1")

    def test_star_log_and_salmon_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            log = root / "S1.Log.final.out"
            log.write_text("                          Number of input reads |\t1000\n"
                           "                   Uniquely mapped reads number |\t900\n"
                           "                        Uniquely mapped reads % |\t90.00%\n"
                           "        Number of reads mapped to multiple loci |\t50\n"
                           "             % of reads mapped to multiple loci |\t5.00%\n", encoding="utf-8")
            parsed = layouts.parseStarLog(log)
            self.assertEqual(parsed["uniquely_mapped_reads_pct"], "90.00%")
            sal = root / "S1"
            (sal / "aux_info").mkdir(parents=True)
            (sal / "aux_info" / "meta_info.json").write_text(json.dumps({"num_processed": 100, "num_mapped": 80, "percent_mapped": 80.0}))
            (sal / "lib_format_counts.json").write_text(json.dumps({"expected_format": "ISR", "ISF": 2, "ISR": 98, "IU": 0}))
            m = layouts.parseSalmonDir(sal)
            self.assertAlmostEqual(m["reverse_stranded_pct"], 98.0)
            self.assertAlmostEqual(m["percent_mapped"], 80.0)


class ManifestValidationTests(unittest.TestCase):
    def test_nfcore_headers_and_strand_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = inputs.load_sample_sheet(generic_sheet(Path(tmp)))
            self.assertEqual(set(sheet["EXPECTED_STRAND"]), {"reverse"})
            self.assertEqual(set(sheet["PAIRED"]), {"yes"})
            self.assertEqual(sheet.loc["S_A1", "GROUP"], "A")
            self.assertEqual(sheet.loc["S_A1", "BATCH"], "b1")

    def test_malformed_manifests_fail_with_actionable_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cases = [(generic_sheet(root, header=("sample", "batchx", "strandedness"), name="a.tsv"), "GROUP"),
                     (generic_sheet(root, strand="auto", name="b.tsv"), "protocol record"),
                     (generic_sheet(root, strand="stranded", name="c.tsv"), "aliases"),
                     (generic_sheet(root, extra={"S_A2": {"sample": "S_A1"}}, name="d.tsv"), "one row per sample"),
                     (generic_sheet(root, extra={"S_A1": {"quant": "missing/quant.sf"}}, name="e.tsv"), "do not exist")]
            for path, text in cases:
                with self.assertRaises(QCInputError, msg=path.name) as ctx:
                    inputs.load_sample_sheet(path)
                self.assertIn(text, str(ctx.exception), path.name)

    def test_unknown_layout_lists_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "res").mkdir()
            (root / "res" / "my_counts_table.tsv").write_text("x\n")
            sheet = inputs.load_sample_sheet(generic_sheet(root))
            with self.assertRaises(QCInputError) as ctx:
                layouts.loadInputs(sheet, root / "manifest.tsv", input_dir=root / "res")
            self.assertIn("my_counts_table.tsv", str(ctx.exception))

    def test_column_renames_validation_and_percent_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sheet = inputs.load_sample_sheet(generic_sheet(root))
            ren = root / "column_renames.tsv"
            ren.write_text("source_column\tcanonical\nfoo\tnot_a_metric\n")
            with self.assertRaises(QCInputError):
                layouts.loadColumnRenames(ren, layouts.loadSynonyms())
            table = pd.DataFrame({"sample": SAMPLES, "rRNA %": [150.0] * 6}).astype(str)
            with self.assertRaises(QCInputError) as ctx:
                layouts.mapMetricsTable(table, "m.tsv", layouts.loadSynonyms(), [], sheet, [])
            self.assertIn("outside 0-100", str(ctx.exception))

    def test_log_transformed_matrix_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sheet = inputs.load_sample_sheet(generic_sheet(root))
            rng = np.random.default_rng(1)
            m = pd.DataFrame(rng.normal(5, 2, size=(500, 6)).clip(0.1), columns=SAMPLES)
            m.insert(0, "gene_id", [f"G{i}" for i in range(500)])
            m.to_csv(root / "log2cpm.tsv", sep="\t", index=False)
            with self.assertRaises(QCInputError) as ctx:
                layouts.readExpressionMatrix(root / "log2cpm.tsv", "auto", sheet, [])
            self.assertIn("log-transformed", str(ctx.exception))


class CabLayoutTests(unittest.TestCase):
    def test_cab_layout_detected_from_input_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            srm = write_run(root, make_counts())
            self.assertEqual(layouts.detectLayout(srm)["layout"], "cab")
            out = root / "out"
            summary = expr_qc.run(None, write_sheet(root), RULES_PATH, out, input_dir=srm)
            self.assertEqual(summary["inputs"]["layout"], "cab")
            self.assertTrue(summary["inputs"]["cab_criteria"])
            self.assertIn("Detected input layout: cab", read_log(out))
            rr = pd.read_csv(out / "tables" / "rule_results.tsv", sep="\t")
            self.assertIn("PASS", set(rr.loc[rr["rule"] == "cab_reads_raw", "status"]))


class GenericManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.sheet = generic_sheet(root)
        matrix = featurecounts_matrix(root)
        metrics = root / "my_metrics.csv"
        pd.DataFrame([{"Sample": s, "Total Reads": 6.0e7, "Mapped Reads": 8.0e7 if s != "S_B2" else 1.2e7,
                       "Mapping Rate": 0.93 if s != "S_B2" else 0.55, "dup frac": 0.30, "rRNA Rate": 0.02,
                       "Exonic Rate": 0.75, "Intergenic Rate": 0.05, "sense": 3.0, "antisense": 95.0} for s in SAMPLES]).to_csv(metrics, index=False)
        ren = root / "column_renames.tsv"
        ren.write_text("source_column\tcanonical\tscale\tfile\ndup frac\tdup_pct\tfraction\tmy_metrics.csv\n"
                       "sense\tforward_stranded_pct\t1\t*\nantisense\treverse_stranded_pct\t1\t*\n")
        cls.out = root / "out"
        req = root / "request.txt"
        req.write_text("Evaluate the QC of my RNA-seq run.\n")
        code = expr_qc.main(["--sampleSheet", str(cls.sheet), "--matrix", str(matrix), "--metrics", str(metrics),
                             "--columnRenames", str(ren), "--outDir", str(cls.out), "--runId", "20261214T000000Z",
                             "--agentRequestFile", str(req), "--agentWorkflow", "# workflow\n- built manifest"])
        assert code == 0
        cls.summary = json.loads((cls.out / "summary.json").read_text())
        cls.m = pd.read_csv(cls.out / "tables" / "qc_metrics_per_sample.tsv", sep="\t", index_col=0)
        cls.v = pd.read_csv(cls.out / "tables" / "sample_verdicts.tsv", sep="\t", index_col=0, keep_default_na=False)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_layout_matrix_and_metric_mapping(self):
        self.assertEqual(self.summary["inputs"]["layout"], "manifest")
        self.assertEqual(self.summary["inputs"]["matrix_type"], "counts")
        self.assertAlmostEqual(self.m.loc["S_A1", "mapped_pct"], 93.0)
        self.assertAlmostEqual(self.m.loc["S_A1", "dup_pct"], 30.0)
        self.assertAlmostEqual(self.m.loc["S_A1", "rrna_pct"], 2.0)
        self.assertEqual(self.m.loc["S_A1", "strand_source"], "pipeline metrics")
        self.assertAlmostEqual(self.m.loc["S_A1", "aligned_fragments"], 4.0e7)  # mapped reads halved for PAIRED=PE
        self.assertIn("column_renames.tsv", self.summary["inputs"]["metric_sources"]["dup_pct"])

    def test_cab_criteria_not_applied_to_other_pipelines(self):
        rr = pd.read_csv(self.out / "tables" / "rule_results.tsv", sep="\t", keep_default_na=False)
        self.assertEqual(set(rr.loc[rr["rule"] == "cab_reads_raw", "status"]), {"NA"})
        self.assertFalse(self.summary["inputs"]["cab_criteria"])

    def test_flags_and_good_samples(self):
        self.assertEqual(self.v.loc["S_A1", "verdict"], "GOOD")
        self.assertIn(self.v.loc["S_B2", "verdict"], ("CAUTION", "POOR"))
        self.assertIn("depth:", self.v.loc["S_B2", "issues"])

    def test_audit_trail(self):
        for rel in ("run_metadata.json", "logs/expr_qc.log", "logs/commands.log", "agent_request.txt", "agent_workflow.md",
                    "tables/input_inventory.tsv", "QC_report.html"):
            self.assertTrue((self.out / rel).is_file(), rel)
        meta = json.loads((self.out / "run_metadata.json").read_text())
        self.assertEqual(meta["skill"], "expression-qc-evaluation")
        self.assertEqual(meta["run_id"], "20261214T000000Z")
        self.assertIn("--matrix", meta["command"])
        self.assertIn("Expression matrix featurecounts.txt (featureCounts)", read_log(self.out))


class NfcoreLayoutTests(unittest.TestCase):
    def test_nfcore_multiqc_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            res = nfcore_tree(root)
            det = layouts.detectLayout(res)
            self.assertEqual(det["layout"], "nfcore")
            self.assertEqual(det["matrix"].name, "salmon.merged.gene_counts.tsv")
            out = root / "out"
            summary = expr_qc.run(None, generic_sheet(root), RULES_PATH, out, input_dir=res)
            m = pd.read_csv(out / "tables" / "qc_metrics_per_sample.tsv", sep="\t", index_col=0)
            self.assertAlmostEqual(m.loc["S_A1", "mapped_pct"], 94.0)            # unique + multi
            self.assertAlmostEqual(m.loc["S_A1", "aligned_fragments"], 4.7e7)    # STAR counts read pairs
            self.assertAlmostEqual(m.loc["S_A1", "dup_pct"], 35.0)               # Picard fraction x100, not FastQC
            self.assertAlmostEqual(m.loc["S_A1", "reverse_stranded_pct"], 95.0)  # RSeQC via MultiQC
            self.assertAlmostEqual(m.loc["S_A1", "utr_pct"], 25.0)               # 5' + 3' UTR
            self.assertEqual(m.loc["S_A1", "strand_observed"], "reverse")
            self.assertEqual(summary["inputs"]["layout"], "nfcore")
            log = read_log(out)
            self.assertIn("general statistics do not state", log)
            text = " ".join(f["message"] for f in summary["dataset_findings"])
            self.assertIn("[rrna_pct] 6/6", text)
            self.assertNotIn("replicate_spearman", text)  # singleton group: design limit, not a missing input
            self.assertIn("multiqc_picard_dups.txt", summary["inputs"]["metric_sources"]["dup_pct"])


class MissingMetricTests(unittest.TestCase):
    def test_matrix_only_is_inconclusive_never_good(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "out"
            summary = expr_qc.run(None, generic_sheet(root), RULES_PATH, out, matrix=featurecounts_matrix(root))
            v = pd.read_csv(out / "tables" / "sample_verdicts.tsv", sep="\t", index_col=0, keep_default_na=False)
            self.assertNotIn("GOOD", set(v["verdict"]))
            self.assertTrue((v["core_missing"].str.contains("depth")).all())
            text = " ".join(f["message"] for f in summary["dataset_findings"])
            self.assertIn("Not assessed for lack of input metrics", text)
            self.assertIn("[mapped_pct] 6/6", text)
            self.assertIn("Rule depth not assessed for 6/6 samples", read_log(out))

    def test_tpm_matrix_disables_library_size_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            counts = make_counts(genes=3000).set_index("geneID")[SAMPLES].astype(float)
            tpm = counts / counts.sum() * 1e6 * 1.0001
            tpm.index.name = "gene_id"
            tpm.reset_index().to_csv(root / "gene_tpm.tsv", sep="\t", index=False)
            out = root / "out"
            summary = expr_qc.run(None, generic_sheet(root), RULES_PATH, out, matrix=root / "gene_tpm.tsv")
            m = pd.read_csv(out / "tables" / "qc_metrics_per_sample.tsv", sep="\t", index_col=0)
            self.assertEqual(summary["inputs"]["matrix_type"], "tpm")
            self.assertTrue(m["genes_detected_ratio"].isna().all())
            self.assertTrue(m["counted_fragments"].isna().all())


class PerSampleQuantTests(unittest.TestCase):
    def test_rsem_and_salmon_files_are_merged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            counts = make_counts(genes=3000)
            extra = {}
            for i, s in enumerate(SAMPLES):
                if i % 2 == 0:
                    f = root / f"{s}.genes.results"
                    pd.DataFrame({"gene_id": counts["geneID"], "transcript_id(s)": "T", "length": 1000, "effective_length": 900,
                                  "expected_count": counts[s], "TPM": 1.0, "FPKM": 1.0}).to_csv(f, sep="\t", index=False)
                    extra[s] = {"quant": f.name}
                else:
                    d = root / f"salmon_{s}"
                    (d / "aux_info").mkdir(parents=True)
                    pd.DataFrame({"Name": counts["geneID"], "Length": 1000, "EffectiveLength": 900.0, "TPM": 1.0,
                                  "NumReads": counts[s]}).to_csv(d / "quant.genes.sf", sep="\t", index=False)
                    (d / "aux_info" / "meta_info.json").write_text(json.dumps({"num_processed": 4e7, "num_mapped": 3.6e7, "percent_mapped": 90.0}))
                    (d / "lib_format_counts.json").write_text(json.dumps({"ISF": 3, "ISR": 97}))
                    extra[s] = {"quant": d.name}
            sheet_path = generic_sheet(root, extra=extra)
            out = root / "out"
            summary = expr_qc.run(None, sheet_path, RULES_PATH, out)
            m = pd.read_csv(out / "tables" / "qc_metrics_per_sample.tsv", sep="\t", index_col=0)
            self.assertEqual(summary["inputs"]["matrix_type"], "counts")
            self.assertAlmostEqual(m.loc["S_A2", "mapped_pct"], 90.0)
            self.assertAlmostEqual(m.loc["S_A2", "reverse_stranded_pct"], 97.0)
            self.assertTrue(np.isnan(m.loc["S_A1", "mapped_pct"]))  # RSEM file carries no mapping metrics: not assessed
            self.assertIn("Merged 6 per-sample quantification files", read_log(out))

    def test_transcript_level_salmon_needs_tx2gene(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            f = root / "quant.sf"
            pd.DataFrame({"Name": ["T1", "T2"], "Length": 1000, "EffectiveLength": 900.0, "TPM": 1.0, "NumReads": [5, 6]}).to_csv(f, sep="\t", index=False)
            with self.assertRaises(QCInputError) as ctx:
                layouts.readQuantFile(f, None)
            self.assertIn("--tx2gene", str(ctx.exception))
            tx = root / "tx2gene.tsv"
            tx.write_text("transcript_id\tgene_id\nT1\tG1\nT2\tG1\n")
            values, _sym, kind = layouts.readQuantFile(f, layouts.loadTx2Gene(tx))
            self.assertEqual(float(values["G1"]), 11.0)
            self.assertIn("tx2gene", kind)


class RecorderModeTests(unittest.TestCase):
    def test_inside_record_run_directory_only_the_script_log_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_dir = root / "run"
            (run_dir / "logs").mkdir(parents=True)
            (run_dir / ".run-state.json").write_text("{}")
            (run_dir / "logs" / "commands.log").write_text("")
            srm = write_run(root, make_counts())
            expr_qc.run(srm, write_sheet(root), RULES_PATH, run_dir)
            self.assertTrue((run_dir / "logs" / "expr_qc.log").is_file())
            self.assertEqual((run_dir / "logs" / "commands.log").read_text(), "")
            self.assertFalse((run_dir / "run_metadata.json").exists())


class PackageConsistencyTests(unittest.TestCase):
    def test_rules_reference_is_current(self):
        import render_rules_reference as rr
        expected = rr.renderRules(json.loads(RULES_PATH.read_text(encoding="utf-8")))
        self.assertEqual((PKG / "references" / "qc-rules.md").read_text(encoding="utf-8"), expected,
                         "run scripts/render_rules_reference.py after editing assets/rules.json")

    def test_skill_name_is_consistent(self):
        pkg = json.loads((PKG / "skill-package.json").read_text())
        self.assertEqual(pkg["name"], PKG.name)
        self.assertIn(f"name: {PKG.name}\n", (PKG / "SKILL.md").read_text(encoding="utf-8"))
        self.assertEqual(expr_qc.SKILL_NAME, PKG.name)


class RseqcSearchTests(unittest.TestCase):
    def test_rseqc_files_found_in_subfolders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sub = root / "rseqc" / "infer_experiment"
            sub.mkdir(parents=True)
            (sub / "S_A1.infer_experiment.txt").write_text(PE)
            infer, tin = inputs.load_rseqc_dir(root / "rseqc", ["S_A1", "S_A2"])
            self.assertEqual(list(infer), ["S_A1"])
            self.assertEqual(tin, {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
