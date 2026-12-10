# FOLIO-to-OpenGloss Mapping (R8) — Status

STATE: OpenGloss table publication verified locally. QA Release B awaits keys.

Last updated: 2026-12-10

## OpenGloss table publication

The shared writer stages each mapping, senses, or gaps table beside its
destination and replaces it after serialization and close. A row iterator
failure preserves the previous bytes and removes the temporary file. The
successful retry verifies the exact UTF-8 header, TSV column order, literal
quotes, cleaned fields, and LF endings. All 90 builder tests and all 393
repository tests passed with PyArrow. The annotation census matched the
assigned base `2f4e8f8` with 199 failures and 68 review findings.

See the [lightweight plan](docs/plans/2026-12-10-0313-fix-folio-opengloss-table-atomic-publication-plan.md).

## Duplicate mapping pairs in scoring

The scorer rejects repeated subject/object pairs before computing metrics
and reports the repeated pair and its one-based data row. The CLI exits 1
with the diagnostic on stderr and empty stdout. All eight focused tests
passed after four regressions reproduced on the original scorer. The
JSON score for all 23,885 checked-in mappings matches the original output
byte for byte. See the
[lightweight plan](docs/plans/2026-12-10-0155-fix-folio-opengloss-score-unique-pairs-plan.md).

The full offline suite passed all 392 tests with cached PyArrow. The
ontology annotation census reported the same 199 errors and 68 review
findings as branch base `731c036`.

## Pinned Parquet cache recovery

On a FOLIO-only rebuild, the heartbeat verifies each cached file against its
pin. It downloads missing or corrupt files to temporary siblings and publishes
them with an atomic replacement after SHA-256 verification. Valid cache files
are reused, and failed downloads are cleaned up.

All 28 offline heartbeat tests pass, including interruption and recovery,
wrong-digest cleanup, reuse of a valid sibling, and replacement of an older
corrupt entry. The full suite passed 386 tests with two PyArrow skips. The
ontology annotation census found the same 199 errors and 68 review findings as
base `53efb3bc2`. See the [lightweight plan](docs/plans/2026-12-10-0056-fix-folio-heartbeat-verified-parquet-cache-publication-plan.md).

## Sense-table integrity

The exporter validates the sidecar header and rows before building the graph. The function and CLI reject invalid input with a line number and preserve any prior output.

All 50 focused tests and 379 full-suite tests passed. Fixture Turtle (94 triples) and checked-in mapping Turtle (225,406 triples) matched base `4cb1930` byte for byte. The ontology-annotation gate reported identical findings on base and candidate (199 failures and 68 review findings). See the [lightweight plan](docs/plans/2026-12-10-2238-fix-folio-opengloss-sense-table-integrity-plan.md).

## YAML header validation

On 2026-12-10, GitHub `main` and the assigned base `4cb1930` still used PyYAML's last-value-wins behavior for duplicate keys. The shared SSSOM reader now rejects repeated explicit keys while retaining safe YAML loading and merge precedence. [Implementation plan](docs/plans/2026-12-10-0420-fix-sssom-duplicate-yaml-header-keys-plan.md)

The three malformed fixtures now produce parse findings with exit status 1. The focused suite passed 44 tests, and the full offline suite passed 373. The committed mapping validates at 23,885 rows and exports 225,406 Turtle triples. The documented ontology annotation census reports the same 199 errors on the base and patched trees.

The changes are ready for orchestrator review on the local branch. The legacy Markdown scanner associates this state and its open action with `folio`. The current ledger dashboard no longer imports these Markdown files.

## What exists

The mapping set lives in `mappings/opengloss/`, beside `FOLIO.owl`, which this work never edits.

- **Mapping set:** `folio-opengloss.sssom.tsv`, an SSSOM TSV of 23,885 links over 5,192 senses (set 0.2.0). It links FOLIO classes to OpenGloss v2.4
  noun senses (revision `c64e480`), one SKOS mapping per row (exact, close, broad, related). The YAML
  header records the justification, confidence, tool, date, and both source versions.
- **Sidecars:** `senses.tsv` lists the linked senses. `gaps.tsv` lists FOLIO classes whose label is an
  OpenGloss headword but that got no link (a report for the OpenGloss maintainer).
- **Tooling:** under `scripts/`: builder, independent validator, OWL/SKOS/OntoLex exporter (output
  gitignored, about 22 MB), and gold-set scorer.
- **Heartbeat:** a weekly workflow regenerates the set when OpenGloss or `FOLIO.owl` changes. It writes
  a receipt and either merges or escalates.
- **Plan:** `docs/plans/2026-11-08-1830-feat-opengloss-mapping-module-plan.md`.

## Evidence

- **Determinism:** two builds from the same inputs are byte-identical.
- **Validation:** the validator passes against `FOLIO.owl`. Every subject exists and none is deprecated.
- **Quality:** 222 pairs, AI-judged with no human audit. Set 0.2.0 keys the domain prior to the FOLIO
  branch (plan `docs/plans/2026-11-08-2000-feat-opengloss-branch-aware-prior-plan.md`).
  - **Coverage:** 12,039 classes are now linked, up from 9,770.
  - **Recall:** recall of judged-correct pairs rose from 0.73 to 0.89.
  - **Precision:** estimated at 0.78 overall; the added links score 0.73.
  - **Keep rule:** passed on every condition.
- **Tests:** the suite runs offline without pyarrow, as CI does.
- **Review:** the code review returned "Ready with fixes" (one P1, eight P2). Its fixes were applied
  before merge in PR #16 (merge commit `4591b7e`).
- **Consumer:** folio-resolve pinned `4591b7e` and parsed the real file cleanly.

## Decisions (best practice, recorded)

- **Sense namespace:** sense IRIs use a provisional RFC 4151 tag URI
  (`tag:folio.openlegalstandard.org,2026:opengloss/sense/`) until OpenGloss publishes a namespace.
  Consumers read it from `curie_map`.
- **WordNet exclusion:** rows OpenGloss imports from Princeton WordNet are excluded, so the module quotes
  only CC BY 4.0 text.
- **Merge gate:** the heartbeat merges its own pull request when its in-job test run passes. `main` has
  no branch protection, and pull requests opened with the workflow token start no other workflows.

## Constraints and residual risks

- **Lexical method:** a `closeMatch` usually points at a sound sense, but its predicate is often not
  the best fit.
- **Heartbeat merge leg unexercised:** on 2026-11-08 a `workflow_dispatch` canary on `main` (run
  42516764717) queried Hugging Face, compared the `FOLIO.owl` hash, and reported "up to date". The
  pull-request-and-merge leg runs only when an upstream moves, so its first live run will be the
  first real upgrade.
- **Sameas defect:** the `owl:sameAs` restriction defect in `FOLIO.owl` is recorded in
  `docs/residual-review-findings/owl-sameas-restrictions.md`, not fixed here.
