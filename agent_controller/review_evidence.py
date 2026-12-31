from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping


CANONICAL_REVIEW_SCHEMA = "agent-controller/review-evidence/v1"
REQUIRED_GITHUB_SURFACES = (
    "formal_reviews",
    "issue_comments",
    "inline_threads",
    "reactions",
)
VALID_VERDICTS = frozenset({"CLEAN", "BLOCKING", "PENDING", "ABSENT", "UNCERTAIN"})
VERIFIED_PROVIDER_REVIEW_INDEPENDENCE = frozenset({"VERIFIED_DIFFERENT_OPERATION"})
VERIFIED_PROVIDER_REVIEW_BINDINGS = frozenset({"CONTROLLER_PRE_DISPATCH_EXACT_HEAD"})


@dataclass(frozen=True)
class ReviewSurfaceStatus:
    surface: str
    status: str
    pagination_exhausted: bool
    error: str | None = None

    @property
    def complete(self) -> bool:
        return self.status == "COMPLETE" and self.pagination_exhausted and self.error is None


@dataclass(frozen=True)
class ProviderReviewEvidence:
    provider: str
    provider_operation_id: str
    repo: str
    pr: int
    reviewed_head_sha: str
    verdict: str
    complete: bool
    independence: str
    binding_strength: str
    errors: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CanonicalReviewEvidence:
    schema: str
    repo: str
    pr: int
    observed_head_sha: str
    collection_complete: bool
    verdict: str
    surfaces: tuple[ReviewSurfaceStatus, ...]
    provider_reviews: tuple[ProviderReviewEvidence, ...]
    codex_blocking: bool = False
    errors: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "repo": self.repo,
            "pr": self.pr,
            "observed_head_sha": self.observed_head_sha,
            "collection_complete": self.collection_complete,
            "verdict": self.verdict,
            "codex_blocking": self.codex_blocking,
            "surfaces": [asdict(item) for item in self.surfaces],
            "provider_reviews": [item.to_dict() for item in self.provider_reviews],
            "errors": list(self.errors),
        }


def _valid_sha(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 40
        and all(character in "0123456789abcdefABCDEF" for character in value)
    )


def canonical_review_from_mapping(
    value: Any,
    *,
    repo: str,
    pr: int,
    head_sha: str,
) -> CanonicalReviewEvidence | None:
    """Validate serialized canonical evidence at a consumer boundary."""

    if not isinstance(value, Mapping) or value.get("schema") != CANONICAL_REVIEW_SCHEMA:
        return None
    if value.get("repo") != repo or value.get("pr") != pr:
        return None
    if not _valid_sha(head_sha) or value.get("observed_head_sha") != head_sha:
        return None
    verdict = value.get("verdict")
    complete = value.get("collection_complete")
    codex_blocking = value.get("codex_blocking", False)
    if (
        verdict not in VALID_VERDICTS
        or not isinstance(complete, bool)
        or type(codex_blocking) is not bool
    ):
        return None

    surfaces_raw = value.get("surfaces")
    providers_raw = value.get("provider_reviews")
    errors_raw = value.get("errors")
    if not isinstance(surfaces_raw, list) or not isinstance(providers_raw, list):
        return None
    if not isinstance(errors_raw, list) or any(not isinstance(item, str) for item in errors_raw):
        return None

    try:
        surfaces = tuple(ReviewSurfaceStatus(**item) for item in surfaces_raw)
        providers = tuple(
            ProviderReviewEvidence(
                provider=item["provider"],
                provider_operation_id=item["provider_operation_id"],
                repo=item["repo"],
                pr=item["pr"],
                reviewed_head_sha=item["reviewed_head_sha"],
                verdict=item["verdict"],
                complete=item["complete"],
                independence=item["independence"],
                binding_strength=item["binding_strength"],
                errors=tuple(item.get("errors", ())),
            )
            for item in providers_raw
        )
    except (KeyError, TypeError, ValueError):
        return None

    if any(
        not isinstance(item.surface, str)
        or item.status not in {"COMPLETE", "UNAVAILABLE"}
        or type(item.pagination_exhausted) is not bool
        or (item.error is not None and not isinstance(item.error, str))
        for item in surfaces
    ):
        return None
    if {item.surface for item in surfaces} != set(REQUIRED_GITHUB_SURFACES):
        return None
    if len(surfaces) != len(REQUIRED_GITHUB_SURFACES):
        return None
    if complete and (errors_raw or any(not item.complete for item in surfaces)):
        return None
    if any(
        not isinstance(item.provider, str)
        or not item.provider
        or not isinstance(item.provider_operation_id, str)
        or not item.provider_operation_id
        or item.verdict not in {"CLEAN", "BLOCKING", "UNCERTAIN"}
        or item.repo != repo
        or item.pr != pr
        or item.reviewed_head_sha != head_sha
        or type(item.complete) is not bool
        or not isinstance(item.independence, str)
        or not item.independence
        or not isinstance(item.binding_strength, str)
        or not item.binding_strength
        or any(not isinstance(error, str) for error in item.errors)
        or (item.complete and item.errors)
        or (item.complete and item.verdict not in {"CLEAN", "BLOCKING"})
        or (
            item.complete
            and item.independence not in VERIFIED_PROVIDER_REVIEW_INDEPENDENCE
        )
        or (
            item.complete
            and item.binding_strength not in VERIFIED_PROVIDER_REVIEW_BINDINGS
        )
        for item in providers
    ):
        return None
    if complete and any(not item.complete for item in providers):
        return None
    if any(item.complete and item.verdict == "BLOCKING" for item in providers):
        if verdict != "BLOCKING":
            return None
    if any(item.complete and item.verdict == "CLEAN" for item in providers):
        if verdict not in {"CLEAN", "BLOCKING"}:
            return None
    if complete and codex_blocking and verdict != "BLOCKING":
        return None
    return CanonicalReviewEvidence(
        schema=CANONICAL_REVIEW_SCHEMA,
        repo=repo,
        pr=pr,
        observed_head_sha=head_sha,
        collection_complete=complete,
        verdict=verdict,
        surfaces=surfaces,
        provider_reviews=providers,
        codex_blocking=codex_blocking,
        errors=tuple(errors_raw),
    )
