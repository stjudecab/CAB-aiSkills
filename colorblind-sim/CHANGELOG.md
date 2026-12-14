# Changelog

## 0.1.1 (2026-12-14)

- `ensure_env.sh --print-python` / `--print-prefix` now print only the path on stdout on the first build (pip output goes to stderr).
- `ensure_env.sh` picks the first host interpreter that is Python 3.10+ and fails clearly when none is found, instead of building the venv with an older `python3`.
- `run_colorblind_sim.py` works when launched with an old host Python (for example 3.6): it is now a thin entry point that re-executes into the skill venv before loading the implementation, which moved to `scripts/colorblind_sim_cli.py`.
- `skill_env.py` is Python 3.6-compatible and detects the active venv by `sys.prefix`; comparing resolved interpreter paths matched the host Python, because a venv's `bin/python` is a symlink to it, and skipped the re-exec.

## 0.1.0

- Initial release.
