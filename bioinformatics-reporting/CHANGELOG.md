# Changelog

## 1.0.1 (2026-12-14)

- `skill_env.py` detects the active venv by `sys.prefix` and re-executes the unresolved venv interpreter; comparing resolved interpreter paths matched the host Python (a venv's `bin/python` is a symlink to it) and skipped activating the venv.

## 1.0.0

- Initial release.
