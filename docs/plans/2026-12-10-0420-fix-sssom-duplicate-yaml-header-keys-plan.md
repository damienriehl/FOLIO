---
title: Reject Duplicate YAML Keys in OpenGloss Mapping Metadata - Plan
type: fix
date: 2026-12-10
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Reject Duplicate YAML Keys in OpenGloss Mapping Metadata - Plan

## Goal Capsule

Make OpenGloss validation identify an ambiguous SSSOM header before reading its rows. Implement and verify one patch in the assigned branch for the orchestrator to integrate.

## Product Contract

### Summary

Report duplicate YAML keys through the validator's existing parse finding and exit status.

### Problem Frame

The shared reader on `origin/main` calls `yaml.safe_load`, which silently keeps the later value when a metadata key or CURIE prefix appears twice.

### Requirements

- R1. Repeated keys in the same YAML mapping, including `mapping_set_id`, `curie_map`, and individual CURIE prefixes, produce a parse finding and validator exit status 1.
- R2. Preserve safe YAML loading, including valid merge overrides, as well as the TSV treatment of literal quotes and required columns.
- R3. The committed mapping validates against `FOLIO.owl` and exports with its committed senses sidecar.

## Planning Contract

- KTD1. Use a private `SafeLoader` subclass for the shared header reader. Check explicit keys before PyYAML expands merges so inherited keys retain their existing precedence. Use a marked constructor error to reuse the validator and export CLI error paths.

## Implementation Units

### U1. Reproduce the duplicate-key failures

Add fixtures under `tests/fixtures/opengloss/validate/` and CLI cases in `tests/test_opengloss_validate_export.py`. Prepend each conflict to a valid entry and assert exit status 1, a parse finding, and the repeated key. Run these tests before changing the reader. Cover safe-tag rejection and valid merge overrides in the same test module.

### U2. Enforce unique keys in the shared reader

Implement KTD1 in `scripts/opengloss_mapping/validate.py`. Run the focused suite, including the existing literal quote and required-column cases. Run the full verification contract before committing the fix and its regression tests together.

## Verification Contract

Use the installed OntoKit API interpreter read-only, with FOLIO imports resolved from the assigned worktree.

- Run `python -m pytest -q -p no:cacheprovider tests/test_opengloss_validate_export.py` and `python -m pytest -q -p no:cacheprovider tests`. Compare any offline failures with the same gates on the assigned base.
- Run `python scripts/validate_ontology_annotations.py FOLIO.owl` for the documented deterministic ontology check.
- Run `python scripts/validate_opengloss_mappings.py mappings/opengloss/folio-opengloss.sssom.tsv --folio FOLIO.owl` and `python scripts/export_opengloss_owl.py mappings/opengloss/folio-opengloss.sssom.tsv --senses mappings/opengloss/senses.tsv --out "$scratch/opengloss.ttl"` with a temporary output directory.

## Definition of Done

The regression tests fail on the old reader and pass with the fix. Record command results, base comparisons, and local commit IDs in the worker report, then leave delivery to the orchestrator.
