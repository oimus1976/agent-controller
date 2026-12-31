import unittest
import json

from agent_controller.inspector import build_canonical_review_evidence, classify_pr
from agent_controller.review_evidence import (
    REQUIRED_GITHUB_SURFACES,
    ProviderReviewEvidence,
    ReviewSurfaceStatus,
    canonical_review_from_mapping,
)


HEAD = "a" * 40
REPO = "oimus1976/agent-controller"


def provider_review(verdict="CLEAN", **overrides):
    """Evidence from a reviewer other than Codex. No live connection produces it now."""
    values = {
        "provider": "example",
        "provider_operation_id": "session-255",
        "repo": REPO,
        "pr": 255,
        "reviewed_head_sha": HEAD,
        "verdict": verdict,
        "complete": True,
        "independence": "VERIFIED_DIFFERENT_OPERATION",
        "binding_strength": "CONTROLLER_PRE_DISPATCH_EXACT_HEAD",
    }
    values.update(overrides)
    return ProviderReviewEvidence(**values)


def surfaces():
    return tuple(
        ReviewSurfaceStatus(name, "COMPLETE", True)
        for name in REQUIRED_GITHUB_SURFACES
    )


class ReviewEvidenceTests(unittest.TestCase):
    def test_serialized_evidence_rejects_matching_malformed_head_sha(self):
        snapshot = build_canonical_review_evidence(
            repo=REPO,
            pr_number=255,
            head_sha=HEAD,
            reviews=[],
            issue_comments=[],
            review_threads_graphql=[],
            surfaces=surfaces(),
        ).to_dict()
        snapshot["observed_head_sha"] = "not-a-git-sha"

        self.assertIsNone(
            canonical_review_from_mapping(
                snapshot,
                repo=REPO,
                pr=255,
                head_sha="not-a-git-sha",
            )
        )

    def test_bound_complete_provider_clean_can_feed_canonical_inspector(self):
        provider = provider_review()
        self.assertTrue(provider.complete)
        self.assertEqual("VERIFIED_DIFFERENT_OPERATION", provider.independence)

        canonical = build_canonical_review_evidence(
            repo=REPO,
            pr_number=255,
            head_sha=HEAD,
            reviews=[],
            issue_comments=[],
            review_threads_graphql=[],
            surfaces=surfaces(),
            provider_review_evidence=(provider,),
        )
        evidence = {
            "repo": REPO,
            "pr": 255,
            "head_sha": HEAD,
            "state": "open",
            "merged": False,
            "scope_status": "SATISFIED",
            "actions_ci_status": "PASS",
            "canonical_review_evidence": canonical.to_dict(),
        }
        self.assertTrue(canonical.collection_complete)
        self.assertEqual("CLEAN", canonical.verdict)
        self.assertEqual("REVIEW_READY", classify_pr(evidence))

    def test_serialized_complete_provider_requires_verified_independence_and_binding(self):
        canonical = build_canonical_review_evidence(
            repo=REPO,
            pr_number=255,
            head_sha=HEAD,
            reviews=[],
            issue_comments=[],
            review_threads_graphql=[],
            surfaces=surfaces(),
            provider_review_evidence=(provider_review(),),
        ).to_dict()

        for field, value in (
            ("independence", "SELF_REVIEW"),
            ("binding_strength", "UNVERIFIED"),
        ):
            with self.subTest(field=field):
                snapshot = json.loads(json.dumps(canonical))
                snapshot["provider_reviews"][0][field] = value
                self.assertIsNone(
                    canonical_review_from_mapping(
                        snapshot,
                        repo=REPO,
                        pr=255,
                        head_sha=HEAD,
                    )
                )

    def test_serialized_clean_verdict_cannot_hide_blocking_provider(self):
        blocking_provider = provider_review("BLOCKING")
        snapshot = build_canonical_review_evidence(
            repo=REPO,
            pr_number=255,
            head_sha=HEAD,
            reviews=[],
            issue_comments=[],
            review_threads_graphql=[],
            surfaces=surfaces(),
            provider_review_evidence=(blocking_provider,),
        ).to_dict()
        self.assertEqual("BLOCKING", snapshot["verdict"])
        self.assertIsNotNone(
            canonical_review_from_mapping(
                snapshot,
                repo=REPO,
                pr=255,
                head_sha=HEAD,
            )
        )

        snapshot["verdict"] = "CLEAN"
        self.assertIsNone(
            canonical_review_from_mapping(
                snapshot,
                repo=REPO,
                pr=255,
                head_sha=HEAD,
            )
        )

    def test_serialized_complete_provider_requires_conclusive_verdict(self):
        snapshot = build_canonical_review_evidence(
            repo=REPO,
            pr_number=255,
            head_sha=HEAD,
            reviews=[],
            issue_comments=[],
            review_threads_graphql=[],
            surfaces=surfaces(),
            provider_review_evidence=(provider_review(),),
        ).to_dict()
        snapshot["provider_reviews"][0]["verdict"] = "UNCERTAIN"

        self.assertIsNone(
            canonical_review_from_mapping(
                snapshot,
                repo=REPO,
                pr=255,
                head_sha=HEAD,
            )
        )

    def test_serialized_absent_verdict_cannot_hide_clean_provider(self):
        snapshot = build_canonical_review_evidence(
            repo=REPO,
            pr_number=255,
            head_sha=HEAD,
            reviews=[],
            issue_comments=[],
            review_threads_graphql=[],
            surfaces=surfaces(),
            provider_review_evidence=(provider_review(),),
        ).to_dict()
        self.assertEqual("CLEAN", snapshot["verdict"])

        snapshot["verdict"] = "ABSENT"
        self.assertIsNone(
            canonical_review_from_mapping(
                snapshot,
                repo=REPO,
                pr=255,
                head_sha=HEAD,
            )
        )


    def test_canonical_provider_identity_cannot_cross_pr(self):
        provider = provider_review()
        snapshot = build_canonical_review_evidence(
            repo=REPO, pr_number=255, head_sha=HEAD,
            reviews=[], issue_comments=[], review_threads_graphql=[],
            surfaces=surfaces(), provider_review_evidence=(provider,),
        ).to_dict()
        entry = snapshot["provider_reviews"][0]
        self.assertEqual((REPO, 255, HEAD),
                         (entry["repo"], entry["pr"], entry["reviewed_head_sha"]))
        self.assertIsNotNone(canonical_review_from_mapping(
            snapshot, repo=REPO, pr=255, head_sha=HEAD,
        ))
        self.assertIsNone(canonical_review_from_mapping(
            snapshot, repo=REPO, pr=256, head_sha=HEAD,
        ))
        snapshot["pr"] = 256
        self.assertIsNone(canonical_review_from_mapping(
            snapshot, repo=REPO, pr=256, head_sha=HEAD,
        ))
        other = build_canonical_review_evidence(
            repo=REPO, pr_number=256, head_sha=HEAD,
            reviews=[], issue_comments=[], review_threads_graphql=[],
            surfaces=surfaces(), provider_review_evidence=(provider,),
        )
        self.assertFalse(other.collection_complete)
        self.assertEqual("UNCERTAIN", other.verdict)
        self.assertIn("PROVIDER_REVIEW_IDENTITY_MISMATCH", other.errors)

    def test_owner_relayed_review_prose_is_not_provider_evidence(self):
        canonical = build_canonical_review_evidence(
            repo=REPO,
            pr_number=255,
            head_sha=HEAD,
            reviews=[],
            issue_comments=[
                {
                    "user": {"login": "oimus1976"},
                    "body": f"Jules review clean. Reviewed exact head: {HEAD}",
                }
            ],
            review_threads_graphql=[],
            surfaces=surfaces(),
        )
        self.assertEqual("ABSENT", canonical.verdict)

    def test_current_head_blocking_provider_finding_overrides_clean_codex(self):
        blocking = provider_review("BLOCKING")
        canonical = build_canonical_review_evidence(
            repo=REPO,
            pr_number=255,
            head_sha=HEAD,
            reviews=[],
            issue_comments=[
                {
                    "user": {"login": "chatgpt-codex-connector[bot]"},
                    "body": f"Didn't find any major issues. Reviewed commit: {HEAD}",
                }
            ],
            review_threads_graphql=[],
            surfaces=surfaces(),
            provider_review_evidence=(blocking,),
        )
        self.assertEqual("BLOCKING", canonical.verdict)

    def test_missing_surface_and_head_drift_preserve_reason(self):
        incomplete = list(surfaces())
        incomplete[2] = ReviewSurfaceStatus(
            "inline_threads", "UNAVAILABLE", False, "GraphQL timeout"
        )
        canonical = build_canonical_review_evidence(
            repo=REPO,
            pr_number=255,
            head_sha=HEAD,
            reviews=[],
            issue_comments=[],
            review_threads_graphql=[],
            surfaces=tuple(incomplete),
            head_changed=True,
        )
        self.assertFalse(canonical.collection_complete)
        self.assertEqual("UNCERTAIN", canonical.verdict)
        self.assertIn("GraphQL timeout", canonical.errors)
        self.assertIn("HEAD_CHANGED_DURING_COLLECTION", canonical.errors)


if __name__ == "__main__":
    unittest.main()
