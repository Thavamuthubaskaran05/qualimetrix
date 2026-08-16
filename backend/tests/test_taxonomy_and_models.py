from app.services.model_resolution import resolve_model
from app.services.taxonomy import canonicalize_activity, canonicalize_product


def test_activity_variants_collapse_to_canonical():
    assert canonicalize_activity("code_generation") == "Code generation"
    assert canonicalize_activity("code-generation") == "Code generation"
    assert canonicalize_activity("test-authoring") == "Test authoring"
    assert canonicalize_activity("review_rca") == "Review & RCA"
    assert canonicalize_activity("code_review") == "Review & RCA"


def test_null_project_maps_to_unattributed():
    assert canonicalize_product(None) == "Unattributed"
    assert canonicalize_product("") == "Unattributed"


def test_known_project_maps_to_product():
    assert canonicalize_product("atlas-core") == "Atlas Core"
    assert canonicalize_product("nimbus-invoicing") == "Nimbus Billing"


def test_versioned_and_bare_model_strings_collapse():
    assert resolve_model("claude-sonnet-4-5") == "claude-sonnet-4-5"
    assert resolve_model("claude-sonnet-4-5-20250929") == "claude-sonnet-4-5"


def test_unrecognized_model_returns_none():
    assert resolve_model("some-made-up-model") is None
    assert resolve_model(None) is None
