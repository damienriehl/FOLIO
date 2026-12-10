---
title: OpenGloss Sense Table Integrity - Plan
date: 2026-12-10
type: fix
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# OpenGloss Sense Table Integrity - Plan

## Goal Capsule

- **Objective** Reject corrupt OpenGloss sense tables before they can produce misleading ontology annotations or overwrite a prior export.
- **Delivery** Commit locally in the assigned worktree using existing offline dependencies. The orchestrator owns integration.

## Product Contract

### Summary

Validate the `senses.tsv` sidecar at the export boundary used by Python callers and the command line.

### Problem Frame

At base `4cb1930`, the exporter indexes rows from `csv.DictReader` directly. A duplicate identifier silently selects the last gloss, and a malformed row can reach annotation construction.

### Requirements

- R1. Reject an invalid header, malformed rows, blank sense or lexeme identifiers, and duplicate sense identifiers with a physical line number.
- R2. Preserve the existing diagnostic for mapped senses absent from a structurally valid table. Failed validation preserves any existing output.
- R3. Preserve valid Turtle bytes and verify the Python function and CLI.

## Planning Contract

### Key Technical Decisions

- KTD1. Reuse the writer's seven-column schema and literal-quote TSV dialect. Read physical rows before constructing the lookup so a duplicate cannot replace a previous row. The generated sidecar uses a fixed header order.
- KTD2. Validate the entire sidecar before graph construction, including rows unused by the mapping. Preserve the existing CLI error handler and serialization path.

## Implementation Units

### U1. Specify the export regressions

- **File** `tests/test_opengloss_validate_export.py`
- **Verification** Cover invalid headers, row widths, blank identifiers, and duplicates. Check a line-aware CLI failure and verify existing output bytes survive. Strengthen the missing-mapped-sense assertion. Record the failing cases on the old implementation before changing it.

### U2. Validate the sidecar before export

- **File** `scripts/opengloss_mapping/owl_export.py`
- **Verification** Make the focused regressions pass. Compare fixture and checked-in mapping exports against Turtle produced at `4cb1930` under the same interpreter.

## Verification Contract

Use the installed FOLIO Insights interpreter to run `python -m pytest -q tests/test_opengloss_validate_export.py`, `python -m pytest -q tests`, and `python scripts/validate_ontology_annotations.py FOLIO.owl`. Check every failure against the base and record any offline limitation.

## Definition of Done

The function and CLI reject corrupt tables before touching the output. Valid exports match base bytes. Local commits and the untracked worker report carry the verification evidence.
