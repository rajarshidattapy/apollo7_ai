from app.domain.enums import IssueSeverity, RevisionTarget
from app.domain.review import DirectorReview, ReviewIssue


def route_revision(issue: ReviewIssue) -> RevisionTarget:
    return issue.target_service


def filter_actionable_issues(issues: list[ReviewIssue]) -> list[ReviewIssue]:
    return [i for i in issues if i.severity in {IssueSeverity.HIGH, IssueSeverity.CRITICAL}]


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


revision_router = RevisionRouter()
