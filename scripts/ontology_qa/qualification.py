"""Role-specific model qualification and route-independence checks."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from .execution import provider_schema, request_identity
from .records import canonical_json, content_hash

ROLES = {
    "production-primary",
    "production-independent",
    "benchmark-adjudicator",
    "correction-proposer",
    "correction-verifier-1",
    "correction-verifier-2",
}


def create_qualification(
    *,
    role: str,
    route_id: str,
    provider: str,
    requested_model: str,
    actual_model: str,
    reasoning: str,
    corpus_hash: str,
    prompt_hash: str,
    schema_hash: str,
    policy_hash: str,
    metrics: dict[str, Any],
    thresholds: dict[str, Any],
    qualified_at: str,
    valid_until: str,
) -> dict[str, Any]:
    if role not in ROLES:
        raise ValueError(f"unsupported qualification role: {role}")
    if requested_model != actual_model:
        raise ValueError("served model does not match pinned model")
    def metrics_pass(candidate: dict[str, Any]) -> bool:
        slices = candidate.get("slice_metrics", [])
        return (
            candidate.get("response_set_complete", True)
            and not candidate.get("missing_case_ids")
            and not candidate.get("unsupported_slices")
            and all(
                not item.get("missing_case_ids")
                and item.get("accuracy", 0) >= thresholds["minimum_accuracy"]
                and item.get("defect_recall", 0) >= thresholds["minimum_defect_recall"]
                and item.get("false_accept_rate", 1) <= thresholds["maximum_false_accept_rate"]
                for item in slices
            )
            and candidate.get("accuracy", 0) >= thresholds["minimum_accuracy"]
            and candidate.get("defect_recall", 0) >= thresholds["minimum_defect_recall"]
            and candidate.get("false_accept_rate", 1) <= thresholds["maximum_false_accept_rate"]
        )

    slice_metrics = metrics.get("slice_metrics", [])
    passes = (
        metrics_pass(metrics)
        and all(metrics_pass(item) for item in metrics.get("round_metrics", [metrics]))
        and (
            not thresholds.get("require_repeat_stability", False)
            or metrics.get("repeat_stability") is True
        )
    )
    metrics = {
        **metrics,
        "qualified_slices": [
            {"family": item["family"], "locale": item["locale"]}
            for item in slice_metrics
            if (
                not item.get("missing_case_ids")
                and item.get("accuracy", 0) >= thresholds["minimum_accuracy"]
                and item.get("defect_recall", 0)
                >= thresholds["minimum_defect_recall"]
                and item.get("false_accept_rate", 1)
                <= thresholds["maximum_false_accept_rate"]
            )
        ],
    }
    body = {
        "role": role, "route_id": route_id, "provider": provider,
        "requested_model": requested_model, "actual_model": actual_model,
        "reasoning": reasoning, "corpus_hash": corpus_hash,
        "prompt_hash": prompt_hash, "schema_hash": schema_hash,
        "policy_hash": policy_hash, "metrics": metrics, "thresholds": thresholds,
        "qualified_at": qualified_at, "valid_until": valid_until,
        "status": "qualified" if passes else "rejected",
    }
    return {"qualification_hash": content_hash(canonical_json(body)), **body}


def validate_role_separation(qualifications: list[dict[str, Any]]) -> None:
    artifacts_by_role = {item["role"]: item for item in qualifications}
    by_role = {
        role: item["route_id"] for role, item in artifacts_by_role.items()
    }
    production = {
        by_role.get("production-primary"),
        by_role.get("production-independent"),
    } - {None}
    benchmark = by_role.get("benchmark-adjudicator")
    if benchmark in production:
        raise ValueError("benchmark adjudication route overlaps a production vote")
    if all(
        role in artifacts_by_role
        for role in ("production-primary", "production-independent")
    ) and (
        artifacts_by_role["production-primary"]["provider"]
        == artifacts_by_role["production-independent"]["provider"]
    ):
        raise ValueError("production votes must use independent providers")
    proposer = by_role.get("correction-proposer")
    verifiers = {
        by_role.get("correction-verifier-1"),
        by_role.get("correction-verifier-2"),
    } - {None}
    if proposer in verifiers:
        raise ValueError("correction proposer overlaps a verifier")
    if len(verifiers) == 1 and all(
        role in by_role for role in ("correction-verifier-1", "correction-verifier-2")
    ):
        raise ValueError("correction verifier routes are not independent")
    if all(
        role in artifacts_by_role
        for role in ("correction-verifier-1", "correction-verifier-2")
    ) and (
        artifacts_by_role["correction-verifier-1"]["provider"]
        == artifacts_by_role["correction-verifier-2"]["provider"]
    ):
        raise ValueError("correction verifiers must use independent providers")


def require_current_qualification(
    qualification: dict[str, Any] | None,
    *,
    expected_role: str,
    expected_route_id: str,
    expected_binding_hashes: dict[str, str],
    now: datetime | None = None,
) -> str:
    if not qualification or qualification.get("status") != "qualified":
        raise ValueError("missing qualified route artifact")
    if qualification.get("role") != expected_role or qualification.get("route_id") != expected_route_id:
        raise ValueError("qualification role or route mismatch")
    for field, expected in expected_binding_hashes.items():
        if qualification.get(field) != expected:
            raise ValueError(f"qualification binding mismatch: {field}")
    current = now or datetime.now(UTC)
    expiry = datetime.fromisoformat(qualification["valid_until"].replace("Z", "+00:00"))
    if current >= expiry:
        raise ValueError("qualification expired")
    body = dict(qualification)
    claimed = body.pop("qualification_hash")
    if content_hash(canonical_json(body)) != claimed:
        raise ValueError("qualification hash mismatch")
    return claimed


def verify_qualification_batches(
    qualification: dict[str, Any],
    *,
    groups: list[tuple[str, list[dict[str, Any]]]],
    schema: dict[str, Any],
    batch_size: int,
) -> None:
    """Bind scored rounds to the blind requests and receipts that produced them.

    ``groups`` lists each (prompt, blind records) dispatch in qualification
    order, reconstructed from snapshots rather than from retained evidence.
    """
    role = qualification.get("role")
    metrics = qualification.get("metrics", {})
    retained_rounds = metrics.get("evaluation_batches")
    rounds = metrics.get("evaluation_rounds")
    if (
        not isinstance(retained_rounds, list) or len(retained_rounds) != 2
        or not isinstance(rounds, list) or len(rounds) != 2
    ):
        raise ValueError(
            f"qualification lacks request and receipt bindings: {role}"
        )
    request_schema = provider_schema(schema)
    for repeat, (retained, responses) in enumerate(zip(retained_rounds, rounds)):
        expected = []
        for prompt, records in groups:
            for offset in range(0, len(records), batch_size):
                batch = records[offset:offset + batch_size]
                expected.append((batch, request_identity(
                    provider=qualification["provider"],
                    model=qualification["requested_model"],
                    reasoning=qualification["reasoning"], prompt=prompt,
                    records=batch, schema=request_schema,
                    qualification_hash=f"qualification-eval:{repeat + 1}",
                    policy_hash=qualification["policy_hash"],
                    candidate_hash=qualification["corpus_hash"],
                )))
        if not isinstance(retained, list) or len(retained) != len(expected):
            raise ValueError(
                f"qualification lacks request and receipt bindings: {role}"
            )
        bound = []
        for item, (batch, request_id) in zip(retained, expected):
            receipt = item.get("receipt") if isinstance(item, dict) else None
            if (
                not isinstance(receipt, dict)
                or item.get("request_id") != request_id
                or item.get("records") != batch
                or receipt.get("request_id") != request_id
                or receipt.get("provider") != qualification["provider"]
                or receipt.get("requested_model")
                != qualification["requested_model"]
                or receipt.get("actual_model") != qualification["actual_model"]
                or not isinstance(receipt.get("responses"), list)
            ):
                raise ValueError(
                    f"qualification request or receipt binding differs: {role}"
                )
            bound.extend(receipt["responses"])
        if bound != responses:
            raise ValueError(
                f"qualification responses differ from receipts: {role}"
            )
