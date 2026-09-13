from math import cos, pi, sin
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.importers.svg_footprint_converter import SVGFootprintConverter
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.importers.svg_semantic_classifier import (
    SVGClassificationSource, SVGSemanticClassifier, SVGSemanticConfidence,
    SVGSemanticHeuristics, SVGStructuralType, import_svg_semantics,
)
from dmd.importers.svg_suitability import SVGStructuralSuitabilityAnalyzer
from dmd.importers.svg_topology_converter import (
    SVGTopologyConversionOptions, SVGTopologyConverter,
)


FIXTURES = Path(__file__).parent / "fixtures" / "svg"


def classify_fixture(name, *, allow_review=False, heuristics=None):
    parsed = SVGDocumentParser().parse_file(FIXTURES / name)
    assert parsed.ok, parsed.errors
    compatibility = SVGStructuralSuitabilityAnalyzer().analyze(parsed)
    topology = SVGTopologyConverter(SVGTopologyConversionOptions(
        allow_review_elements=allow_review)).convert(compatibility)
    footprints = SVGFootprintConverter().convert(topology, compatibility)
    return SVGSemanticClassifier(heuristics).classify(footprints)


def classify_source(source, *, allow_review=False, heuristics=None):
    parsed = SVGDocumentParser().parse_string(source)
    assert parsed.ok, parsed.errors
    compatibility = SVGStructuralSuitabilityAnalyzer().analyze(parsed)
    topology = SVGTopologyConverter(SVGTopologyConversionOptions(
        allow_review_elements=allow_review)).convert(compatibility)
    footprints = SVGFootprintConverter().convert(topology, compatibility)
    return SVGSemanticClassifier(heuristics).classify(footprints)


def by_source(result):
    return {candidate.imported_footprint.source_svg_element_id: candidate for candidate in result.candidates}


def test_explicit_types_are_case_normalized_and_authoritative():
    candidates = by_source(classify_fixture("svg_m64_explicit_types.svg"))
    assert candidates["room_a"].semantic_type == SVGStructuralType.ROOM
    assert candidates["corridor_a"].semantic_type == SVGStructuralType.CORRIDOR
    assert candidates["solid_a"].semantic_type == SVGStructuralType.SOLID
    assert all(candidate.classification_source == SVGClassificationSource.EXPLICIT_METADATA
               for candidate in candidates.values())
    assert all(candidate.confidence is None for candidate in candidates.values())


def test_group_metadata_inherits_nearest_value_and_child_overrides():
    candidates = by_source(classify_fixture("svg_m64_group_types.svg"))
    assert candidates["lab_a"].semantic_type == SVGStructuralType.ROOM
    assert candidates["lab_a"].classification_source == SVGClassificationSource.GROUP_METADATA
    assert candidates["hall"].semantic_type == SVGStructuralType.CORRIDOR
    assert candidates["override"].semantic_type == SVGStructuralType.SOLID
    assert candidates["override"].classification_source == SVGClassificationSource.EXPLICIT_METADATA
    assert "SVG_SEMANTIC_CONFLICT" in {item.code for item in candidates["override"].diagnostics}


def test_conservative_group_name_hint_is_low_confidence():
    result = classify_source('<svg><g id="rooms"><rect id="hinted" width="100" height="100"/></g></svg>')
    candidate = result.candidates[0]
    assert candidate.semantic_type == SVGStructuralType.ROOM
    assert candidate.classification_source == SVGClassificationSource.GROUP_METADATA
    assert candidate.confidence == SVGSemanticConfidence.LOW


def test_corridor_and_room_heuristics_are_configurable():
    corridor = classify_fixture("svg_m64_corridor_heuristic.svg").candidates[0]
    room = classify_fixture("svg_m64_room_heuristic.svg").candidates[0]
    assert corridor.semantic_type == SVGStructuralType.CORRIDOR
    assert room.semantic_type == SVGStructuralType.ROOM
    assert corridor.classification_source == room.classification_source == SVGClassificationSource.HEURISTIC
    assert corridor.confidence == room.confidence == SVGSemanticConfidence.MEDIUM

    disabled = classify_fixture(
        "svg_m64_room_heuristic.svg", heuristics=SVGSemanticHeuristics(enabled=False),
    ).candidates[0]
    assert disabled.semantic_type == SVGStructuralType.UNKNOWN
    assert disabled.review_required


def test_ambiguous_irregular_shape_remains_unknown():
    candidate = classify_fixture("svg_m64_unknown.svg").candidates[0]
    assert candidate.semantic_type == SVGStructuralType.UNKNOWN
    assert candidate.classification_source == SVGClassificationSource.UNRESOLVED
    assert candidate.review_required
    assert "SVG_SEMANTIC_UNKNOWN" in {item.code for item in candidate.diagnostics}


def test_unknown_explicit_type_does_not_crash_or_guess():
    candidate = classify_source(
        '<svg><rect id="reactor" width="100" height="100" data-dmd-type="reactor"/></svg>'
    ).candidates[0]
    assert candidate.semantic_type == SVGStructuralType.UNKNOWN
    assert candidate.classification_source == SVGClassificationSource.EXPLICIT_METADATA
    assert "SVG_UNKNOWN_DMD_TYPE" in {item.code for item in candidate.diagnostics}


def test_explicit_room_intent_cannot_override_hollow_unsuitability():
    candidate = classify_source(
        '<svg><rect id="thin_room" width="100" height="10" data-dmd-type="room"/></svg>'
    ).candidates[0]
    assert candidate.requested_type == SVGStructuralType.ROOM
    assert candidate.semantic_type == SVGStructuralType.UNKNOWN
    assert "SVG_ROOM_UNSUITABLE" in {item.code for item in candidate.diagnostics}


def test_explicit_solid_intent_cannot_override_solid_limits():
    points = " ".join(
        f"{200 + 100 * cos(2 * pi * index / 129)},{200 + 100 * sin(2 * pi * index / 129)}"
        for index in range(129)
    )
    candidate = classify_source(
        f'<svg><polygon id="dense" points="{points}" data-dmd-type="solid"/></svg>',
        allow_review=True,
    ).candidates[0]
    assert candidate.requested_type == SVGStructuralType.SOLID
    assert candidate.semantic_type == SVGStructuralType.UNKNOWN
    assert "SVG_SOLID_UNSUITABLE" in {item.code for item in candidate.diagnostics}


def test_overlap_review_is_preserved_even_with_explicit_intent():
    result = classify_source(
        '<svg><rect id="a" width="100" height="100" data-dmd-type="room"/>'
        '<rect id="b" x="50" y="50" width="100" height="100" data-dmd-type="room"/></svg>',
        allow_review=True,
    )
    assert all(candidate.semantic_type == SVGStructuralType.ROOM for candidate in result.candidates)
    assert all(candidate.review_required for candidate in result.candidates)
    assert all("SVG_SEMANTIC_OVERLAP_REVIEW" in {item.code for item in candidate.diagnostics}
               for candidate in result.candidates)


def test_containment_is_preserved_without_forcing_solid():
    result = classify_fixture("svg_m64_containment.svg", allow_review=True)
    assert result.relationships[0].relationship == "CONTAINED"
    assert all(candidate.semantic_type != SVGStructuralType.SOLID for candidate in result.candidates)


def test_name_extraction_priority_and_fallback_are_deterministic():
    explicit = classify_fixture("svg_m64_explicit_types.svg").candidates[0]
    by_id = classify_fixture("svg_m64_room_heuristic.svg").candidates[0]
    fallback = classify_source('<svg><rect width="100" height="100"/></svg>').candidates[0]
    assert explicit.name == "Reactor Room"
    assert by_id.name == "general_space"
    assert fallback.name == "svg_object_001"


def test_future_metadata_is_preserved_without_application():
    candidate = by_source(classify_fixture("svg_m64_explicit_types.svg"))["room_a"]
    assert candidate.metadata["data-dmd-height"] == "192"
    assert candidate.metadata["data-dmd-z"] == "16"
    assert candidate.metadata["data-dmd-deck"] == "1"
    assert not hasattr(candidate, "z") and not hasattr(candidate, "height")


def test_semantics_are_version_independent():
    svg_1 = classify_source(
        '<svg version="1.0"><rect id="room" width="100" height="100" data-dmd-type="room"/></svg>')
    svg_2 = classify_source(
        '<svg><rect id="room" width="100" height="100" data-dmd-type="room"/></svg>')
    assert svg_1.candidates[0].semantic_type == svg_2.candidates[0].semantic_type == SVGStructuralType.ROOM


def test_heuristic_uses_final_transformed_footprint_geometry():
    candidate = classify_source(
        '<svg><rect id="scaled" width="100" height="100" transform="scale(5 1)"/></svg>'
    ).candidates[0]
    assert candidate.semantic_type == SVGStructuralType.CORRIDOR


def test_editing_footprint_preserves_semantic_identity_and_metadata():
    candidate = classify_fixture("svg_m64_explicit_types.svg").candidates[0]
    original_id = candidate.id
    original_metadata = dict(candidate.metadata)
    vertex = candidate.footprint.vertices[1]
    candidate.footprint.move_vertex(vertex.id, vertex.x + 8, vertex.y + 4)
    assert candidate.id == original_id
    assert candidate.semantic_type == SVGStructuralType.ROOM
    assert candidate.metadata == original_metadata


def test_open_topology_is_deferred_from_semantic_classification():
    result = classify_fixture("svg_m64_level_semantics.svg")
    assert len(result.open_topologies) == 1
    assert all(candidate.imported_footprint.source_svg_element_id != "open_path"
               for candidate in result.candidates)


def test_end_to_end_semantic_pipeline_returns_expected_candidates_only():
    result = import_svg_semantics(FIXTURES / "svg_m64_level_semantics.svg")
    candidates = by_source(result.semantic_result)
    assert candidates["explicit_room"].semantic_type == SVGStructuralType.ROOM
    assert candidates["explicit_corridor"].semantic_type == SVGStructuralType.CORRIDOR
    assert candidates["explicit_solid"].semantic_type == SVGStructuralType.SOLID
    assert candidates["heuristic_room"].semantic_type == SVGStructuralType.ROOM
    assert candidates["ambiguous"].semantic_type == SVGStructuralType.UNKNOWN
    assert len(result.open_topologies) == 1
