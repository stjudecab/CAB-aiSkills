# Changelog

## 2026-12-14 — 0.2.0

- Ported to CAB-aiSkills (renamed from `igenomes-reference-std`); license CC BY-NC-SA 4.0, `metadata.author` added.
- Downloads are now gated: new `scripts/igenomes_fetch.py` (replaces `igenomes_fetch.sh`) runs a dry run by default
  (HEAD probe, free-space check, plan) and downloads only with `--confirmDownload`; resumes interrupted `.part` files via
  HTTP Range, checks size against Content-Length, extracts with Python `tarfile` after rejecting absolute, `..`, and
  out-of-tree link members, and removes only its own archive. No `wget`/`tar` dependency (stdlib only).
- Audit trail for fetch runs: `logs/igenomes_fetch.log`, `logs/commands.log`, `agent_request.txt`, `agent_workflow.md`,
  `run_metadata.json` (new `scripts/run_logging.py`).
- `igenomes_url.py`: AWS iGenomes support (`--mirror aws`, `--awsPath`, anonymous `aws s3 cp|sync` command), `--json`
  output, human-readable sizes, copyright header, function names in camelCase; existing flags unchanged.
- Catalog refreshed: all 20 entries HEAD-probed on 2026-12-14 on both mirrors; added `archive_size` and `aws_mirror`
  columns (galGal5 is not on AWS); notes rewritten without internal references.
- Removed references to private skills, site runtime docs, and the forge provenance file; added README, citations,
  evaluation prompts, and an offline pytest suite.

## 2026-09-18 — 0.1.0

- Initial standalone skill: catalog, URL builder with HEAD probe, wget/tar fetch wrapper.
