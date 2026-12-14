# Forge Provenance

This reference records why the generated workflow was proposed (skill-forge, versions 0.1.0-0.3.0,
before the CAB-aiSkills port). It is not proof that every documented scenario has been observed.
The evidence files it names (session notes, gallery notes, user decisions) were the author's working
notes from drawing two real Nextflow pipelines and are not shipped; the bundled examples are
anonymised versions of those two maps.

## Decision

- Operation: `update`
- Skill version: `0.3.0`
- Packaging: `std`
- Coverage decision: `novel`
- License/copy decision: All bundled scripts, tests and examples were written for this skill and approved for copying. nf-metro (MIT) is installed from PyPI and not vendored.

## Evidence

- **ev-obs-001** — `observed`, high confidence; session-notes.md / ev-obs-001: A raw Nextflow DAG converted by nf-metro is one section and one line with about 130 edges and truncated labels; unreadable without stage grouping.
- **ev-obs-002** — `observed`, high confidence; session-notes.md / ev-obs-002: Pipeline preview needs its required input parameter and Java 17+; run from a scratch directory.
- **ev-obs-003** — `observed`, high confidence; session-notes.md / ev-obs-003: Automatic layout aborts or draws spirals when one station forks into several lines; spread modes and line order did not help.
- **ev-obs-004** — `observed`, high confidence; session-notes.md / ev-obs-004: nf-metro ignores chained edges; every edge needs -->|line| and may list several lines.
- **ev-obs-005** — `observed`, high confidence; session-notes.md / ev-obs-005: Dropped cross-section edges leave disconnected island sections that still render; a spec-level connectivity check catches it.
- **ev-obs-006** — `observed`, high confidence; session-notes.md / ev-obs-006: One entry side per section in auto layout; direction hints go inside the subgraph; same-row backward flow needs direction RL.
- **ev-obs-007** — `observed`, high confidence; session-notes.md / ev-obs-007: Grid pinning with derived entry/exit hints plus a placement sweep found zero-warning layouts; three columns only gave all-broken results.
- **ev-obs-008** — `observed`, high confidence; session-notes.md / ev-obs-008: One- to two-word labels shrank the best clean aspect ratio from at least 3.85:1 to 2.66-3.17:1.
- **ev-obs-009** — `observed`, high confidence; session-notes.md / ev-obs-009: Splitting preparation from the final joining section removed lines running through unrelated stations.
- **ev-obs-010** — `observed`, high confidence; session-notes.md / ev-obs-010: Guard warnings must be summed including (+N more); the visibly broken marker and aborts must be reported.
- **ev-obs-011** — `documented`, high confidence; session-notes.md / ev-obs-011: nf-metro 2.1.0 is MIT licensed, needs Python >= 3.11 and exports PNG through resvg-py.
- **ev-obs-012** — `observed`, high confidence; session-notes.md / ev-obs-012: Light mode with font and stroke scale 1.3 gave slide-readable SVG, PNG and interactive HTML.
- **ev-obs-013** — `observed`, medium confidence; session-notes.md / ev-obs-013: A hand-placed SVG worked when nf-metro could not route the topology, but is no longer an nf-metro map.
- **ev-doc-001** — `documented`, high confidence; gallery-patterns.md / ev-doc-001: Gallery edges list every line that uses them.
- **ev-doc-002** — `documented`, high confidence; gallery-patterns.md / ev-doc-002: Sections are pinned with %%metro grid and may share a cell by comma-joining ids.
- **ev-doc-003** — `documented`, high confidence; gallery-patterns.md / ev-doc-003: entry/exit hints name sides and lines; several sides are accepted for pinned sections.
- **ev-doc-004** — `documented`, high confidence; gallery-patterns.md / ev-doc-004: direction RL or TB inside a subgraph reverses or turns a section.
- **ev-doc-005** — `documented`, high confidence; gallery-patterns.md / ev-doc-005: Empty stations act as fork, join and terminus anchors.
- **ev-code-001** — `inspected_code`, high confidence; nfm scripts / nfm_build.py, nfm_render.py, nfm_sweep.py: Bundled scripts validate a JSON diagram spec, build hinted .mmd, render with warning capture, and sweep placements; verified in a clean venv with 13 unit tests.
- **ev-obs-014** — `observed`, high confidence; peakqc-run-notes.md / ev-obs-014: A six-line, eight-section spec aborted automatic layout, and a 5,121-placement sweep left 8 usable and none free of warnings.
- **ev-obs-015** — `observed`, high confidence; peakqc-run-notes.md / ev-obs-015: More than half of the sweep failures were same-row-backward placements; a fork into a neighbouring section failed with convergence errors even with an anchor.
- **ev-obs-016** — `observed`, high confidence; peakqc-run-notes.md / ev-obs-016: The best-by-warnings layout was visually poor; pinning a full trunk row left none usable; bundles leaving one section toward several sections ran collinear.
- **ev-obs-017** — `observed`, high confidence; peakqc-run-notes.md / ev-obs-017: One section with a shared anchor and one rail per parallel analysis gave 69 usable layouts of 1,240.
- **ev-obs-018** — `observed`, high confidence; peakqc-run-notes.md / ev-obs-018: Viewing the shortlist and pinning only the first three trunk sections found a 2:1 layout with a loop back to delivery; no zero-warning layout existed.
- **ev-obs-019** — `observed`, high confidence; peakqc-run-notes.md / ev-obs-019: The run recorder rejects version commands absent from the recorded command and inputs not declared with --consumes.
- **ev-obs-020** — `observed`, high confidence; peakqc-run-notes.md / ev-obs-020: Skipping same-row-backward placements before rendering removed 341 of 1,200 placements; an outcome-category summary made the failure mode obvious.
- **ev-user-001** — `user_confirmed`, high confidence; user-decisions.md / ev-user-001: Stages are grouped by hand from main.nf and modules; no spec scaffolder wanted.
- **ev-user-002** — `user_confirmed`, high confidence; user-decisions.md / ev-user-002: No fallback-SVG script; deliver pipeline-specific redraw material alongside the results.
- **ev-user-003** — `user_confirmed`, high confidence; user-decisions.md / ev-user-003: A detour-length ranking score is untested and deferred; previews remain the check.

## Assumptions

- The pipeline can be drawn as stages with one or a few parallel lines; a DAG with hundreds of ungrouped processes needs manual stage grouping first.
- nf-metro 2.1.0 hint and routing behavior; newer versions may change which placements render cleanly.
- The restructure advice comes from two pipelines; a pipeline with a very different shape may need other simplifications.

## Proposed steps awaiting approval

None.

## Unresolved questions

None.

## Existing skill coverage

- Nextflow run/development skills cover running and writing pipelines but not drawing their structure.
- Data-plotting skills cover result figures, not pipeline schematics or nf-metro.
