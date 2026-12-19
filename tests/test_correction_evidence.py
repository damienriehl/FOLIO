from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from ontology_qa.correction_evidence import verify_correction_lineage
from ontology_qa.corrections import apply_correction_batch, make_correction
from ontology_qa.qualification import create_qualification
from ontology_qa.records import canonical_json, content_hash

ROOT = Path(__file__).parents[1]


def _qualification(role: str, route: str):
    return create_qualification(
        role=role, route_id=route, provider=route.split(":")[0],
        requested_model=route.split(":")[1],
        actual_model=route.split(":")[1], reasoning="high",
        corpus_hash="a" * 64, prompt_hash="b" * 64,
        schema_hash="c" * 64, policy_hash="d" * 64,
        metrics={
            "accuracy": 1, "defect_recall": 1, "false_accept_rate": 0,
            "missing_case_ids": [], "unsupported_slices": [],
        },
        thresholds={
            "minimum_accuracy": .9, "minimum_defect_recall": .95,
            "maximum_false_accept_rate": .02,
        },
        qualified_at="2026-07-30T00:00:00Z",
        valid_until="2026-08-30T00:00:00Z",
    )


def _fixture(tmp_path: Path, correction_qualifications=None):
    source = tmp_path / "source.owl"
    candidate = tmp_path / "candidate.owl"
    source.write_text(
        '<?xml version="1.0"?><rdf:RDF '
        'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
        'xmlns:skos="http://www.w3.org/2004/02/skos/core#">'
        '<rdf:Description rdf:about="https://example.test/C">'
        '<skos:definition xml:lang="en">Bad</skos:definition>'
        '</rdf:Description></rdf:RDF>',
        encoding="utf-8",
    )
    qualifications = {
        "production-primary": _qualification(
            "production-primary", "openai:primary"
        ),
        "production-independent": _qualification(
            "production-independent", "google:independent"
        ),
        "correction-proposer": _qualification(
            "correction-proposer", "openai:proposer"
        ),
        "correction-verifier-1": _qualification(
            "correction-verifier-1", "google:verifier"
        ),
        "correction-verifier-2": _qualification(
            "correction-verifier-2", "openai:verifier"
        ),
    }
    qualifications.update(correction_qualifications or {})
    correction = make_correction(
        root_record_id="a" * 64, subject="https://example.test/C",
        predicate="http://www.w3.org/2004/02/skos/core#definition",
        language="en", datatype=None, before="Bad", replacement="Good",
        proposer_route="openai:proposer",
        verifier_routes=["google:verifier", "openai:verifier"],
        verifier_qualification_hashes=[
            qualifications["correction-verifier-1"][
                "qualification_hash"
            ],
            qualifications["correction-verifier-2"][
                "qualification_hash"
            ],
        ],
    )
    transaction = apply_correction_batch(source, candidate, [correction])
    response = {
        "record_id": "a" * 64, "verdict": "pass", "confidence": .99,
    }
    body = {
        "schema_version": 1,
        "source_hash": content_hash(source.read_bytes()),
        "candidate_hash": content_hash(candidate.read_bytes()),
        "qualifications": qualifications,
        "convergences": [{
            "record_id": "a" * 64, "state": "verified",
            "correction": correction,
        }],
        "transaction": transaction,
        "rereviews": {
            "production-primary": [response],
            "production-independent": [response],
        },
    }
    evidence = {
        "evidence_hash": content_hash(canonical_json(body)), **body,
    }
    ledger_path = tmp_path / "ledger.json"
    evidence_path = tmp_path / "evidence.json"
    ledger_path.write_bytes(canonical_json([correction]) + b"\n")
    evidence_path.write_bytes(canonical_json(evidence) + b"\n")
    return source, candidate, ledger_path, evidence_path


def test_correction_lineage_replays_to_exact_candidate(tmp_path):
    source, candidate, ledger, evidence = _fixture(tmp_path)
    result = verify_correction_lineage(
        source_path=source, candidate_path=candidate,
        ledger_path=ledger, evidence_path=evidence,
        schema_path=ROOT / "schemas/ontology-correction.schema.json",
        minimum_confidence=.9,
    )
    assert result["correction_count"] == 1
    assert result["candidate_hash"] == content_hash(candidate.read_bytes())


def test_same_provider_final_votes_fail_closed(tmp_path):
    source, candidate, ledger, evidence = _fixture(tmp_path)
    value = json.loads(evidence.read_text())
    qualification = value["qualifications"]["production-independent"]
    qualification["provider"] = "openai"
    body = dict(qualification)
    body.pop("qualification_hash")
    qualification["qualification_hash"] = content_hash(canonical_json(body))
    evidence_body = dict(value)
    evidence_body.pop("evidence_hash")
    value["evidence_hash"] = content_hash(canonical_json(evidence_body))
    evidence.write_bytes(canonical_json(value) + b"\n")
    with pytest.raises(ValueError, match="cross-provider"):
        verify_correction_lineage(
            source_path=source, candidate_path=candidate,
            ledger_path=ledger, evidence_path=evidence,
            schema_path=ROOT / "schemas/ontology-correction.schema.json",
            minimum_confidence=.9,
        )


def test_tampered_ledger_fails_replay(tmp_path):
    source, candidate, ledger, evidence = _fixture(tmp_path)
    value = json.loads(ledger.read_text())
    value[0]["replacement"] = "Different"
    ledger.write_bytes(canonical_json(value) + b"\n")
    with pytest.raises(ValueError):
        verify_correction_lineage(
            source_path=source, candidate_path=candidate,
            ledger_path=ledger, evidence_path=evidence,
            schema_path=ROOT / "schemas/ontology-correction.schema.json",
            minimum_confidence=.9,
        )


def _semantic_fixture(tmp_path: Path, tamper=None, thresholds=None):
    """Build snapshot-backed correction qualifications with retained batches."""
    import yaml
    from ontology_qa.correction_pipeline import correction_response_schema
    from ontology_qa.evals import (
        correction_cases, load_slice_controls, qualification_records,
        score_qualification_rounds,
    )
    from ontology_qa.execution import request_identity
    from run_trusted_ontology_qa import _provider_schema

    policy = yaml.safe_load(
        (ROOT / "qa/ontology/model-policy.yaml").read_text(encoding="utf-8")
    )
    policy_hash = "d" * 64
    batch_size = int(policy["operations"]["batch_size"])
    required_slices = {
        (family, locale)
        for family, locales in policy["required_slices"].items()
        for locale in locales
    }
    paths = {
        "slice_controls_path": ROOT / "qa/ontology/evals/slice-controls.json",
        "review_schema_path": ROOT / policy["review_schema"],
        "proposal_prompt_path": ROOT / "qa/ontology/prompts/correction-proposal.md",
        "verification_prompt_path": (
            ROOT / "qa/ontology/prompts/correction-verification.md"
        ),
    }
    controls = load_slice_controls(paths["slice_controls_path"], required_slices)
    base_schema = json.loads(paths["review_schema_path"].read_text(encoding="utf-8"))
    routes = {
        "correction-proposer": "openai:proposer",
        "correction-verifier-1": "google:verifier",
        "correction-verifier-2": "openai:verifier",
    }
    qualifications = {}
    for role, route in routes.items():
        provider, model = route.split(":")
        proposer = role == "correction-proposer"
        cases = correction_cases(controls, role=role)
        schema = correction_response_schema(
            base_schema, role="proposer" if proposer else "verifier"
        )
        prompt = (
            paths["proposal_prompt_path"] if proposer
            else paths["verification_prompt_path"]
        ).read_text(encoding="utf-8")
        corpus_hash = content_hash(canonical_json(cases))
        records, id_map = qualification_records(cases, correction_role=True)
        by_case = {case["case_id"]: case for case in cases}
        rounds, batches = [], []
        for repeat in range(2):
            responses, retained = [], []
            for offset in range(0, len(records), batch_size):
                batch = records[offset:offset + batch_size]
                request_id = request_identity(
                    provider=provider, model=model, reasoning="high",
                    prompt=prompt, records=batch,
                    schema=_provider_schema(schema),
                    qualification_hash=f"qualification-eval:{repeat + 1}",
                    policy_hash=policy_hash, candidate_hash=corpus_hash,
                )
                batch_responses = []
                for record in batch:
                    case = by_case[id_map[record["record_id"]]]
                    batch_responses.append({
                        "record_id": record["record_id"],
                        "verdict": case["expected_verdict"],
                        "confidence": 1.0,
                        "defect_types": (
                            case["expected_defect_types"]
                            if case["expected_verdict"] == "defect" else []
                        ),
                        "evidence_spans": [{
                            "source": "context", "quote": record["record_id"],
                        }],
                        "preserved_propositions": ["Meaning is preserved."],
                        "rationale": "The controlled verdict applies.",
                        "proposed_replacement": (
                            case["expected_replacement"] if proposer else None
                        ),
                    })
                retained.append({
                    "request_id": request_id,
                    "records": batch,
                    "receipt": {
                        "provider": provider, "requested_model": model,
                        "actual_model": model, "request_id": request_id,
                        "responses": batch_responses, "retry_count": 0,
                        "input_tokens": 0, "output_tokens": 0,
                        "cache_hit": False,
                    },
                })
                responses.extend(batch_responses)
            rounds.append(responses)
            batches.append(retained)
        metrics = score_qualification_rounds(
            cases, rounds, role=role,
            minimum_cases_per_slice=int(policy["minimum_scored_cases_per_slice"]),
            required_slices=required_slices,
        )
        metrics["qualification_error"] = None
        metrics["evaluation_rounds"] = rounds
        metrics["evaluation_batches"] = batches
        if tamper is not None:
            tamper(role, metrics)
        qualifications[role] = create_qualification(
            role=role, route_id=route, provider=provider,
            requested_model=model, actual_model=model, reasoning="high",
            corpus_hash=corpus_hash, prompt_hash=content_hash(prompt),
            schema_hash=content_hash(canonical_json(schema)),
            policy_hash=policy_hash, metrics=metrics,
            thresholds=(thresholds or {}).get(role, policy["qualification"]),
            qualified_at="2026-07-30T00:00:00Z",
            valid_until="2026-08-30T00:00:00Z",
        )
        assert qualifications[role]["status"] == "qualified"
    source, candidate, ledger, evidence = _fixture(
        tmp_path, correction_qualifications=qualifications
    )
    return source, candidate, ledger, evidence, dict(policy=policy, paths=paths)


def _verify_semantic(source, candidate, ledger, evidence, context):
    return verify_correction_lineage(
        source_path=source, candidate_path=candidate,
        ledger_path=ledger, evidence_path=evidence,
        schema_path=ROOT / "schemas/ontology-correction.schema.json",
        minimum_confidence=.9, model_policy=context["policy"],
        **context["paths"],
    )


def test_semantic_correction_qualification_accepts_bound_batches(tmp_path):
    result = _verify_semantic(*_semantic_fixture(tmp_path))
    assert result["correction_count"] == 1


def test_semantic_fixture_responses_satisfy_role_schemas(tmp_path):
    from jsonschema import Draft202012Validator
    from ontology_qa.correction_pipeline import correction_response_schema

    *_, evidence, _context = _semantic_fixture(tmp_path)
    base = json.loads((ROOT / "schemas/ontology-review.schema.json").read_text())
    qualifications = json.loads(evidence.read_text())["qualifications"]
    for role in ("correction-proposer", "correction-verifier-1", "correction-verifier-2"):
        schema = correction_response_schema(
            base, role="proposer" if role == "correction-proposer" else "verifier"
        )
        for responses in qualifications[role]["metrics"]["evaluation_rounds"]:
            for response in responses:
                Draft202012Validator(schema).validate(response)


def test_semantic_correction_qualification_rejects_schema_invalid_response(
    tmp_path,
):
    from jsonschema import ValidationError

    def tamper(role, metrics):
        if role != "correction-verifier-1":
            return
        # Keep receipts and rounds bound and metrics unchanged; only the
        # response contract is broken, as the live validator would catch.
        for retained in metrics["evaluation_batches"]:
            for item in retained:
                for response in item["receipt"]["responses"]:
                    response.pop("rationale")

    with pytest.raises(ValidationError, match="rationale"):
        _verify_semantic(*_semantic_fixture(tmp_path, tamper))


def test_semantic_correction_qualification_rejects_missing_batches(tmp_path):
    def tamper(role, metrics):
        if role == "correction-verifier-1":
            metrics.pop("evaluation_batches")

    with pytest.raises(ValueError, match="request and receipt bindings"):
        _verify_semantic(*_semantic_fixture(tmp_path, tamper))


def test_semantic_correction_qualification_rejects_other_route_receipt(tmp_path):
    def tamper(role, metrics):
        if role == "correction-verifier-2":
            metrics["evaluation_batches"][1][0]["receipt"]["provider"] = "google"

    with pytest.raises(ValueError, match="request or receipt binding differs"):
        _verify_semantic(*_semantic_fixture(tmp_path, tamper))


def test_semantic_correction_qualification_rejects_answer_key_request(tmp_path):
    from ontology_qa.execution import request_identity

    def tamper(role, metrics):
        if role != "correction-proposer":
            return
        retained = metrics["evaluation_batches"][0][0]
        retained["records"] = [
            {**record, "expected_replacement": record["source"]}
            for record in retained["records"]
        ]
        # A forger recomputes the request identity over the leaked inputs.
        retained["request_id"] = retained["receipt"]["request_id"] = (
            request_identity(
                provider="openai", model="proposer", reasoning="high",
                prompt="leaked", records=retained["records"], schema={},
                qualification_hash="qualification-eval:1",
                policy_hash="d" * 64, candidate_hash="e" * 64,
            )
        )

    with pytest.raises(ValueError, match="request or receipt binding differs"):
        _verify_semantic(*_semantic_fixture(tmp_path, tamper))


def test_semantic_correction_qualification_rejects_unbound_responses(tmp_path):
    def tamper(role, metrics):
        if role == "correction-proposer":
            receipt = metrics["evaluation_batches"][0][0]["receipt"]
            receipt["responses"] = receipt["responses"][::-1]

    with pytest.raises(ValueError, match="responses differ from receipts"):
        _verify_semantic(*_semantic_fixture(tmp_path, tamper))


def test_semantic_correction_qualification_rejects_weaker_thresholds(tmp_path):
    import yaml

    policy = yaml.safe_load(
        (ROOT / "qa/ontology/model-policy.yaml").read_text(encoding="utf-8")
    )
    weaker = {
        **policy["qualification"], "minimum_accuracy": 0.5,
        "minimum_defect_recall": 0.5, "maximum_false_accept_rate": 0.5,
        "require_repeat_stability": False,
    }
    fixture = _semantic_fixture(
        tmp_path, thresholds={"correction-verifier-1": weaker}
    )
    with pytest.raises(ValueError, match="thresholds differ from policy"):
        _verify_semantic(*fixture)
