import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REVIEW_DIR = ROOT / "analysis" / "m8_1" / "community_authoring_review"


def load(name):
    return json.loads((REVIEW_DIR / name).read_text(encoding="utf-8"))


def test_review_answers_all_requested_questions_once():
    questions = load("review.json")["questions"]
    assert [item["id"] for item in questions] == [f"Q{i}" for i in range(1, 12)]
    assert all(item["answer"] and item["dmd_implication"] for item in questions)


def test_every_review_source_reference_resolves():
    source_ids = {item["id"] for item in load("sources.json")["sources"]}
    assert source_ids
    for question in load("review.json")["questions"]:
        assert set(question["source_ids"]) <= source_ids


def test_authority_keeps_original_measurement_and_idtech4_context_separate():
    sources = load("sources.json")["sources"]
    authorities = {item["authority"] for item in sources}
    assert "ORIGINAL_DOOM3_MEASUREMENT" in authorities
    assert "IDTECH4_PRACTICE" in authorities
    assert "DOOM3_COMMUNITY_PRACTICE" in authorities


def test_grid_policy_is_guidance_not_engine_requirement():
    policy = load("review.json")["policy_assessment"]
    assert policy["grid_16_primary"]["not_engine_requirement"] is True
    assert policy["grid_8_complex"]["not_engine_requirement"] is True
    assert policy["adaptive_16_to_8"]["status"] == "STRONGLY_SUPPORTED"


def test_height_guidance_preserves_custom_and_measured_families():
    height = load("review.json")["policy_assessment"]["height_profiles"]
    assert height["values"] == [128, 144, 160, 192, 256]
    assert height["custom_required"] is True
    assert "NOT_COMMUNITY_CONSENSUS" in height["status"]


def test_hollow_and_patch_policy_preserve_controlled_hybrid_architecture():
    policy = load("review.json")["policy_assessment"]
    assert policy["hollow"]["status"] == "CONTROLLED_SHELL_PREFERRED"
    assert policy["brush_patch"]["status"] == "M7_7_HYBRID_CONFIRMED"
