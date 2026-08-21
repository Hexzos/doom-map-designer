from pathlib import Path

from dmd.importers.svg_spatial_semantics import (
    BoundaryRelation, SemanticCandidateRole, SVGAuthoringMode,
    analyze_svg_spatial_semantics, normalize_svg_color,
)


def _write(tmp_path: Path, body: str, mode: str = "DMD_TEMPLATE") -> Path:
    path = tmp_path / "spatial.svg"
    path.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 200" '
        f'data-dmd-authoring-mode="{mode}">{body}</svg>', encoding="utf-8")
    return path


def test_color_normalization_equivalence():
    values = ["#f00", "#ff0000", "rgb(255,0,0)", "rgb(100%,0%,0%)"]
    assert len({normalize_svg_color(value) for value in values}) == 1


def test_nested_boundaries_are_ambiguous_not_rooms(tmp_path):
    result = analyze_svg_spatial_semantics(_write(tmp_path,
        '<rect id="outer" x="0" y="0" width="100" height="100" fill="none" stroke="#000"/>'
        '<rect id="inner" x="20" y="20" width="30" height="30" fill="none" stroke="#000"/>'))
    assert any(item.relation_type is BoundaryRelation.CONTAINED for item in result.relationships)
    inner = next(item for item in result.candidates if item.footprint.source_svg_element_id == "inner")
    assert inner.role is SemanticCandidateRole.NESTED_STRUCTURAL_BOUNDARY
    assert inner.review_required


def test_identical_ignores_start_and_winding(tmp_path):
    result = analyze_svg_spatial_semantics(_write(tmp_path,
        '<polygon id="a" points="0,0 40,0 40,40 0,40"/>'
        '<polygon id="b" points="40,40 40,0 0,0 0,40"/>'))
    assert result.relationships[0].relation_type is BoundaryRelation.IDENTICAL


def test_metadata_hole_and_solid_visual_hint(tmp_path):
    result = analyze_svg_spatial_semantics(_write(tmp_path,
        '<rect id="room" data-dmd-type="room" x="0" y="0" width="100" height="100" fill="none"/>'
        '<rect id="solid" x="10" y="10" width="20" height="20" fill="#000"/>'
        '<rect id="hole" data-dmd-type="hole" x="50" y="50" width="20" height="20" fill="none"/>'))
    assert any(item.role is SemanticCandidateRole.SOLID for item in result.candidates)
    assert len(result.hole_candidates) == 1
    assert result.hole_candidates[0].classification_source == "EXPLICIT_METADATA"


def test_red_open_marker_and_metadata_priority(tmp_path):
    result = analyze_svg_spatial_semantics(_write(tmp_path,
        '<line id="gap" data-dmd-type="opening-marker" x1="0" y1="0" x2="10" y2="0" stroke="rgb(100%,0%,0%)"/>'
        '<rect id="solid" data-dmd-type="solid" x="20" y="20" width="20" height="20" fill="red"/>'))
    assert any(item.role is SemanticCandidateRole.OPENING_MARKER for item in result.opening_candidates)
    solid = next(item for item in result.candidates if item.id.endswith("fp000"))
    assert solid.role is SemanticCandidateRole.SOLID
    assert solid.classification_source == "EXPLICIT_METADATA"


def test_generic_black_fill_is_only_low_confidence_unknown(tmp_path):
    result = analyze_svg_spatial_semantics(_write(tmp_path,
        '<rect id="art" x="0" y="0" width="20" height="20" fill="black"/>', "GENERIC_SVG"))
    assert result.authoring_mode is SVGAuthoringMode.GENERIC_SVG
    assert result.candidates[0].role is SemanticCandidateRole.UNKNOWN
    assert result.candidates[0].review_required


def test_deck_regions_assign_without_z_and_handle_ambiguity(tmp_path):
    result = analyze_svg_spatial_semantics(_write(tmp_path,
        '<rect id="l1" data-dmd-type="deck-region" data-dmd-name="L1" x="0" y="0" width="120" height="100" fill="none"/>'
        '<rect id="l2" data-dmd-type="deck-region" data-dmd-name="L2" data-dmd-stack="true" x="60" y="0" width="120" height="100" fill="none"/>'
        '<rect id="room-a" data-dmd-type="room" x="10" y="10" width="20" height="20"/>'
        '<rect id="ambiguous" data-dmd-type="room" x="70" y="10" width="20" height="20"/>'
        '<rect id="override" data-dmd-type="room" data-dmd-deck="L3" x="20" y="50" width="20" height="20"/>'))
    assert len(result.deck_regions) == 2
    assert any(region.stack_hint for region in result.deck_regions)
    candidates = {item.footprint.source_svg_element_id: item for item in result.candidates if item.footprint}
    assert candidates["room-a"].assigned_deck == "L1"
    assert candidates["ambiguous"].review_required
    assert candidates["override"].assigned_deck == "L3"
    assert any(item.code == "DECK_EXPLICIT_OVERRIDE" for item in result.diagnostics)
    assert not hasattr(result.deck_regions[0], "base_z")


def test_reference_legend_group_is_ignored(tmp_path):
    result = analyze_svg_spatial_semantics(_write(tmp_path,
        '<g data-dmd-role="reference"><rect id="legend" x="0" y="0" width="10" height="10" fill="#000"/>'
        '<line id="legend-gap" x1="0" y1="20" x2="10" y2="20" stroke="#f00"/></g>'
        '<rect id="room" data-dmd-type="room" x="30" y="30" width="20" height="20"/>'))
    assert all(item.footprint.source_svg_element_id != "legend" for item in result.candidates if item.footprint)
    assert result.opening_candidates == []


def test_all_boundary_relationships_are_exposed(tmp_path):
    result = analyze_svg_spatial_semantics(_write(tmp_path,
        '<rect id="a" x="0" y="0" width="40" height="40"/>'
        '<rect id="shared" x="40" y="0" width="20" height="40"/>'
        '<rect id="touch" x="60" y="40" width="10" height="10"/>'
        '<rect id="cross" x="30" y="20" width="20" height="40"/>'
        '<rect id="far" x="200" y="100" width="10" height="10"/>'))
    kinds = {item.relation_type for item in result.relationships}
    assert BoundaryRelation.DISJOINT in kinds
    assert BoundaryRelation.TOUCHING in kinds
    assert BoundaryRelation.SHARED_BOUNDARY in kinds
    assert BoundaryRelation.INTERSECTING in kinds


def test_curved_visual_deck_and_partial_containment(tmp_path):
    result = analyze_svg_spatial_semantics(_write(tmp_path,
        '<circle id="curved-deck" cx="80" cy="80" r="70" fill="none" stroke="#0066ff"/>'
        '<rect id="inside" data-dmd-type="room" x="55" y="55" width="20" height="20"/>'
        '<rect id="crossing" data-dmd-type="room" x="135" y="60" width="35" height="35"/>'))
    assert len(result.deck_regions) == 1
    assert result.deck_regions[0].name == "curved-deck"
    assert any(item.code == "DECK_REGION_PARTIAL_CONTAINMENT" for item in result.diagnostics)
