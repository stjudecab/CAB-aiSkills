# Changelog

## 0.3.0 - 2026-12-14

- Ported to CAB-aiSkills (renamed from `methylation-benchmark-std`); `SKILL_NAME`, sidebar footer, script
  docstrings, dashboard assets and tests use `methylation-benchmark`; sibling skills are referenced without `-std`
  (`methylation-qc-evaluation`, `peak-qc-evaluation`).
- Report logo: `assets/logo.svg` is the CAB aiSkills logo (white variant, "methylation-benchmark"), inlined at the
  start of the sidebar brand block exactly where the shared core used by `peak-qc-evaluation` puts it
  (`core.render(..., logo=ASSETS / "logo.svg")`). The dashboard test now also checks this placement.
- Persistent environment: new `scripts/ensure_env.sh` (Conda-family prefix under
  `~/.cache/cursor-skills/methylation-benchmark/conda-env/`, spec-hash check, `--force-rebuild`),
  `scripts/skill_env.py` (bootstrap at the start of `mbench.py`; `METHYLATION_BENCHMARK_SKIP_ENV_BOOTSTRAP=1` to skip)
  and `scripts/run_with_skill_env.sh`.
- Audit trail: new global `mbench.py --runDir` writes `<runDir>/logs/mbench.log` (command, cwd, Python, numpy and
  pandas versions at start); `run_metadata.json` (from `record_run.py finalize`) is listed in the reproducibility
  contract.
- Citations: new `references/citations.md` (Lin 1989 Biometrics, Bland & Altman 1986 Lancet, two-proportion z-test,
  Gini/Lorenz, M-bias, annotation sources, Okabe-Ito, and the tools whose outputs are parsed: Bismark, MethylDackel,
  bwa-meth, nf-core/methylseq, rastair). The report References section gains Bismark, nf-core/methylseq and bwa-meth.
- Public-repository clean-up: the private TwistBFX execution skill is no longer referenced (inputs are described as
  methylation pipeline outputs, e.g. nf-core/methylseq, Bismark, MethylDackel/TwistBFX-style); institution-specific
  scheduler rules, private run identifiers, private paths and evidence tags are removed; example design sheets use
  generic names. The `twistbfx` adapter value and all CLI flags are unchanged.
- Renamed helper functions without a leading underscore (`jsonValue`, test `syntheticGenome`); copyright header on
  `mbench.py`. Frontmatter gains `license`, `metadata.author`, `last_reviewed`. 15 tests pass.


## 2026-12-08

- 0.2.0: the gene-body metaprofile (F14, F14b, F15) uses the deepTools `computeMatrix scale-regions` layout
  (Ramirez et al. 2016) instead of 20 body bins plus one averaged point per flank:
  - New `compute`/`all` options: `--geneFlank` (bp, default 2000, max 5000), `--geneFlankBins` (default 20, 100-bp
    bins) and `--geneBodyBins` (default 50). Flanks are binned by absolute distance to the TSS/TES, the body by relative
    position. All bins are drawn with equal width, so the profile is one continuous line with ticks at -flank, TSS,
    TES and +flank.
  - The reference stores a new `dist_gene` array (int32: 0 inside the representative gene body, else signed bp to the
    nearest TSS or TES up to 5 kb) and `gene_flank_max_bp` in the manifest. Gene bodies now take precedence over
    other genes' flanks; before, the gene that started first won even in another gene's body. A reference built
    before 0.2.0 stops `compute` with exit 2 and must be rebuilt; the CpG index and the ingest counts are unchanged.
  - The layout is written to `bench_data.json` (`meta.gene_profile`) and described in the captions, the F14 explanation
    and Methods. deepTools2 was added to References.
- F14/F15 legend moved below the panels, so it no longer covers the first panel; it also labels the replicate band.
- F11/F12 x-axis titles are split into two lines so they stay within their panel. The density tick reads "0 (none)".
- Two tests cover the reference flank distances (strand-aware) and the profile bin assignment (15 tests in total).

- Report texts audited section by section for undefined terms, unstated filters and missing citations; the templates
  in `scripts/mbench_texts.py` now state them:
  - Methods has a References section with full citations and DOIs: Bland-Altman, Lin's CCC, the two-proportion z-test,
    Gini/Lorenz, CpG island, shore and shelf, GENCODE, RepeatMasker, ENCODE cCREs and the WGBS standard, M-bias, TAPS,
    EM-seq, bisulfite coverage bias, nf-core, MethylDackel, rastair, and Liu et al. 2021 (singleton CpGs).
  - The genomic-context method now names the annotation files and spells out the cCRE classes.
    `other_repeat` lists its members.
  - CpG density is defined as other CpGs within +-50 bp, the CpG itself not counted. The nearest-feature assignment,
    windows and gene-body flank bins of the profiles are stated.
  - The site-level coverage thresholds are listed: k values, 10x and --minCov.
  - Fixed definitions that did not match the code:
    - context agreement, F13 and its table use CpGs >=10x in both arms, not minCov;
    - depth profiles use all CpGs;
    - captions no longer print the literal word "minCov".
  - Removed or qualified unsourced expected values for Gini, chrY/autosome and chrM.
  - Control libraries are no longer described as spike-in DNA only. Delivered depth and mapping rate give each
    pipeline's definition.
  - F07 is described as a binned-quantile Bland-Altman variant.
  - F08 says the discordance rate is a nominal per-CpG screen without FDR control.
  - M-bias: the read interior (positions 21 to length - 20) and the source of the inclusion bounds are stated
    (nf-core passes the rastair mbiasparser trims to rastair call). The unsourced 5 pp cut-off is removed.
- F11/F12 (methylation and depth by context):
  - Panel titles and x-axis titles per family; density tick "0 (none within +-50 bp)".
  - Sample markers coloured and shaped by replicate group and jittered, with group sizes in a shared legend, so that
    near-identical replicates no longer collapse into one dot.
  - F10 replicate points are jittered.
- Key findings:
  - Per-class signed differences read "most / least negative" when all classes have one sign.
  - The PCA distance states its unit.
  - Global methylation is labelled read-weighted.
  - The only-one-arm fractions say "of nuclear CpGs".
- The nuclear CpG count (`n_cpg_nuclear`, chr1-22 + chrX) is stored in the run metadata and used for the overview
  tile, the F02 caption and the texts. The earlier F02 caption hard-coded "~28.7 M"; the hg38 count is 29,175,448.
  The arm summary row is renamed "Mapped, as reported (%)".
- Figures, second pass of the audit:
  - F07 Bland-Altman: all biological samples share one y-axis. Control libraries are in their own row(s) with their
    own shared y-axis. Arm names are given once in the title instead of a wrapped y-label.
  - F09: the heatmap prints r in every cell (up to 24 profiles) and states its colour range. PCA draws the arms as
    concentric markers, so coincident arms stay visible.
  - F14/F14b/F15: the two 2-kb gene-body flank bins are separate points, not joined to the body line. Ticks read
    "0-2 kb up/down".
  - F17 M-bias:
    - lines coloured by replicate group, control libraries grey and dashed, shared legend;
    - one shared y-axis;
    - each distinct inclusion bound is drawn once (darker = more libraries).
- Arm summary: the Non-CpG row is labelled as a bisulfite/EM-seq conversion proxy. A metric missing for one arm says
  "not reported by <arm>" in the Source column.
- Test: no template placeholder or bare "minCov" remains in captions, explanations or Methods, and the References
  section is present. 14 tests pass.

## 2026-12-07

- Added `methylation-benchmark-std` (private collection) from evidence-linked SkillSpec version `0.1.0` (`STD`, decision `novel`).
- Added a machine-readable runtime environment contract.
- Added mandatory request, exact-command, parameter, skill/version, manifest, and JSON/Markdown summary recording for every run.
- Recorded generated workflow evidence and review requirements.
- Report: interactive dashboard in the CAB `*-qc-evaluation` style (shared `assets/dashboard_core.css` core 1.0.0,
  skill logo `assets/logo.svg`, ten pages, wide tables with sort, filter, paging and CSV, figures with in-page zoom).
  Every figure and table has a collapsed "How it is calculated and how to read it" panel; Methods & definitions has
  seven sections. All texts are reusable templates in `scripts/mbench_texts.py` filled with the run's arm names,
  minCov, CpG universe and scenario.
- Arm summary: columns `Source` (pipeline output or recomputed identically) and `B > A (libraries)`; new figure
  F01b with the per-library differences behind the `Median B - A` column (pipeline mode).
- Figures: one wrapped axis title per grid row/column (no overlapping labels), wrapped arm names, labelled colour bars
  (F05 shared log scale, F13 signed and absolute difference), statistics moved out of the F05 heatmaps, F07 median
  drawn on top, F16 restricted to biological samples with a 20-colour palette and the legend outside.
- Verified before installation: an independent re-computation from the count vectors (dev `qc/audit_metrics.py`)
  matched all 117 checked values of the first real benchmark run after two fixes made here: the Gini coefficient is exact (it
  had capped depth at 5000) and beta thresholds use a 1e-6 tolerance (exact ratios at 0.2/0.8 no longer flip by
  float32 rounding). 14 bundled tests pass in a clean environment built from `environment.yml` (Python 3.12) and in
  a shared development environment (Python 3.10); a recorder smoke run validates. `scripts/check_dashboard.js` (jsdom) reports no
  script errors on that report.
- Accuracy against a truth set and DMR-level concordance are open question uq-002 (no longer a proposed workflow step), so the installed package passes strict validation. Protocol mode is only tested on synthetic data (uq-003).
