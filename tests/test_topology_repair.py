from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.core.bevel import BevelDefinition, BevelMode, apply_bevel
from dmd.core.boundary import BoundaryPath, BoundaryPoint, LinearSegment
from dmd.core.footprint import Footprint2D, Vertex
from dmd.core.topology_repair import (
    GapIntent, RepairConfidence, RepairType, TopologyDraft,
    TopologyGapAnalyzer, TopologyToleranceSettings, require_extrusion_safe,
)
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.importers.svg_suitability import SVGStructuralSuitabilityAnalyzer
from dmd.importers.svg_topology_converter import SVGTopologyConversionOptions, SVGTopologyConverter


FIXTURES = Path(__file__).parent / "fixtures" / "svg"


def point(name, x, y):
    return BoundaryPoint(name, x, y)


def segment(name, start, end):
    return LinearSegment(name, start, end)


def rectangle_gap(dx=.2, dy=.2):
    a, b = point("a", 0, 0), point("b", 100 - dx, 0)
    c, d, e = point("c", 100, dy), point("d", 100, 100), point("e", 0, 100)
    return TopologyDraft("rectangle", [
        segment("bottom", a, b), segment("right", c, d),
        segment("top", d, e), segment("left", e, a),
    ])


def analyze(draft, auto=True, **settings):
    return TopologyGapAnalyzer(TopologyToleranceSettings(**settings)).analyze(draft, auto)


def test_micro_gap_uses_high_confidence_axis_intersection():
    draft = rectangle_gap()
    report = analyze(draft)
    gap = report.gaps[0]
    assert gap.classification is GapIntent.LIKELY_ACCIDENTAL
    assert gap.confidence is RepairConfidence.HIGH
    assert gap.repair_proposal.repair_type is RepairType.AXIS_INTERSECTION
    assert gap.repair_proposal.target_point.x == pytest.approx(100)
    assert gap.repair_proposal.target_point.y == pytest.approx(0)
    assert report.extrusion_safe


def test_exact_snap_and_collinear_gap_have_distinct_repair_types():
    tiny = TopologyDraft("snap", [
        segment("a", point("a0", 0, 0), point("a1", 64, 0)),
        segment("b", point("b0", 64 + 1e-10, 1e-10), point("b1", 64, 64)),
        segment("c", point("b1", 64, 64), point("a0", 0, 0)),
    ])
    assert analyze(tiny).gaps[0].repair_proposal.repair_type is RepairType.EXACT_SNAP
    collinear = TopologyDraft("line", [
        segment("a", point("a", 0, 0), point("b", 50, 0)),
        segment("b", point("c", 50.5, 0), point("d", 100, 0)),
        segment("c", point("d", 100, 0), point("e", 100, 50)),
        segment("d", point("e", 100, 50), point("a", 0, 0)),
    ])
    assert analyze(collinear).gaps[0].repair_proposal.repair_type is RepairType.COLLINEAR_GAP


def test_rhombus_gap_uses_generic_angular_intersection():
    a, b = point("a", 0, 50), point("b", 49.8, .2)
    c, d, e = point("c", 50.2, .2), point("d", 100, 50), point("e", 50, 100)
    draft = TopologyDraft("rhombus", [
        segment("s0", a, b), segment("s1", c, d),
        segment("s2", d, e), segment("s3", e, a),
    ])
    proposal = analyze(draft).gaps[0].repair_proposal
    assert proposal.repair_type is RepairType.ANGULAR_INTERSECTION
    assert proposal.target_point.x == pytest.approx(50)
    assert proposal.target_point.y == pytest.approx(0)


def test_large_gap_is_preserved_as_opening_candidate():
    draft = rectangle_gap(64, 0)
    report = analyze(draft, opening_threshold=48)
    gap = report.gaps[0]
    assert gap.classification is GapIntent.LIKELY_INTENTIONAL
    assert gap.opening_candidate is not None
    assert not report.extrusion_safe


def test_explicit_opening_metadata_has_priority():
    draft = rectangle_gap()
    draft.metadata["data-dmd-type"] = "opening"
    gap = analyze(draft).gaps[0]
    assert gap.classification is GapIntent.EXPLICIT_OPENING
    assert gap.repair_proposal is None
    assert gap.opening_candidate is not None


def test_multiple_plausible_targets_are_ambiguous_without_mutation():
    draft = rectangle_gap()
    analyzer = TopologyGapAnalyzer()
    gap = analyzer.detector.detect(draft)[0]
    gap.candidate_count = 2
    proposal = analyzer.continuity.proposal(draft, gap)
    analyzer.classifier.classify(draft, gap, proposal)
    assert gap.classification is GapIntent.AMBIGUOUS
    assert gap.confidence is RepairConfidence.LOW


def test_grid_and_dominant_pattern_are_evidence_not_forced_snapping():
    report = analyze(rectangle_gap())
    reasons = report.gaps[0].repair_proposal.reason_codes
    assert "GRID_SUPPORT" in reasons
    assert "DOMINANT_COORDINATE" in reasons
    off_grid = Footprint2D(vertices=[
        Vertex("a", .3, .7), Vertex("b", 91.2, 4.4),
        Vertex("c", 85.1, 77.7), Vertex("d", 3.8, 69.2),
    ])
    draft = TopologyDraft.from_footprint("off-grid", off_grid)
    before = [(v.x, v.y) for v in off_grid.ordered_vertices]
    report = analyze(draft)
    assert not report.gaps
    assert [(v.x, v.y) for v in report.repaired_footprint.ordered_vertices] == before


def test_failed_repair_rolls_back_zero_length_geometry():
    a = point("a", 0, 0)
    draft = TopologyDraft("collapse", [
        segment("tiny", a, point("b", 0.1, 0)),
        segment("next", point("c", -.1, 0), point("d", 50, 0)),
        segment("return", point("d", 50, 0), a),
    ])
    original = list(draft.segments)
    report = analyze(draft)
    assert report.repaired_footprint is None
    assert draft.segments == original
    assert all(gap.classification in {GapIntent.AMBIGUOUS, GapIntent.UNREPAIRABLE}
               for gap in report.gaps)


def test_repair_that_would_preserve_self_intersection_rolls_back():
    points = [
        point("a", 0, .2), point("b", 100, 100), point("c", 0, 100),
        point("d", 100, 0), point("e", 0, 0),
    ]
    draft = TopologyDraft("crossing", [
        segment(f"s{i}", points[i], points[i + 1])
        for i in range(len(points) - 1)
    ])
    original = list(draft.segments)
    report = analyze(draft)
    assert draft.segments == original
    assert report.repaired_footprint is None
    assert any("GAP_REPAIR_VALIDATION_FAILED" in {item.code for item in gap.diagnostics}
               for gap in report.gaps)


def test_active_bevel_conflict_preserves_definition():
    footprint = Footprint2D(vertices=[
        Vertex("v0", 0, 0), Vertex("v1", 128, 0),
        Vertex("v2", 128, 128), Vertex("v3", 0, 128),
    ])
    path = BoundaryPath.from_footprint("beveled", footprint)
    apply_bevel(path, BevelDefinition("b", "v1", BevelMode.CHAMFER, 16))
    draft = TopologyDraft.from_boundary_path(path)
    draft.segments[0] = segment("e0", draft.segments[0].start, point("v1", 127.8, 0))
    gap = analyze(draft).gaps[0]
    assert gap.classification is GapIntent.AMBIGUOUS
    assert "GAP_BEVEL_CONFLICT" in {item.code for item in gap.diagnostics}
    assert path.bevel_definitions[0].id == "b"


def test_unresolved_room_gap_blocks_pre_extrusion():
    report = analyze(rectangle_gap(64, 0))
    with pytest.raises(ValueError, match="block safe"):
        require_extrusion_safe(report)


def test_tiny_gap_repairs_while_large_gap_is_preserved():
    a, b, c, d, e, f = (
        point("a", 0, 0), point("b", 99.8, 0), point("c", 100, .2),
        point("d", 100, 100), point("e", 64, 100), point("f", 0, 100),
    )
    draft = TopologyDraft("mixed", [
        segment("s0", a, b), segment("s1", c, d),
        segment("s2", d, e), segment("s3", point("gap-large", 0, 100), a),
    ])
    report = analyze(draft)
    assert {gap.classification for gap in report.gaps} == {
        GapIntent.LIKELY_ACCIDENTAL, GapIntent.LIKELY_INTENTIONAL,
    }
    assert len(report.repair_records) == 1
    assert report.repaired_footprint is None


def test_svg_topology_adapter_records_source_unchanged():
    parsed = SVGDocumentParser().parse_file(FIXTURES / "svg_m71b_micro_gap.svg")
    report = SVGStructuralSuitabilityAnalyzer().analyze(parsed)
    converted = SVGTopologyConverter(SVGTopologyConversionOptions(allow_review_elements=True)).convert(report)
    draft = TopologyDraft.from_svg_topology(converted.converted_objects[0], closed_expected=True)
    result = analyze(draft)
    assert draft.source_svg_unchanged
    assert result.gaps[0].classification is GapIntent.LIKELY_ACCIDENTAL
