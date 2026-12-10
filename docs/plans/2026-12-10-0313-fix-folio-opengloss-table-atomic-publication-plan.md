---
title: Keep the previous OpenGloss table when serialization fails
type: fix
date: 2026-12-10
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Keep the previous OpenGloss table when serialization fails

## Goal Capsule

**Objective** A failed OpenGloss rebuild leaves the previous table available to readers.

**Means** Serialize each table to a temporary sibling and replace the destination after the stream closes (KTD1).

The worker verifies and commits on the assigned branch. The orchestrator owns integration.

## Product Contract

### Summary

Apply the same per-file publication behavior to the mapping, senses, and gaps tables through their shared writer.

### Problem Frame

The shared writer on `origin/main` at `2f4e8f8` opens the final file before consuming rows. An iterator failure can truncate a valid table and leave partial output at its path.

### Requirements

- R1. Propagate serialization errors, preserve the previous table's bytes, and remove temporary output.
- R2. Publish a complete table at its original destination with the existing header, column order, field cleaning, quoting, and LF line endings.
- R3. Publish each mapping, senses, and gaps table independently.

## Planning Contract

**KTD1.** Create a unique temporary sibling, keep it open for the existing serializer, and close it before atomic replacement. Clean up the staged path on failure. Preserve the writer's ordinary output permissions.

## Implementation Units

### U1. Protect tables during serialization and verify retry

**Covers** R1–R3.

**Files** `scripts/opengloss_mapping/sssom_writer.py` and `tests/test_opengloss_build.py`.

**Approach** Add a shared-writer regression first and observe the loss of the previous bytes. Change only the shared writer's file handling, leaving public call sites and row construction intact.

**Test scenarios**

- An iterable yields one row and then raises. The destination retains its original bytes and its directory contains only the destination.
- A complete retry replaces the destination. Compare the exact bytes for YAML metadata, ordered columns, literal quotes, cleaned fields, UTF-8, and LF endings. Existing builder tests exercise the three public writers.

## Verification Contract

Run the focused builder tests with the supplied FOLIO Enrich interpreter and PyArrow. Run the full offline FOLIO test suite and the documented ontology annotation census before committing. Compare any gate failure against the assigned base.

## Definition of Done

The fault reproduces on the direct writer and passes with atomic publication. Record gate results and local commits in the worker report. Remove temporary artifacts before handoff.
