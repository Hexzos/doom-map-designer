from dataclasses import replace
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.importers.svg_importer import SVGDocumentParser
from dmd.importers.svg_limits import SVGImportLimits
from dmd.importers.svg_suitability import (
    Complexity, ElementStatus, ImportStatus, RelationshipType,
    SVGStructuralSuitabilityAnalyzer,
)


FIXTURES = Path(__file__).parent / "fixtures" / "svg"


def report_for(name, limits=None):
    parsed = SVGDocumentParser().parse_file(FIXTURES / name)
    assert parsed.ok, parsed.errors
    return SVGStructuralSuitabilityAnalyzer(limits).analyze(parsed)


def test_simple_supported_document_is_ready_and_gate_is_queryable():
    report = report_for("svg_2_basic.svg")
    assert report.import_status == ImportStatus.READY
    assert report.can_continue
    assert len(report.approved_elements) == 1
    assert not report.review_elements
    assert not report.rejected_elements


def test_irregular_architectural_polygon_is_not_rejected():
    report = report_for("svg_moderate_complexity.svg")
    assert report.import_status != ImportStatus.REJECTED
    assert report.elements[0].status != ElementStatus.UNSUPPORTED


def test_self_intersection_is_rejected_at_element_level_but_allows_partial_document():
    report = report_for("svg_self_intersection.svg")
    bow_tie = next(item for item in report.elements if item.element.id == "bow_tie")
    assert bow_tie.status == ElementStatus.UNSUPPORTED
    assert "SVG_SELF_INTERSECTION" in {item.code for item in bow_tie.diagnostics}
    assert report.import_status == ImportStatus.PARTIAL


def test_partial_overlap_requires_review_without_merging():
    report = report_for("svg_partial_overlap.svg")
    assert report.relationships[0].relationship == RelationshipType.PARTIAL_OVERLAP
    assert report.import_status == ImportStatus.REVIEW_REQUIRED
    assert "SVG_PARTIAL_OVERLAP" in {item.code for item in report.diagnostics}


def test_containment_requires_review_without_assigning_semantics():
    report = report_for("svg_containment.svg")
    assert report.relationships[0].relationship == RelationshipType.CONTAINED
    assert "SVG_CONTAINMENT_AMBIGUITY" in {item.code for item in report.diagnostics}


def test_shared_edge_is_recorded_but_not_invalid():
    report = report_for("svg_shared_edge.svg")
    assert report.relationships[0].relationship == RelationshipType.SHARED_EDGE
    assert report.import_status == ImportStatus.READY
    assert "SVG_SHARED_EDGE" in {item.code for item in report.diagnostics}


def test_identical_geometry_requires_review():
    report = report_for("svg_duplicate_geometry.svg")
    assert report.relationships[0].relationship == RelationshipType.IDENTICAL
    assert report.import_status == ImportStatus.REVIEW_REQUIRED
    assert "SVG_IDENTICAL_OVERLAP" in {item.code for item in report.diagnostics}


def test_outside_viewport_is_warning_not_rejection():
    report = report_for("svg_outside_viewport.svg")
    assert report.import_status == ImportStatus.READY_WITH_WARNINGS
    assert "SVG_OUTSIDE_VIEWPORT" in {item.code for item in report.diagnostics}


def test_transform_aware_relationship_analysis_uses_world_coordinates():
    report = report_for("svg_transformed_overlap.svg")
    assert report.relationships[0].relationship == RelationshipType.PARTIAL_OVERLAP


def test_deep_nesting_produces_controlled_review_diagnostic():
    report = report_for("svg_deep_nesting.svg")
    assert report.import_status == ImportStatus.REVIEW_REQUIRED
    assert "SVG_NESTING_DEPTH_EXCEEDED" in {item.code for item in report.diagnostics}


def test_excessive_synthetic_curves_are_deterministically_rejected():
    limits = replace(SVGImportLimits(), max_curve_commands_soft=8, max_curve_commands=20)
    report = report_for("svg_excessive_illustration.svg", limits)
    assert report.structural_suitability == Complexity.EXCESSIVE
    assert report.import_status == ImportStatus.REJECTED
    assert "SVG_ILLUSTRATION_LIKE_COMPLEXITY" in {item.code for item in report.diagnostics}


def test_analysis_budget_stops_relationship_work_safely():
    source = '<svg>' + ''.join(
        f'<rect id="r{i}" width="100" height="100"/>' for i in range(6)
    ) + '</svg>'
    parsed = SVGDocumentParser().parse_string(source)
    limits = replace(SVGImportLimits(), max_overlap_checks=2)
    report = SVGStructuralSuitabilityAnalyzer(limits).analyze(parsed)
    assert report.statistics.relationship_checks == 2
    assert report.import_status == ImportStatus.REJECTED
    assert "SVG_ANALYSIS_BUDGET_EXCEEDED" in {item.code for item in report.diagnostics}


def test_hard_document_limit_rejects_before_element_analysis():
    source = '<svg>' + ''.join(
        f'<rect id="r{i}" x="{i * 20}" width="10" height="10"/>' for i in range(5)
    ) + '</svg>'
    parsed = SVGDocumentParser().parse_string(source)
    limits = replace(SVGImportLimits(), max_document_elements_soft=3, max_document_elements=4)
    report = SVGStructuralSuitabilityAnalyzer(limits).analyze(parsed)
    assert report.import_status == ImportStatus.REJECTED
    assert report.elements == []


def test_degenerate_duplicate_edge_is_unsupported():
    parsed = SVGDocumentParser().parse_string(
        '<svg><polygon id="bad" points="0,0 10,0 10,0 10,10 0,10"/></svg>')
    report = SVGStructuralSuitabilityAnalyzer().analyze(parsed)
    assert report.elements[0].status == ElementStatus.UNSUPPORTED
    assert "SVG_DEGENERATE_SHAPE" in {item.code for item in report.diagnostics}


def test_reasonable_generic_shape_set_remains_accepted():
    shapes = [
        "0,0 40,0 20,30", "60,0 100,0 100,30 60,30",
        "120,0 160,0 170,30 110,30", "180,0 220,0 210,30 190,30",
        "240,0 280,0 290,20 260,40 230,20",
        "300,0 340,0 350,20 340,40 300,40 290,20",
        "360,0 390,0 410,10 420,40 410,70 390,80 360,70 350,40",
        "0,100 80,100 80,120 30,120 30,180 0,180",
        "100,100 180,100 180,180 160,180 160,125 120,125 120,180 100,180",
        "340,100 355,135 395,135 363,157 375,195 340,172 305,195 317,157 285,135 325,135",
    ]
    source = '<svg viewBox="0 0 600 300">' + ''.join(
        f'<polygon id="shape{i}" points="{points}"/>' for i, points in enumerate(shapes)
    ) + '<circle id="circle" cx="480" cy="50" r="30"/><ellipse id="ellipse" cx="550" cy="150" rx="30" ry="20"/></svg>'
    report = SVGStructuralSuitabilityAnalyzer().analyze(SVGDocumentParser().parse_string(source))
    assert report.import_status in {ImportStatus.READY, ImportStatus.READY_WITH_WARNINGS}
    assert not report.rejected_elements


def test_artboard_metadata_requires_review_and_suggests_export_strategy():
    parsed = SVGDocumentParser().parse_string(
        '<svg data-artboards="2"><rect width="10" height="10"/></svg>')
    report = SVGStructuralSuitabilityAnalyzer().analyze(parsed)
    assert report.import_status == ImportStatus.REVIEW_REQUIRED
    assert "SVG_MULTIPAGE_METADATA" in {item.code for item in report.diagnostics}
    assert any("artboard" in suggestion for suggestion in report.suggestions)


def test_decorative_unsupported_content_is_nonfatal():
    report = report_for("svg_unsupported_elements.svg")
    assert report.import_status == ImportStatus.READY_WITH_WARNINGS
    assert report.can_continue
