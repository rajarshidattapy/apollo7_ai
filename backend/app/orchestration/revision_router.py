from app.domain.enums import IssueSeverity, RevisionTarget
from app.domain.director import CorrectionInstruction
from app.domain.review import DirectorReview, ReviewIssue


def route_revision(issue: ReviewIssue) -> RevisionTarget:
    return issue.target_service


def filter_actionable_issues(issues: list[ReviewIssue]) -> list[ReviewIssue]:
    return [i for i in issues if i.severity in {IssueSeverity.HIGH, IssueSeverity.CRITICAL}]


def filter_actionable_corrections(
    corrections: list[CorrectionInstruction],
) -> list[CorrectionInstruction]:
    return [
        c for c in corrections if c.severity in {IssueSeverity.HIGH, IssueSeverity.CRITICAL}
    ]


class RevisionRouter:
    def route(self, review: DirectorReview) -> list[dict]:
        actionable = filter_actionable_issues(review.issues)
        return [
            {
                "target": route_revision(issue),
                "instruction": issue.correction_instruction,
                "preserve": issue.preserve,
                "category": issue.category,
                "severity": issue.severity,
            }
            for issue in actionable
        ]

    def route_corrections(self, corrections: list[CorrectionInstruction]) -> list[dict]:
        actionable = filter_actionable_corrections(corrections)
        # If only medium/low were returned, still route the highest-severity ones
        pool = actionable or corrections
        return [
            {
                "target": c.target_service,
                "instruction": c.instruction,
                "preserve": c.preserve,
                "category": c.category,
                "severity": c.severity,
            }
            for c in pool
        ]


revision_router = RevisionRouter()
