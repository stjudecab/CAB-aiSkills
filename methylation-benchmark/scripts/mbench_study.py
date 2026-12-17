"""Study mode: many question-specific benchmarks from one library sheet and one JSON study config.

A *study* is a set of libraries (one row each in a study sheet) and a list of *questions*. Each question selects
libraries, turns them into a standard design sheet and runs ``mbench.py all`` with question-appropriate settings
(protocol mode, binomial depth matching, capture-panel restriction, pairing). One shared ingest serves every
question through ``COUNTS_ID``. ``summarize`` collects the key tables of all questions and draws the cross-question
figures (protocol agreement matrix, context offsets, input titration, conversion background, window concordance).

Question types (``type`` in the config):

* ``protocols`` -- different protocols on the same biosample(s): ARM = PROTOCOL, GROUP = BIOSAMPLE, replicate
  libraries become SAMPLE_KEY ``<BIOSAMPLE>_r<n>``. Depth-matched to the shallowest arm.
* ``titration`` -- one protocol, several levels of a factor (default INPUT_NG): ARM = factor level.
* ``condition`` -- protocols compared within each level of a condition (e.g. FFPE yes/no): ARM = PROTOCOL,
  SAMPLE_KEY = BIOSAMPLE (+ level); only protocols present at every level are kept.
* ``reference`` -- like ``protocols`` plus REFERENCE=yes rows (public data) that are excluded from setting and
  receiving the depth target (``--thinSkipArms``).
* ``windows`` -- read-weighted methylation over fixed windows for shallow libraries against references (no
  ``mbench all``; computed by ``run``). For libraries too shallow for per-CpG concordance.

Selection: ``where`` (column -> value or list) and optional ``exclude``. Capture: when any selected row has
CAPTURE=yes and the study config gives ``regions`` (capture BED), statistics are restricted to it automatically
(``"regions": false`` in a question disables this; a path overrides it).
"""
from __future__ import annotations

import json
import re
import shlex
import subprocess
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from mbench_common import LOG, load_counts, write_json

SHEET_REQUIRED = ("LIB_ID", "PROTOCOL", "BIOSAMPLE", "SAMPLE_ID", "ADAPTER")
QUESTION_TYPES = ("protocols", "titration", "condition", "reference", "windows")
DESIGN_COLS = ["ARM", "SAMPLE_KEY", "SAMPLE_ID", "GROUP", "LABEL", "ROLE", "ADAPTER", "DELIVERY_DIR", "CPG_FILE",
               "INVERTED", "INCLUDED", "COUNTS_ID"]
YES = {"yes", "y", "true", "1"}


class StudyError(ValueError):
    """Invalid study sheet or study config (exit status 2 in the CLI)."""


# ----------------------------------------------------------------------------------------------- sheet and config
def safe_id(text: str) -> str:
    """Return a file-name-safe identifier.

    Args:
        text (str): Any label.

    Returns:
        str: ``text`` with every character outside ``[A-Za-z0-9._-]`` replaced by ``_``.
    """
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(text)).strip("_")


def is_yes(v: object) -> bool:
    """Return True for yes/true/1 (case-insensitive).

    Args:
        v (object): Cell value.

    Returns:
        bool: Whether the value means yes.
    """
    return str(v).strip().lower() in YES


def load_sheet(path: Path) -> pd.DataFrame:
    """Read and validate a study sheet (one row per library).

    Required columns: LIB_ID (unique), PROTOCOL, BIOSAMPLE, SAMPLE_ID, ADAPTER and DELIVERY_DIR or CPG_FILE.
    Optional: INPUT_NG, REP, ROLE (sample | control_library), INVERTED, CAPTURE, REFERENCE, LABEL, COUNTS_ID and any
    other factor columns used by ``where`` or ``factor``.

    Args:
        path (Path): Tab-separated study sheet.

    Returns:
        pd.DataFrame: Sheet with defaults filled (strings).

    Raises:
        StudyError: Missing columns, duplicated LIB_ID or a row without a data path.
    """
    try:
        df = pd.read_csv(path, sep="\t", dtype=str).fillna("")
    except (OSError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise StudyError(f"cannot read study sheet {path}: {exc}") from exc
    miss = [c for c in SHEET_REQUIRED if c not in df.columns]
    if miss:
        raise StudyError(f"study sheet {path}: missing required column(s) {miss}; found {list(df.columns)}")
    for c, d in (("DELIVERY_DIR", ""), ("CPG_FILE", ""), ("ROLE", "sample"), ("INVERTED", "no"), ("CAPTURE", "no"),
                 ("REFERENCE", "no"), ("REP", ""), ("LABEL", ""), ("COUNTS_ID", ""), ("INPUT_NG", "")):
        if c not in df.columns:
            df[c] = d
    df.loc[df.ROLE == "", "ROLE"] = "sample"
    dup = df.LIB_ID[df.LIB_ID.duplicated()].tolist()
    if dup:
        raise StudyError(f"study sheet {path}: duplicated LIB_ID {dup}")
    nopath = df.LIB_ID[(df.DELIVERY_DIR == "") & (df.CPG_FILE == "")].tolist()
    if nopath:
        raise StudyError(f"study sheet {path}: rows without DELIVERY_DIR or CPG_FILE: {nopath}")
    df.loc[df.COUNTS_ID == "", "COUNTS_ID"] = df.LIB_ID.map(lambda x: "LIB__" + safe_id(x))
    return df


def load_config(path: Path) -> dict:
    """Read and validate a study config (JSON).

    Keys: ``title``, ``regions`` (capture BED, optional), ``questions`` (list; each with ``name``, ``type`` and
    ``where``; optional ``exclude``, ``factor``, ``factorUnit``, ``thinTo``, ``regions``, ``referenceArm``,
    ``title``, ``groupBy``, ``window``, ``minReads``, ``libraries``, ``references``), ``ingestWorkers``.

    Args:
        path (Path): JSON file.

    Returns:
        dict: Parsed config.

    Raises:
        StudyError: Unknown question type, duplicated or unsafe question name, missing ``where``.
    """
    try:
        cfg = json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise StudyError(f"cannot read study config {path}: {exc}") from exc
    qs = cfg.get("questions") or []
    if not qs:
        raise StudyError(f"study config {path}: no questions")
    seen = set()
    for q in qs:
        if q.get("type") not in QUESTION_TYPES:
            raise StudyError(f"question {q.get('name')!r}: type must be one of {QUESTION_TYPES}, got {q.get('type')!r}")
        if not q.get("name") or safe_id(q["name"]) != q["name"] or q["name"] in seen:
            raise StudyError(f"question name {q.get('name')!r} must be unique and match [A-Za-z0-9._-]+")
        seen.add(q["name"])
        if q["type"] != "windows" and not isinstance(q.get("where"), dict):
            raise StudyError(f"question {q['name']}: 'where' (column -> value or list) is required")
    return cfg


def select(sheet: pd.DataFrame, where: dict | None, exclude: dict | None = None) -> pd.DataFrame:
    """Return the sheet rows matching every ``where`` condition and no ``exclude`` condition.

    Args:
        sheet (pd.DataFrame): Study sheet.
        where (dict | None): Column -> value or list of accepted values.
        exclude (dict | None): Column -> value or list of rejected values.

    Returns:
        pd.DataFrame: Selected rows (copy).

    Raises:
        StudyError: A condition names a column that is not in the sheet.
    """
    m = pd.Series(True, index=sheet.index)
    for cond, keep in ((where or {}, True), (exclude or {}, False)):
        for col, val in cond.items():
            if col not in sheet.columns:
                raise StudyError(f"selection column {col!r} not in study sheet")
            vals = [str(v) for v in (val if isinstance(val, list) else [val])]
            hit = sheet[col].isin(vals)
            m &= hit if keep else ~hit
    return sheet[m].copy()


# ----------------------------------------------------------------------------------------------- design builders
def design_row(r: pd.Series, arm: str, key: str, group: str) -> dict:
    """Build one design row for library ``r``.

    Args:
        r (pd.Series): Study sheet row.
        arm (str): ARM label.
        key (str): SAMPLE_KEY.
        group (str): GROUP.

    Returns:
        dict: Design row (DESIGN_COLS).
    """
    return {"ARM": arm, "SAMPLE_KEY": key, "SAMPLE_ID": r.SAMPLE_ID, "GROUP": group,
            "LABEL": r.LABEL or f"{arm}:{key}", "ROLE": r.ROLE, "ADAPTER": r.ADAPTER, "DELIVERY_DIR": r.DELIVERY_DIR,
            "CPG_FILE": r.CPG_FILE, "INVERTED": r.INVERTED or "no", "INCLUDED": "yes", "COUNTS_ID": r.COUNTS_ID}


def replicate_keys(sel: pd.DataFrame, arm_col: str, group_col: str = "BIOSAMPLE") -> list[str]:
    """Assign SAMPLE_KEY ``<group>_r<n>`` by replicate order within (arm, group).

    Replicates are ordered by REP, then LIB_ID, so pairing across arms is deterministic. Control libraries get
    ``control_<LIB_ID>``.

    Args:
        sel (pd.DataFrame): Selected rows.
        arm_col (str): Column holding the arm of each row.
        group_col (str): Column defining the biological group (default BIOSAMPLE; e.g. TISSUE to pair a public
            reference from other donors with the study samples of the same tissue).

    Returns:
        list[str]: SAMPLE_KEY per row, aligned with ``sel``.
    """
    keys = {}
    s = sel.assign(_o=sel.REP.where(sel.REP != "", sel.LIB_ID))
    for (_, bio), g in s[s.ROLE != "control_library"].groupby([arm_col, group_col]):
        for n, idx in enumerate(g.sort_values(["_o", "LIB_ID"]).index, 1):
            keys[idx] = f"{safe_id(bio)}_r{n}"
    return [keys.get(i, f"control_{safe_id(sel.at[i, 'LIB_ID'])}") for i in sel.index]


def build_design(sheet: pd.DataFrame, q: dict) -> tuple[pd.DataFrame, list[str]]:
    """Turn one question into a design sheet.

    Args:
        sheet (pd.DataFrame): Study sheet.
        q (dict): Question config.

    Returns:
        tuple[pd.DataFrame, list[str]]: Design and the arms to skip in depth matching (references).

    Raises:
        StudyError: Too few arms or libraries for the question type.
    """
    sel = select(sheet, q.get("where"), q.get("exclude"))
    if sel.empty:
        raise StudyError(f"question {q['name']}: no sheet rows match where={q.get('where')} exclude={q.get('exclude')}")
    sel = sel.copy()
    skip: list[str] = []
    t = q["type"]
    gb = q.get("groupBy", "BIOSAMPLE")
    if gb not in sheet.columns:
        raise StudyError(f"question {q['name']}: groupBy column {gb!r} not in sheet")
    if t in ("protocols", "reference"):
        if t == "protocols":
            sel = sel[~sel.REFERENCE.map(is_yes)]
        sel["_arm"] = sel.PROTOCOL
        sel["_key"] = replicate_keys(sel, "_arm", gb)
        sel["_grp"] = sel[gb]
        skip = sorted(sel.loc[sel.REFERENCE.map(is_yes), "PROTOCOL"].unique()) if t == "reference" else []
    elif t == "titration":
        f, unit = q.get("factor", "INPUT_NG"), q.get("factorUnit", "ng" if q.get("factor", "INPUT_NG") == "INPUT_NG" else "")
        if f not in sel.columns:
            raise StudyError(f"question {q['name']}: factor column {f!r} not in sheet")
        sel = sel[(sel[f] != "") | (sel.ROLE == "control_library")]
        sel["_arm"] = sel[f].map(lambda v: f"{v}{unit}")
        # arms ordered high -> low so the highest level is A in every pair
        sel["_key"] = replicate_keys(sel, "_arm", gb)
        sel["_grp"] = sel[gb]
    elif t == "condition":
        f = q.get("factor")
        if not f or f not in sel.columns:
            raise StudyError(f"question {q['name']}: 'factor' (condition column) is required and must be in the sheet")
        sel = sel[sel.ROLE != "control_library"]
        levels = sorted(sel[f].unique())
        keep = [p for p, g in sel.groupby("PROTOCOL") if set(g[f]) >= set(levels)]
        sel = sel[sel.PROTOCOL.isin(keep)]
        sel["_arm"] = sel.PROTOCOL
        sel["_key"] = [f"{safe_id(b)}" if len(sel[sel.BIOSAMPLE == b][f].unique()) == 1 else f"{safe_id(b)}_{safe_id(v)}"
                       for b, v in zip(sel.BIOSAMPLE, sel[f])]
        # one library per (protocol, key): the first by REP/LIB_ID
        sel = sel.sort_values(["REP", "LIB_ID"]).drop_duplicates(["_arm", "_key"])
        sel["_grp"] = sel._key
    else:
        raise StudyError(f"question {q['name']}: type {t} has no design")
    n_arms = sel.loc[sel.ROLE != "control_library", "_arm"].nunique()
    if n_arms < (1 if t == "titration" else 2) or sel.empty:
        raise StudyError(f"question {q['name']}: selection gives {n_arms} arm(s) from {len(sel)} libraries; "
                         f"check 'where' {q.get('where')} / 'exclude' {q.get('exclude')}")
    rows = [design_row(r, r._arm, r._key, r._grp) for _, r in sel.iterrows()]
    d = pd.DataFrame(rows, columns=DESIGN_COLS)
    if t == "titration":
        num = pd.to_numeric(d.ARM.str.extract(r"([0-9.]+)")[0], errors="coerce")
        d = d.assign(_n=num).sort_values(["_n", "SAMPLE_KEY"], ascending=[False, True]).drop(columns="_n")
    return d, skip


def canonical_design(sheet: pd.DataFrame) -> pd.DataFrame:
    """Design that ingests every library once (ARM = PROTOCOL, SAMPLE_KEY = LIB_ID).

    Args:
        sheet (pd.DataFrame): Study sheet.

    Returns:
        pd.DataFrame: Canonical ingest design.
    """
    return pd.DataFrame([design_row(r, r.PROTOCOL, safe_id(r.LIB_ID), r.BIOSAMPLE) for _, r in sheet.iterrows()],
                        columns=DESIGN_COLS)


def question_args(q: dict, cfg: dict, design: pd.DataFrame, sheet: pd.DataFrame, skip: list[str]) -> list[str]:
    """Return the ``mbench.py all`` option list for one question.

    Args:
        q (dict): Question config.
        cfg (dict): Study config.
        design (pd.DataFrame): Question design.
        sheet (pd.DataFrame): Study sheet.
        skip (list[str]): Arms excluded from depth matching.

    Returns:
        list[str]: Options (mode, thinning, regions, reference arm, title). Without ``referenceArm`` in the
        question, a ``reference`` question with one reference arm uses it and a ``titration`` uses its highest
        level; ``"referenceArm": false`` compares all pairs.
    """
    args = ["--mode", "protocol", "--title", q.get("title", q["name"])]
    thin = q.get("thinTo", "auto")
    if thin not in (None, False, "none"):
        args += ["--thinTo", str(thin)]
        if skip:
            args += ["--thinSkipArms", ",".join(skip)]
    capture = sheet[sheet.COUNTS_ID.isin(design.COUNTS_ID)].CAPTURE.map(is_yes).any()
    reg = q.get("regions", cfg.get("regions") if capture else None)
    if reg:
        args += ["--regions", str(reg)]
    ref_arm = q.get("referenceArm")
    if ref_arm is None:
        # defaults: the single reference arm (reference questions) or the highest level (titration; the design
        # is sorted high -> low); other types compare all pairs
        if q["type"] == "reference" and len(skip) == 1:
            ref_arm = skip[0]
        elif q["type"] == "titration":
            ref_arm = design.loc[design.ROLE != "control_library", "ARM"].iloc[0]
    if ref_arm:
        args += ["--referenceArm", str(ref_arm)]
    return args


# ----------------------------------------------------------------------------------------------- plan / run
def plan(sheet_path: Path, config_path: Path, study_dir: Path, ref_dir: Path, work_dir: Path) -> dict:
    """Write the canonical design, one design per question and ``study_plan.json``.

    Args:
        sheet_path (Path): Study sheet.
        config_path (Path): Study config.
        study_dir (Path): Output root (``designs/``, ``questions/<name>/``, ``study_plan.json``).
        ref_dir (Path): mbench reference directory.
        work_dir (Path): Shared ingest work directory.

    Returns:
        dict: The plan (also written to ``<study_dir>/study_plan.json``).

    Raises:
        StudyError: Invalid sheet, config or question selection.
    """
    sheet, cfg = load_sheet(sheet_path), load_config(config_path)
    (study_dir / "designs").mkdir(parents=True, exist_ok=True)
    canon = canonical_design(sheet)
    canon_path = study_dir / "designs" / "design.canonical.tsv"
    canon.to_csv(canon_path, sep="\t", index=False)
    out = {"title": cfg.get("title", "Methylation study"), "sheet": str(sheet_path.resolve()),
           "config": str(Path(config_path).resolve()), "refDir": str(ref_dir), "workDir": str(work_dir),
           "canonicalDesign": str(canon_path), "ingestWorkers": int(cfg.get("ingestWorkers", 4)), "questions": []}
    for q in cfg["questions"]:
        qd = study_dir / "questions" / q["name"]
        entry = {"name": q["name"], "type": q["type"], "outDir": str(qd), "description": q.get("description", "")}
        if q["type"] == "windows":
            libs = select(sheet, q.get("libraries") or q.get("where"))
            refs = select(sheet, q.get("references"))
            if libs.empty or refs.empty:
                raise StudyError(f"question {q['name']}: 'libraries' and 'references' must each select rows")
            entry.update({"libraries": dict(zip(libs.LIB_ID, libs.COUNTS_ID)), "references": dict(zip(refs.LIB_ID, refs.COUNTS_ID)),
                          "window": int(q.get("window", 10_000)), "minReads": int(q.get("minReads", 100))})
        else:
            d, skip = build_design(sheet, q)
            dp = study_dir / "designs" / f"design.{q['name']}.tsv"
            d.to_csv(dp, sep="\t", index=False)
            entry.update({"design": str(dp), "args": question_args(q, cfg, d, sheet, skip),
                          "arms": list(dict.fromkeys(d.ARM)), "n_libraries": int(len(d)), "thinSkipArms": skip})
        out["questions"].append(entry)
        LOG.info("study question %s (%s): %s", q["name"], q["type"], entry.get("design", "windows"))
    write_json(study_dir / "study_plan.json", out)
    return out


def question_commands(p: dict, mbench: Path, python: str, run_dir: str | None) -> list[tuple[str, list[str]]]:
    """Return (name, argv) for the ingest and every non-window question of a plan.

    Args:
        p (dict): Plan from :func:`plan`.
        mbench (Path): Path of ``mbench.py``.
        python (str): Interpreter.
        run_dir (str | None): Passed as ``--runDir`` when given.

    Returns:
        list[tuple[str, list[str]]]: Commands in execution order (ingest first).
    """
    rd = ["--runDir", run_dir] if run_dir else []
    cmds = [("ingest", [python, str(mbench), *rd, "ingest", "--design", p["canonicalDesign"], "--refDir", p["refDir"],
                        "--outDir", p["workDir"], "--workers", str(p["ingestWorkers"])])]
    for q in p["questions"]:
        if q["type"] == "windows":
            continue
        cmds.append((q["name"], [python, str(mbench), *rd, "all", "--design", q["design"], "--refDir", p["refDir"],
                                 "--workDir", p["workDir"], "--outDir", q["outDir"], *q["args"]]))
    return cmds


def window_concordance(p: dict, q: dict) -> pd.DataFrame:
    """Window-level concordance of shallow libraries against references (question type ``windows``).

    Read-weighted methylation per fixed autosomal window (sum nM / sum depth); a window counts for a pair when
    both have at least ``minReads`` reads. Writes ``window_concordance.tsv`` and ``window_concordance.png|pdf``.

    Args:
        p (dict): Plan.
        q (dict): Plan entry of the question.

    Returns:
        pd.DataFrame: One row per (library or reference, reference) pair: n_windows, pearson, mean_diff_pp, mae_pp.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out = Path(q["outDir"]); out.mkdir(parents=True, exist_ok=True)
    with np.load(Path(p["refDir"]) / "cpg_index.npz") as z:
        chroms, offsets, pos = [str(c) for c in z["chroms"]], z["offsets"], z["pos"]
    chrom_of = np.repeat(np.arange(len(chroms)), np.diff(offsets))
    autos = np.isin(chrom_of, [i for i, c in enumerate(chroms) if c not in ("chrX", "chrY", "chrM")])
    key, inv = np.unique(chrom_of[autos].astype(np.int64) * 1_000_000 + pos[autos] // q["window"], return_inverse=True)
    agg = {}
    for lab, cid in {**q["references"], **q["libraries"]}.items():
        m, u, _ = load_counts(Path(p["workDir"]) / "counts" / f"{cid}.npz")
        m, d = m.astype(np.int64)[autos], (m.astype(np.int64) + u.astype(np.int64))[autos]
        agg[lab] = (np.bincount(inv, m, len(key)), np.bincount(inv, d, len(key)))
    rows, panels = [], []
    refs = list(q["references"])
    for ref in refs:
        for lab in [x for x in agg if x != ref and not (x in refs and refs.index(x) < refs.index(ref))]:
            (ma, da), (mb, db) = agg[ref], agg[lab]
            ok = (da >= q["minReads"]) & (db >= q["minReads"])
            xa, xb = 100 * ma[ok] / np.maximum(da[ok], 1), 100 * mb[ok] / np.maximum(db[ok], 1)
            r = float(np.corrcoef(xa, xb)[0, 1]) if ok.sum() > 2 else float("nan")
            rows.append({"reference": ref, "library": lab, "is_study_library": lab in q["libraries"], "n_windows": int(ok.sum()),
                         "pearson": r, "mean_diff_pp": float((xb - xa).mean()) if ok.any() else float("nan"),
                         "mae_pp": float(np.abs(xb - xa).mean()) if ok.any() else float("nan")})
            if ref == refs[0] and lab in q["libraries"] and ok.sum() > 2:
                panels.append((lab, xa, xb, r))
    t = pd.DataFrame(rows)
    t.to_csv(out / "window_concordance.tsv", sep="\t", index=False)
    if panels:
        fig, axes = plt.subplots(1, len(panels), figsize=(4.4 * len(panels), 4.2), squeeze=False)
        for ax, (lab, xa, xb, r) in zip(axes[0], panels):
            ax.hexbin(xa, xb, gridsize=60, bins="log", cmap="viridis", extent=(0, 100, 0, 100))
            ax.plot([0, 100], [0, 100], "w--", lw=.8)
            ax.set_title(f"{lab}\nr = {r:.3f}, mean diff {np.mean(xb - xa):+.1f} pp, n = {len(xa):,}", fontsize=9)
            ax.set_xlabel(f"{refs[0]}, % mCpG per {q['window'] // 1000}-kb window", fontsize=8)
            ax.set_ylabel(f"{lab}, %", fontsize=8)
        fig.suptitle(f"{q['name']}: window-level concordance (>= {q['minReads']} reads per window in both)", fontsize=10)
        fig.tight_layout()
        for ext in ("png", "pdf"):
            fig.savefig(out / f"window_concordance.{ext}", dpi=300)
        plt.close(fig)
    return t


def run(p: dict, mbench: Path, python: str, only: list[str] | None, skip_ingest: bool, dry_run: bool,
        run_dir: str | None) -> list[str]:
    """Execute the plan: shared ingest, then every question (``windows`` in-process).

    Args:
        p (dict): Plan.
        mbench (Path): Path of ``mbench.py``.
        python (str): Interpreter for the subprocesses.
        only (list[str] | None): Restrict to these question names.
        skip_ingest (bool): Do not run the ingest step (counts already present).
        dry_run (bool): Only write ``study_commands.sh`` (one line per step, for a batch scheduler).
        run_dir (str | None): ``--runDir`` passed to every mbench call.

    Returns:
        list[str]: Shell lines of the commands (also written to ``<study_dir>/study_commands.sh``).

    Raises:
        subprocess.CalledProcessError: A step failed.
    """
    cmds = question_commands(p, mbench, python, run_dir)
    if only:
        cmds = [c for c in cmds if c[0] in only]
    if skip_ingest:
        cmds = [c for c in cmds if c[0] != "ingest"]
    lines = [shlex.join(argv) for _, argv in cmds]
    study_dir = Path(p["canonicalDesign"]).parent.parent
    (study_dir / "study_commands.sh").write_text("#!/usr/bin/env bash\nset -euo pipefail\n" + "\n".join(lines) + "\n")
    if dry_run:
        return lines
    for name, argv in cmds:
        LOG.info("study step %s: %s", name, shlex.join(argv))
        subprocess.run(argv, check=True)
    for q in p["questions"]:
        if q["type"] == "windows" and (not only or q["name"] in only):
            LOG.info("study step %s (windows)", q["name"])
            window_concordance(p, q)
    return lines


# ----------------------------------------------------------------------------------------------- summarize
def read_tsv(path: Path) -> pd.DataFrame:
    """Read a TSV, returning an empty frame when it is missing or empty.

    Args:
        path (Path): File.

    Returns:
        pd.DataFrame: Table or empty frame.
    """
    try:
        return pd.read_csv(path, sep="\t")
    except (FileNotFoundError, pd.errors.EmptyDataError):
        return pd.DataFrame()


def protocol_matrix(pw: pd.DataFrame, pvr: pd.DataFrame, arms: list[str], title: str, out: Path) -> pd.DataFrame:
    """Draw the arm x arm agreement matrix of one question.

    Lower triangle: % CpGs discordant beyond binomial noise (two-proportion z > 3.29, >= 10x in both); upper:
    Pearson r at >= 10x; diagonal: within-arm replicate r. Values are means over library pairs.

    Args:
        pw (pd.DataFrame): pairwise_concordance.tsv.
        pvr (pd.DataFrame): protocol_vs_replicate.tsv (may be empty).
        arms (list[str]): Arm order.
        title (str): Figure title.
        out (Path): Output stem (``.png``/``.pdf`` added).

    Returns:
        pd.DataFrame: Long table arm_a, arm_b, pearson_ge10x, discordant_pct.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    g = pw.groupby(["arm_a", "arm_b"]).agg(pearson_ge10x=("pearson_ge10x", "mean"),
                                           discordant_pct=("frac_discordant_z3.29_ge10x", lambda s: 100 * s.mean())).reset_index()
    diag = {}
    if not pvr.empty:
        for _, x in pvr[pvr.comparison.str.startswith("within")].iterrows():
            diag[x.arm_a if x.comparison == "within_a" else x.arm_b] = x.pearson
    n = len(arms)
    fig, ax = plt.subplots(figsize=(1.3 * n + 1.8, 1.15 * n + 1.6))
    for i, a in enumerate(arms):
        for j, b in enumerate(arms):
            if i == j:
                v = diag.get(a)
                ax.add_patch(plt.Rectangle((j, i), 1, 1, color="#EEEEEE"))
                ax.text(j + .5, i + .5, f"rep r\n{v:.3f}" if v is not None and np.isfinite(v) else "1 library", ha="center", va="center", fontsize=9)
                continue
            r = g[((g.arm_a == a) & (g.arm_b == b)) | ((g.arm_a == b) & (g.arm_b == a))]
            if r.empty:
                continue
            if i > j:
                v = r.discordant_pct.iloc[0]
                ax.add_patch(plt.Rectangle((j, i), 1, 1, color=plt.get_cmap("OrRd")(min(v / max(g.discordant_pct.max(), 1e-9), 1))))
                ax.text(j + .5, i + .5, f"{v:.2f}%", ha="center", va="center", fontsize=9, color="white" if v > .6 * g.discordant_pct.max() else "black")
            else:
                v = r.pearson_ge10x.iloc[0]
                lo = g.pearson_ge10x.min()
                ax.add_patch(plt.Rectangle((j, i), 1, 1, color=plt.get_cmap("Blues")(0.2 + 0.7 * (v - lo) / max(1 - lo, 1e-9))))
                ax.text(j + .5, i + .5, f"r {v:.3f}", ha="center", va="center", fontsize=9)
    ax.set_xlim(0, n); ax.set_ylim(n, 0)
    ax.set_xticks(np.arange(n) + .5, arms, rotation=30, ha="right", fontsize=8)
    ax.set_yticks(np.arange(n) + .5, arms, fontsize=8)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title(f"{title}\nlower: % CpGs discordant beyond binomial noise; upper: Pearson r (>= 10x)", fontsize=9)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(f"{out}.{ext}", dpi=300)
    plt.close(fig)
    return g


def context_offsets(cm: pd.DataFrame, ref_arm: str, out: Path, title: str) -> pd.DataFrame:
    """Methylation offset of every arm against ``ref_arm`` per genomic context class.

    Args:
        cm (pd.DataFrame): context_metrics.tsv.
        ref_arm (str): Reference arm (a convenience anchor, not a truth claim).
        out (Path): Output stem.
        title (str): Figure title.

    Returns:
        pd.DataFrame: context, class, arm, mean, sd, n, offset_pp, beyond_3sd (offset > 3 x pooled replicate SD).
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    show = {"cgi": ["island", "shore", "shelf", "open_sea"], "gene": ["promoter_1kb", "utr5", "cds", "intron", "intergenic"],
            "ccre": ["PLS", "pELS", "dELS", "CTCF-only", "none"]}
    cm = cm[cm.context.isin(show)].copy(); cm["class"] = cm["class"].astype(str)
    g = cm.groupby(["context", "class", "arm"]).meth_weighted_pct
    s = pd.DataFrame({"mean": g.mean(), "sd": g.std(), "n": g.size()}).reset_index()
    ref = s[s.arm == ref_arm].set_index(["context", "class"])["mean"]
    s["offset_pp"] = [m - ref.get((c, k), np.nan) for c, k, m in zip(s.context, s["class"], s["mean"])]
    sds = s.loc[s.n > 1, "sd"]
    pooled = float(np.sqrt(np.nanmean(np.square(sds)))) if len(sds) else float("nan")
    s["beyond_3sd"] = s.offset_pp.abs() > 3 * pooled if np.isfinite(pooled) else False
    s["pooled_replicate_sd"] = pooled
    arms = list(dict.fromkeys([ref_arm] + sorted(set(s.arm) - {ref_arm})))
    rows = [(c, k) for c in show for k in show[c] if ((s.context == c) & (s["class"] == k)).any()]
    D = np.array([[s[(s.context == c) & (s["class"] == k) & (s.arm == a)].offset_pp.mean() for a in arms] for c, k in rows])
    fig, ax = plt.subplots(figsize=(1.2 * len(arms) + 3, 0.34 * len(rows) + 1.8))
    lim = max(5.0, float(np.nanmax(np.abs(D)))) if np.isfinite(D).any() else 5.0
    im = ax.imshow(D, cmap="RdBu_r", vmin=-lim, vmax=lim, aspect="auto")
    for i in range(D.shape[0]):
        for j in range(D.shape[1]):
            if np.isfinite(D[i, j]):
                ax.text(j, i, f"{D[i, j]:+.1f}", ha="center", va="center", fontsize=7)
    ax.set_xticks(range(len(arms)), arms, rotation=30, ha="right", fontsize=8)
    ax.set_yticks(range(len(rows)), [f"{c}: {k}" for c, k in rows], fontsize=8)
    plt.colorbar(im, ax=ax, shrink=.7, label=f"pp vs {ref_arm}")
    ax.set_title(f"{title}\nmethylation offset vs {ref_arm} (pp); pooled replicate SD {pooled:.2f} pp", fontsize=9)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(f"{out}.{ext}", dpi=300)
    plt.close(fig)
    return s


def titration_summary(entries: list[tuple[str, pd.DataFrame, pd.DataFrame, pd.DataFrame]], out: Path) -> pd.DataFrame:
    """Cross-question input titration figure and table.

    Args:
        entries (list): (question name, sample_arm_metrics, pairwise_concordance, protocol_vs_replicate) per
            titration question.
        out (Path): Output stem.

    Returns:
        pd.DataFrame: question, level, duplication, meth_shift_pp (vs highest level), excess_mae_pp.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = []
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.3))
    num = lambda a: float(re.sub(r"[^0-9.]", "", str(a)) or "nan")
    for k, (name, sm, pw, pvr) in enumerate(entries):
        sm = sm[sm.role != "control_library"].copy(); sm["lvl"] = sm.arm.map(num)
        g = sm.groupby("lvl").agg(dup=("duplication_fraction", "mean"), meth=("cpg_meth_weighted_pct", "mean")).reset_index()
        hi = g.lvl.max(); base = g.loc[g.lvl == hi, "meth"].iloc[0]
        floor = pvr[pvr.comparison == "within_a"].mae.mean() if not pvr.empty else np.nan
        e = pw.assign(lvl=pw.arm_b.map(num)).groupby("lvl").mae_ge10x.mean() if not pw.empty else pd.Series(dtype=float)
        col = f"C{k % 10}"
        axes[0].plot(g.lvl, g.dup, "o-", color=col, label=name)
        axes[2].plot(g.lvl, g.meth - base, "o-", color=col)
        if len(e):
            ref0 = floor if np.isfinite(floor) else e.min()
            axes[1].plot(e.index, 100 * (e.values - ref0), "o-" if np.isfinite(floor) else "o--", color=col)
        for _, r in g.iterrows():
            rows.append({"question": name, "level": r.lvl, "duplication": r.dup, "meth_shift_pp": r.meth - base,
                         "excess_mae_pp": 100 * (e.get(r.lvl, np.nan) - floor) if np.isfinite(floor) else np.nan})
    for ax, yl, tt in zip(axes, ("duplication fraction", "excess MAE vs highest level (pp)", "global methylation shift (pp)"),
                          ("A. library complexity", "B. agreement beyond replicate noise (dashed: no replicates)", "C. global shift vs highest level")):
        ax.set_xscale("log"); ax.set_xlabel("level (log scale)"); ax.set_ylabel(yl); ax.set_title(tt, fontsize=9)
    axes[1].axhline(0, color="grey", lw=.6); axes[2].axhline(0, color="grey", lw=.6); axes[0].legend(fontsize=7)
    fig.suptitle("Titration questions (each depth-matched internally)", fontsize=10)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(f"{out}.{ext}", dpi=300)
    plt.close(fig)
    return pd.DataFrame(rows)


def summarize(p: dict) -> Path:
    """Collect every question's key tables and draw the cross-question figures.

    Writes ``<study_dir>/summary/``: ``digest_*.tsv``, per-question ``<name>_protocol_matrix``,
    ``<name>_context_offsets``, ``titration_summary``, ``conversion_background.tsv`` and ``study_summary.md``
    (a factual skeleton with the key numbers of each question; interpretation is left to the analyst).

    Args:
        p (dict): Plan.

    Returns:
        Path: The summary directory.
    """
    study_dir = Path(p["canonicalDesign"]).parent.parent
    sd = study_dir / "summary"; sd.mkdir(parents=True, exist_ok=True)
    md = [f"# {p['title']}: study summary", "",
          "Generated by `mbench.py study summarize`. Numbers are copied from each question's tables; agreement is "
          "not accuracy. Interpretation belongs below each section.", ""]
    digest = {k: [] for k in ("pairwise", "protocol_vs_replicate", "sample_metrics", "thinning")}
    titr = []
    for q in p["questions"]:
        qd = Path(q["outDir"]); t = qd / "tables"
        md += [f"## {q['name']} ({q['type']})", ""]
        if q.get("description"):
            md += [q["description"], ""]
        if q["type"] == "windows":
            w = read_tsv(qd / "window_concordance.tsv")
            if w.empty:
                md += ["NOT RUN: window_concordance.tsv missing.", ""]; continue
            md += [w.round(3).to_markdown(index=False), "", f"Figure: `{qd / 'window_concordance.png'}`", ""]
            continue
        pw, pvr, sm, th = (read_tsv(t / f) for f in ("pairwise_concordance.tsv", "protocol_vs_replicate.tsv", "sample_arm_metrics.tsv", "thinning.tsv"))
        if pw.empty and sm.empty:
            md += ["NOT RUN: tables missing.", ""]; continue
        for k, d in zip(digest, (pw, pvr, sm, th)):
            if not d.empty:
                digest[k].append(d.assign(question=q["name"]))
        if not th.empty:
            skipped = th["skipped"].astype(bool) if "skipped" in th else pd.Series(False, index=th.index)
            md += [f"Depth-matched to {th.loc[~skipped, 'mean_depth_after'].median():.1f}x mean CpG depth"
                   + (f"; native depth kept for {sorted(set(th.loc[skipped, 'arm']))}" if skipped.any() else "") + ".", ""]
        if not sm.empty:
            cols = [c for c in ("arm", "sample_key", "mean_cpg_depth", "cpg_meth_weighted_pct", "frac_intermediate_0.2_0.8_ge10x",
                                "duplication_fraction", "noncpg_meth_pct") if c in sm]
            md += [sm[sm.role != "control_library"][cols].round(3).to_markdown(index=False), ""]
        if not pvr.empty:
            md += ["Cross-arm vs within-arm replicate agreement (excess = cross minus mean within):", "",
                   pvr.round(4).to_markdown(index=False), ""]
        elif not pw.empty:
            cols = ["arm_a", "arm_b", "sample_key", "n_ge10x", "pearson_ge10x", "mae_ge10x", "mean_diff_ge10x", "frac_discordant_z3.29_ge10x"]
            md += [pw[cols].round(4).to_markdown(index=False), ""]
        if q["type"] in ("protocols", "reference", "condition") and not pw.empty and len(q["arms"]) > 1:
            protocol_matrix(pw, pvr, q["arms"], q["name"], sd / f"{q['name']}_protocol_matrix")
            md += [f"Figure: `{sd / (q['name'] + '_protocol_matrix.png')}`", ""]
        cm = read_tsv(t / "context_metrics.tsv")
        if q["type"] in ("protocols", "reference") and not cm.empty:
            ref = q.get("referenceArm") or p.get("contextReferenceArm")
            if not ref and not pvr.empty:
                w = pvr[pvr.comparison.str.startswith("within")]
                if not w.empty:
                    best = w.sort_values("pearson", ascending=False).iloc[0]
                    ref = best.arm_a if best.comparison == "within_a" else best.arm_b
            ref = ref or q["arms"][0]
            co = context_offsets(cm, ref, sd / f"{q['name']}_context_offsets", q["name"])
            co.round(3).to_csv(sd / f"{q['name']}_context_offsets.tsv", sep="\t", index=False)
            md += [f"Context offsets vs {ref} (tightest replicates when not set): `{sd / (q['name'] + '_context_offsets.png')}`", ""]
        if q["type"] == "titration" and not sm.empty:
            titr.append((q["name"], sm, pw, pvr))
    for k, v in digest.items():
        if v:
            pd.concat(v).to_csv(sd / f"digest_{k}.tsv", sep="\t", index=False)
    if titr:
        titration_summary(titr, sd / "titration_summary").round(4).to_csv(sd / "titration_summary.tsv", sep="\t", index=False)
        md += ["## Titration overview", "", f"Figure: `{sd / 'titration_summary.png'}`; table `titration_summary.tsv`.", ""]
    if digest["sample_metrics"]:
        allm = pd.concat(digest["sample_metrics"])
        if "noncpg_meth_pct" in allm:
            conv = (allm[allm.role != "control_library"].drop_duplicates(["arm", "sample_key", "noncpg_meth_pct"])
                    .groupby("arm").noncpg_meth_pct.describe()[["count", "50%", "min", "max"]].rename(columns={"50%": "median"}))
            conv.round(3).to_csv(sd / "conversion_background.tsv", sep="\t")
            md += ["## Conversion background (non-CpG cytosines read as modified, %)", "", conv.round(3).to_markdown(), "",
                   "Spike-in controls are pipeline-specific and are not read here; add them from the deliveries.", ""]
    (sd / "study_summary.md").write_text("\n".join(md) + "\n")
    LOG.info("study summary: %s", sd / "study_summary.md")
    return sd


def overlap_jaccard(masks: dict[str, np.ndarray]) -> pd.DataFrame:
    """Pairwise Jaccard index of boolean CpG masks (utility for region-set comparisons).

    Args:
        masks (dict[str, np.ndarray]): Name -> boolean mask over the CpG index.

    Returns:
        pd.DataFrame: A, B, shared, jaccard.
    """
    rows = []
    for a, b in combinations(masks, 2):
        inter, uni = int((masks[a] & masks[b]).sum()), int((masks[a] | masks[b]).sum())
        rows.append({"A": a, "B": b, "shared": inter, "jaccard": inter / uni if uni else float("nan")})
    return pd.DataFrame(rows)


def main_study(a) -> None:
    """CLI handler for ``mbench.py study {plan,run,summarize}``.

    Args:
        a (argparse.Namespace): Parsed arguments.

    Returns:
        None.

    Raises:
        StudyError: Invalid inputs (mapped to exit status 2 by ``mbench.py``).
    """
    study_dir = Path(a.studyDir).resolve()
    if a.studyCmd == "plan":
        plan(Path(a.sheet), Path(a.config), study_dir, Path(a.refDir).resolve(), Path(a.workDir).resolve())
        return
    pf = study_dir / "study_plan.json"
    if not pf.exists():
        raise StudyError(f"{pf} not found: run 'study plan' first")
    p = json.loads(pf.read_text())
    if a.studyCmd == "run":
        lines = run(p, Path(__file__).resolve().parent / "mbench.py", sys.executable,
                    [x for x in (a.only or "").split(",") if x] or None, a.skipIngest, a.dryRun, a.runDir)
        if a.dryRun:
            print("\n".join(lines))
    elif a.studyCmd == "summarize":
        summarize(p)
