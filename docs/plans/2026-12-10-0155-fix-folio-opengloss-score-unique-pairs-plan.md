---
title: Reject duplicate OpenGloss mapping pairs before scoring
date: 2026-12-10
type: fix
depth: lightweight
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
---

# Reject duplicate OpenGloss mapping pairs before scoring

## Goal Capsule

Every OpenGloss score should come from a mapping set with one row per subject/object pair. The worker will verify and commit the plan and fix locally. The orchestrator handles delivery. Stop if GitHub main already enforces this contract.

## Product Contract

### Problem Frame

The scorer uses a set of emitted pairs for recall and counts emitted rows for precision and predicate agreement. A repeated pair can skew the row-based metrics even though the independent validator rejects it. GitHub main and the assigned branch base `731c036` contain the same scorer.

### Requirements

- R1. Reject the first repeated `(subject_id, object_id)` pair across every mapping row before computing metrics, including conflicting predicates and pairs outside the judged sample.
- R2. Name the repeated pair and its one-based data row. The scoring CLI exits nonzero, emits the error to stderr, and leaves stdout empty.
- R3. Preserve the JSON metrics for valid mapping sets.

## Planning Contract

### Key Technical Decisions

- KTD1. Check each pair when building the existing emitted-pair set in `scripts/opengloss_mapping/score.py`. Match the identity and row numbering in `scripts/opengloss_mapping/validate.py`. This lets direct callers and the CLI enforce the same rule.
- KTD2. Raise `ValueError` so `scripts/score_opengloss_mappings.py` reports a duplicate through its existing error handler. Keep the metric calculations and formatting as they are.

## Implementation Units

### U1. Reproduce duplicate scoring

In `tests/test_opengloss_validate_export.py`, use the existing fixtures to check identical judged repeats, judged repeats with conflicting predicates, and unjudged repeats. Assert the offending row and pair. Run the CLI against a duplicated TSV with `--json` and assert exit 1, empty stdout, and a diagnostic on stderr. Compare all valid fixture JSON fields against their existing values. Run the tests before changing the scorer.

### U2. Enforce unique pairs

Update `scripts/opengloss_mapping/score.py` per KTD1 and KTD2. After U1 reproduces the bug, run the same tests against the fix.

## Verification Contract

Run `scout_pytest "$SCOUT_REPOS/folio-insights/.venv/bin/python" tests/test_opengloss_validate_export.py -k 'score or cli'` using the sibling interpreter directly if the scout helper is unavailable. Before each commit run `python -m pytest tests -q` and `python scripts/validate_ontology_annotations.py FOLIO.owl` using the available offline environment. Compare any failures against the assigned branch base.

## Definition of Done

The duplicate regression cases fail on the old scorer and pass on the fix. Valid JSON matches the prior output. Record test evidence, commit SHAs, and host follow-up in the worker report.
