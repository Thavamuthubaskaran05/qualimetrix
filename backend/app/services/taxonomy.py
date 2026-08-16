"""Activity and product canonicalization — §2.6 "products & activities"."""
from __future__ import annotations

UNATTRIBUTED_PRODUCT = "Unattributed"

_ACTIVITY_TO_CANONICAL: dict[str, str] = {
    "code_generation": "Code generation",
    "code-generation": "Code generation",
    "test_authoring": "Test authoring",
    "test-authoring": "Test authoring",
    "documentation": "Documentation",
    "docs": "Documentation",
    "review_rca": "Review & RCA",
    "review-rca": "Review & RCA",
    "code_review": "Review & RCA",
}

# repo / tags.project / project raw slug -> product
_PROJECT_TO_PRODUCT: dict[str, str] = {
    "atlas-core": "Atlas Core",
    "atlas-gateway": "Atlas Core",
    "nimbus-billing": "Nimbus Billing",
    "nimbus-invoicing": "Nimbus Billing",
    "vertex-analytics": "Vertex Analytics",
    "vertex-reports": "Vertex Analytics",
    "comet-mobile": "Comet Mobile",
    "comet-sync": "Comet Mobile",
    "orion-docs": "Orion Docs",
}


def canonicalize_activity(raw_activity: str | None) -> str:
    if not raw_activity:
        return "Unattributed"
    return _ACTIVITY_TO_CANONICAL.get(raw_activity.strip().lower(), raw_activity.strip())


def canonicalize_product(raw_project: str | None) -> str:
    if not raw_project:
        return UNATTRIBUTED_PRODUCT
    return _PROJECT_TO_PRODUCT.get(raw_project.strip().lower(), raw_project.strip())
