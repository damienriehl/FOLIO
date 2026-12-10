---
title: Verify pinned OpenGloss Parquet downloads before publication - Plan
type: fix
date: 2026-12-10
product_contract_source: ce-plan-bootstrap
---

# Verify pinned OpenGloss Parquet downloads before publication - Plan

## Goal Capsule

**Objective** Let a heartbeat rerun rebuild mappings after an interrupted pinned download without manual cache cleanup.

**Means** Verify a temporary sibling before replacing the persistent cache file (KTD1).

The worker commits locally on the assigned branch. The orchestrator owns integration.

## Product Contract

When only FOLIO changes, the heartbeat currently downloads missing Parquet files directly into the persistent cache. A partial transfer leaves a file that subsequent runs keep rejecting without refetching.

- R1. Publish each pinned cache file only after its SHA-256 matches the pin. Remove the temporary download when a transfer raises or its digest is wrong.
- R2. Reuse verified files without rewriting them. Fetch only missing or corrupt files from their pinned revision.
- R3. Preserve the heartbeat's existing review decisions, artifact handling, and behavior when the OpenGloss revision changes.

## Planning Contract

**KTD1.** Use a unique temporary file beside each final cache path so a verified file can replace its destination atomically. Keep a corrupt entry in place until a valid replacement is ready. Continue using the heartbeat's shared hash function and injected downloader.

## Implementation Units

### U1. Recover pinned cache entries

**Covers** R1–R3.

**Files** `scripts/opengloss_mapping/heartbeat.py` and `tests/test_opengloss_heartbeat.py`.

**Execution note** Add tests first using the injected downloader and existing fake build CLIs. Observe the regression before changing production code.

**Test scenarios**

- A partial write followed by a transfer exception leaves no published or temporary file and invokes no build. The next run downloads the pinned file and completes the build.
- A completed transfer with the wrong digest raises a pinned hash mismatch, leaves no cache entry or staging file, and invokes no build.
- With two pinned inputs and one valid cached copy, only the missing file is downloaded. The build completes and the existing file keeps its bytes and modification time.
- A corrupt entry left by a prior version is replaced on the next successful run. Existing heartbeat tests cover the review and artifact outcomes.

## Verification Contract

Run `scout_pytest "$SCOUT_REPOS/folio-insights/.venv/bin/python" tests/test_opengloss_heartbeat.py`, or invoke pytest directly with that interpreter if the scout wrapper is unavailable. Run `python -m pytest -q tests` and `python scripts/validate_ontology_annotations.py FOLIO.owl` with available offline dependencies. Compare failures with the assigned base before committing.

## Definition of Done

The retry scenarios pass, the repository gates have recorded results, and no temporary files or test artifacts are staged. Record the exact results and commit SHAs for the orchestrator.
