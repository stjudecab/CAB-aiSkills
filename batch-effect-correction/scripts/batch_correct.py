#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: batch_correct.py
# Description:
# ComBat / ComBat-Seq batch correction of a feature x sample matrix (Python ports).
#########################################################################
"""Batch-correct a feature x sample numeric matrix with ComBat (Python backends).

Backends, in order of preference:

1. InMoose (``inmoose.pycombat``): ``pycombat_norm`` for ComBat on continuous,
   log-scale data and ``pycombat_seq`` for ComBat-Seq on raw counts.
2. pyComBat (``combat.pycombat``, PyPI ``combat``): ComBat only; the original
   stand-alone port, kept as a fallback when InMoose is not installed.

Both are ports of the empirical Bayes framework of Johnson et al. (2007) and
Zhang et al. (2020); for publication-critical parity with Bioconductor use
``batch_correct.R``. Matrices are features (rows) x samples (columns).

Logs go to stderr and to ``<outputDir>/logs/batch_correct.log`` (``outputDir``
defaults to the parent directory of ``--output``). ``run_metadata.json`` is
written by ``scripts/record_run.py finalize`` for the whole run.
"""


import argparse
import logging
import os
import shlex
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

LOGGER = logging.getLogger("batch_correct")
SKILL_NAME = "batch-effect-correction"


def configureLogging(logFile: Path) -> None:
    """Send log records to stderr and to a plain-text log file.

    Args:
        logFile (Path): Log path, normally ``<runDir>/logs/batch_correct.log``.

    Returns:
        None.
    """
    root = logging.getLogger()
    for handler in root.handlers[:]:
        root.removeHandler(handler)
    logFile.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(
        "###\t[%(asctime)s] %(filename)s:%(lineno)d: %(funcName)s %(levelname)s: %(message)s"
    )
    for handler in (logging.StreamHandler(sys.stderr), logging.FileHandler(logFile, encoding="utf-8")):
        handler.setFormatter(formatter)
        root.addHandler(handler)
    root.setLevel(logging.INFO)


def collectToolVersions() -> Dict[str, str]:
    """Return resolved versions of Python and the importable numeric backends.

    Returns:
        dict[str, str]: Package name to version string (``"absent"`` when not importable).
    """
    versions = {"python": sys.version.split()[0], "script": Path(__file__).resolve().as_posix()}
    for module in ("pandas", "numpy", "patsy", "inmoose", "combat"):
        try:
            imported = __import__(module)
            versions[module] = str(getattr(imported, "__version__", "unknown"))
        except ImportError:
            versions[module] = "absent"
    return versions


def assertFinite(frame, label: str, stage: str) -> None:
    """Fail fast when a matrix contains NaN or infinite values.

    Args:
        frame (pandas.DataFrame): Numeric matrix [features, samples].
        label (str): Artifact name used in the error message.
        stage (str): Processing stage where the check runs.

    Raises:
        ValueError: If any value is NaN or +/-Inf.
    """
    import numpy as np

    bad = ~np.isfinite(frame.to_numpy(dtype=float))
    if bad.any():
        rows, cols = np.where(bad)
        example = f"{frame.index[rows[0]]!r} x {frame.columns[cols[0]]!r}"
        raise ValueError(
            f"{label} contains {int(bad.sum())} non-finite value(s) at stage '{stage}' "
            f"(first at {example}). Check the input for empty cells, NA strings, or "
            "log of zero; ComBat cannot be fitted on non-finite data."
        )


def loadMatrix(path: Path, idColumn: int, sep: str):
    """Read a feature x sample matrix.

    Args:
        path (Path): Delimited text file; one feature ID column plus sample columns.
        idColumn (int): 1-based feature ID column; 0 means the first column.
        sep (str): Field separator.

    Returns:
        tuple[pandas.DataFrame, str]: Numeric matrix [features, samples] and the
        original feature ID header.

    Raises:
        ValueError: If the file has fewer than two columns, the ID column is out of
            range, or values are non-numeric / non-finite.
    """
    import pandas as pd

    raw = pd.read_csv(path, sep=sep, header=0)
    if raw.shape[1] < 2:
        raise ValueError(f"Matrix needs one feature ID column and at least one sample column: {path}")
    if idColumn == 0:
        featureLabel = raw.columns[0]
    else:
        if idColumn < 1 or idColumn > len(raw.columns):
            raise ValueError(f"--id-column {idColumn} is out of range for {path} ({len(raw.columns)} columns)")
        featureLabel = raw.columns[idColumn - 1]
    mat = raw.set_index(featureLabel)
    coerced = mat.apply(pd.to_numeric, errors="coerce")
    if coerced.isna().any().any():
        badCols = [str(c) for c in coerced.columns[coerced.isna().any()]]
        raise ValueError(
            f"Matrix {path} has non-numeric or empty cells in sample column(s): {', '.join(badCols[:5])}. "
            "Remove annotation columns or fill missing values before correction."
        )
    assertFinite(coerced, "input matrix", "load")
    return coerced, str(featureLabel)


def loadMetadata(
    path: Path,
    sampleCol: str,
    batchCol: str,
    groupCol: Optional[str],
    contrastCol: Optional[str],
    designFormat: str,
    sep: str,
):
    """Read sample metadata in the standard or positional four-column layout.

    Args:
        path (Path): Metadata table.
        sampleCol (str): Sample ID column (standard layout).
        batchCol (str): Batch column (standard layout).
        groupCol (Optional[str]): Biological group column to preserve.
        contrastCol (Optional[str]): Contrast column for per-contrast correction.
        designFormat (str): ``standard`` or ``diffpeak`` (positional contrast,
            batch, group, sample).
        sep (str): Field separator.

    Returns:
        pandas.DataFrame: Metadata with the expected column names.

    Raises:
        ValueError: If required columns are missing.
    """
    import pandas as pd

    meta = pd.read_csv(path, sep=sep, dtype=str)
    if designFormat == "diffpeak":
        if meta.shape[1] < 4:
            raise ValueError(
                f"--design-format diffpeak needs 4 columns in order contrast, batch, group, sample; "
                f"{path} has {meta.shape[1]}."
            )
        meta = meta.rename(columns=dict(zip(meta.columns[:4], ["contrast", "batch", "group", "sample"])))
        return meta
    for col in (sampleCol, batchCol):
        if col not in meta.columns:
            raise ValueError(f"Metadata {path} is missing required column {col!r}; found {list(meta.columns)}")
    return meta


def alignMetadata(meta, sampleCol: str, samples: List[str]):
    """Return metadata rows ordered like the matrix sample columns.

    Args:
        meta (pandas.DataFrame): Metadata table.
        sampleCol (str): Sample ID column.
        samples (list[str]): Matrix sample names to keep, in matrix order.

    Returns:
        pandas.DataFrame: Metadata indexed by sample, ordered as *samples*.
    """
    sub = meta[meta[sampleCol].isin(samples)].drop_duplicates(subset=[sampleCol])
    return sub.set_index(sampleCol).loc[samples]


def importCombatNorm() -> Tuple[str, Callable]:
    """Return the preferred Python ComBat implementation.

    Returns:
        tuple[str, Callable]: Engine label and function.

    Raises:
        ImportError: If neither InMoose nor pyComBat is installed.
    """
    try:
        from inmoose.pycombat import pycombat_norm

        return "inmoose_norm", pycombat_norm
    except ImportError:
        pass
    try:
        from combat.pycombat import pycombat

        return "pycombat", pycombat
    except ImportError:
        pass
    raise ImportError(
        "No Python ComBat implementation found. Run `bash scripts/ensure_env.sh` "
        "(installs InMoose) or `pip install inmoose`; or use scripts/batch_correct.R."
    )


def importCombatSeq() -> Callable:
    """Return InMoose ``pycombat_seq``.

    Returns:
        Callable: ComBat-Seq implementation.

    Raises:
        ImportError: If InMoose is not installed.
    """
    try:
        from inmoose.pycombat import pycombat_seq
    except ImportError as exc:
        raise ImportError(
            "ComBat-Seq in Python requires InMoose (`bash scripts/ensure_env.sh` or `pip install inmoose`)."
        ) from exc
    return pycombat_seq


def correctCombatNorm(mat, batch, group, parPrior: bool):
    """Run ComBat on a continuous (log-scale) matrix.

    Args:
        mat (pandas.DataFrame): Log-scale matrix [features, samples].
        batch (pandas.Series): Batch label per sample.
        group (Optional[pandas.Series]): Biological group to protect via the design matrix.
        parPrior (bool): Use parametric empirical Bayes priors.

    Returns:
        pandas.DataFrame: Corrected matrix with the same index and columns.
    """
    import pandas as pd

    engine, fn = importCombatNorm()
    LOGGER.info("ComBat engine: %s", engine)
    batchList = batch.astype(str).tolist()
    if engine == "pycombat":
        mod = list(group.astype(str)) if group is not None else []
        out = fn(mat, batchList, mod=mod, par_prior=parPrior)
        return out if isinstance(out, pd.DataFrame) else pd.DataFrame(out, index=mat.index, columns=mat.columns)
    covarMod = None
    if group is not None:
        import patsy

        # Design matrix with intercept + group indicators; ComBat keeps this signal.
        cov = pd.DataFrame({"group": group.astype(str).values})
        covarMod = patsy.dmatrix("~ group", cov, return_type="dataframe").values
    arr = fn(mat.values, batchList, covar_mod=covarMod, par_prior=parPrior)
    return pd.DataFrame(arr, index=mat.index, columns=mat.columns)


def correctCombatSeq(mat, batch, group, fullMod: bool):
    """Run ComBat-Seq (negative binomial) on raw integer counts.

    Args:
        mat (pandas.DataFrame): Raw counts [features, samples].
        batch (pandas.Series): Batch label per sample.
        group (Optional[pandas.Series]): Biological group.
        fullMod (bool): Include group in the full model (unsafe when batch and
            group are confounded).

    Returns:
        pandas.DataFrame: Adjusted integer counts.

    Raises:
        ValueError: If counts are fractional or negative.
    """
    import numpy as np
    import pandas as pd

    fn = importCombatSeq()
    LOGGER.info("ComBat-Seq engine: inmoose_seq (full_mod=%s)", fullMod)
    if not np.allclose(mat.values, np.round(mat.values)) or (mat.values < 0).any():
        raise ValueError("combat_seq needs raw non-negative integer counts; the matrix has fractional or negative values.")
    # InMoose >=0.8 takes covariates via covar_mod (no group/full_mod arguments).
    # Mirror sva::ComBat_seq: group enters the model only for the full model, and
    # only when it has >=2 levels; otherwise the model is intercept + batch.
    covarMod = None
    if fullMod and group is not None and group.nunique() > 1:
        covarMod = group.astype(str).tolist()
    arr = fn(mat.values.astype(int), batch.astype(str).tolist(), covar_mod=covarMod)
    return pd.DataFrame(arr, index=mat.index, columns=mat.columns)


def processSubset(mat, meta, args: argparse.Namespace):
    """Correct the samples listed in *meta* and return the updated full matrix.

    Args:
        mat (pandas.DataFrame): Full matrix [features, samples].
        meta (pandas.DataFrame): Metadata rows for this subset (one contrast or all).
        args (argparse.Namespace): Parsed CLI options.

    Returns:
        pandas.DataFrame: Copy of *mat* with the subset columns replaced.

    Raises:
        ValueError: If fewer than two samples or two batch levels overlap the matrix.
    """
    import numpy as np

    samples = [s for s in mat.columns if s in set(meta[args.sample_col].astype(str))]
    if len(samples) < 2:
        raise ValueError(
            f"Need >=2 matrix samples listed in metadata column {args.sample_col!r}; found {len(samples)}. "
            "Check that matrix headers match metadata sample IDs exactly."
        )
    subMeta = alignMetadata(meta.astype({args.sample_col: str}), args.sample_col, samples)
    batch = subMeta[args.batch_col]
    if batch.nunique() < 2:
        raise ValueError(f"Need >=2 batch levels among selected samples; found {sorted(batch.unique())}.")
    group = subMeta[args.group_col] if (args.group_col and args.group_col in subMeta.columns) else None
    if group is not None and (group.groupby(batch).nunique() == 1).all() and group.nunique() == batch.nunique():
        LOGGER.warning(
            "Batch and group look fully confounded (%s); correction may remove biology. "
            "See references/method-selection.md.",
            dict(zip(batch, group)),
        )

    work = mat[samples].copy()
    if args.method == "combat_seq":
        if args.data_scale == "log":
            LOGGER.warning("combat_seq expects raw counts; using matrix values as-is.")
        out = correctCombatSeq(work, batch, group, fullMod=args.full_mod)
    else:
        if args.data_scale == "counts":
            # ComBat assumes approximately Gaussian features: model counts on log2(x+1).
            work = np.log2(work + 1.0)
        out = correctCombatNorm(work, batch, group, parPrior=args.par_prior)
        if args.data_scale == "counts" and args.round_counts:
            out = np.round(2.0**out - 1.0).clip(lower=0)
    assertFinite(out, "corrected matrix", "batch correction")
    result = mat.copy()
    result[samples] = out
    return result


def buildParser() -> argparse.ArgumentParser:
    """Build the command-line parser.

    Returns:
        argparse.ArgumentParser: Configured parser.
    """
    parser = argparse.ArgumentParser(description="ComBat / ComBat-Seq batch correction (Python backends: InMoose, pyComBat).")
    parser.add_argument("-i", "--input", type=Path, required=True, help="Feature x sample TSV (first column = feature IDs).")
    parser.add_argument("-o", "--output", type=Path, required=True, help="Corrected matrix output path.")
    parser.add_argument("-m", "--metadata", type=Path, required=True, help="Sample metadata TSV.")
    parser.add_argument("--method", choices=["combat", "combat_seq"], default="combat", help="combat: ComBat on log-scale data; combat_seq: ComBat-Seq on raw counts (InMoose). [combat]")
    parser.add_argument("--data-scale", choices=["log", "counts"], default="log", help="log: matrix already log-scale; counts: log2(x+1) before ComBat (ignored for combat_seq). [log]")
    parser.add_argument("--design-format", choices=["standard", "diffpeak"], default="standard", help="standard: named columns; diffpeak: positional contrast,batch,group,sample. [standard]")
    parser.add_argument("--sample-col", default="sample", help="Sample ID column. [sample]")
    parser.add_argument("--batch-col", default="batch", help="Batch column. [batch]")
    parser.add_argument("--group-col", default="group", help="Biological group to preserve, if the column exists. [group]")
    parser.add_argument("--contrast-col", default="contrast", help="If present with >1 level, correct each contrast subset separately. [contrast]")
    parser.add_argument("--id-column", type=int, default=0, help="1-based feature ID column; 0 = first column. [0]")
    parser.add_argument("--sep", default="\t", help="Field separator for input and output. [tab]")
    parser.add_argument("--par-prior", action=argparse.BooleanOptionalAction, default=True, help="Parametric empirical Bayes priors (ComBat). [on]")
    parser.add_argument("--full-mod", action="store_true", help="ComBat-Seq full model (equivalent to R combatSeq_full). Avoid when batch and group are confounded.")
    parser.add_argument("--round-counts", action=argparse.BooleanOptionalAction, default=True, help="With --data-scale counts, back-transform and round to non-negative integers. [on]")
    repro = parser.add_argument_group("reproducibility")
    repro.add_argument("--outputDir", type=Path, default=None, help="Run directory receiving logs/batch_correct.log. Default: parent of --output.")
    return parser


def main() -> int:
    """Run the CLI.

    Returns:
        int: Process exit code (0 on success, 1 on handled errors).
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from skill_env import bootstrap

    bootstrap()
    args = buildParser().parse_args()
    outputDir = (args.outputDir or args.output.resolve().parent).resolve()
    configureLogging(outputDir / "logs" / "batch_correct.log")
    LOGGER.info("Command: %s", " ".join(shlex.quote(a) for a in [sys.executable, *sys.argv]))
    LOGGER.info("Working directory: %s", os.getcwd())
    LOGGER.info("Tool versions: %s", collectToolVersions())

    if args.design_format == "diffpeak":
        args.sample_col, args.batch_col, args.group_col, args.contrast_col = "sample", "batch", "group", "contrast"
    if args.full_mod and args.method != "combat_seq":
        LOGGER.warning("--full-mod applies only to combat_seq; ignored for combat.")

    try:
        mat, featureLabel = loadMatrix(args.input, args.id_column, args.sep)
        meta = loadMetadata(args.metadata, args.sample_col, args.batch_col, args.group_col, args.contrast_col, args.design_format, args.sep)
        LOGGER.info("Matrix: %d features x %d samples; metadata rows: %d", mat.shape[0], mat.shape[1], len(meta))
        if args.contrast_col in meta.columns and meta[args.contrast_col].nunique() > 1:
            outMat = mat.copy()
            for contrast in meta[args.contrast_col].dropna().unique():
                LOGGER.info("Processing contrast: %s", contrast)
                outMat = processSubset(outMat, meta[meta[args.contrast_col] == contrast], args)
        else:
            outMat = processSubset(mat, meta, args)
    except (ValueError, ImportError, KeyError) as exc:
        LOGGER.error("%s", exc)
        return 1

    if args.method == "combat_seq" or (args.data_scale == "counts" and args.round_counts):
        outMat = outMat.round().astype("int64")  # count outputs stay integer-valued on disk
    outDf = outMat.reset_index()
    outDf = outDf.rename(columns={outDf.columns[0]: featureLabel})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    outDf.to_csv(args.output, sep=args.sep, index=False)
    LOGGER.info("Wrote batch-corrected matrix (%d x %d) to %s", outMat.shape[0], outMat.shape[1], args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
