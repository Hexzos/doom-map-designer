"""M7.4B nested-boundary and visual-semantic analysis.

This module deliberately produces import candidates, not runtime architectural
objects.  In particular it performs no CSG, Deck construction, Z placement, or
opening materialization.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from math import isclose
from pathlib import Path
import re

from dmd.core.footprint import Footprint2D
from dmd.importers.svg_footprint_converter import SVGImportedFootprint, import_svg_to_footprints
from dmd.importers.svg_importer import SVGDocument, SVGElement, SVGGroup
from dmd.importers.svg_topology_converter import SVGTopologyConversionOptions


EPSILON = 1e-7
Point = tuple[float, float]


class SVGAuthoringMode(str, Enum):
    DMD_TEMPLATE = "DMD_TEMPLATE"
    DMD_TEMPLATE_EXTENDED = "DMD_TEMPLATE_EXTENDED"
    GENERIC_SVG = "GENERIC_SVG"


class BoundaryRelation(str, Enum):
    DISJOINT = "DISJOINT"
    CONTAINED = "CONTAINED"
    TOUCHING = "TOUCHING"
    SHARED_BOUNDARY = "SHARED_BOUNDARY"
    INTERSECTING = "INTERSECTING"
    IDENTICAL = "IDENTICAL"


class VisualSemanticRole(str, Enum):
    STRUCTURAL_BOUNDARY = "STRUCTURAL_BOUNDARY_CANDIDATE"
    SOLID = "SOLID_CANDIDATE"
    OPENING_MARKER = "OPENING_MARKER_CANDIDATE"
    OPENING_REGION = "OPENING_REGION_CANDIDATE"
    ROOM = "ROOM_CANDIDATE"
    DECK_REGION = "DECK_REGION_CANDIDATE"
    STACKED_DECK_REGION = "STACKED_DECK_REGION_CANDIDATE"


class SemanticCandidateRole(str, Enum):
    STRUCTURAL_BOUNDARY = "STRUCTURAL_BOUNDARY_CANDIDATE"
    NESTED_STRUCTURAL_BOUNDARY = "NESTED_STRUCTURAL_BOUNDARY"
    ROOM = "ROOM_CANDIDATE"
    CORRIDOR = "CORRIDOR_CANDIDATE"
    SOLID = "SOLID_CANDIDATE"
    HOLE = "HOLE_CANDIDATE"
    OPENING_MARKER = "OPENING_MARKER_CANDIDATE"
    OPENING_REGION = "OPENING_REGION_CANDIDATE"
    DECK_REGION = "DECK_REGION_CANDIDATE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class NormalizedColor:
    red: int
    green: int
    blue: int
    alpha: int = 255


_NAMED_COLORS = {"black": "#000000", "red": "#ff0000", "cyan": "#00ffff",
                 "blue": "#0000ff", "purple": "#800080", "none": "none"}


def normalize_svg_color(value: str | None) -> NormalizedColor | None:
    """Normalize the M7.4B base-color subset without compositing appearance."""
    if value is None:
        return None
    raw = value.strip().lower()
    raw = _NAMED_COLORS.get(raw, raw)
    if raw in {"", "none", "transparent", "currentcolor", "inherit"}:
        return None
    if re.fullmatch(r"#[0-9a-f]{3,4}", raw):
        values = [int(char * 2, 16) for char in raw[1:]]
        return NormalizedColor(*values[:3], values[3] if len(values) == 4 else 255)
    if re.fullmatch(r"#[0-9a-f]{6}([0-9a-f]{2})?", raw):
        values = [int(raw[index:index + 2], 16) for index in range(1, len(raw), 2)]
        return NormalizedColor(*values[:3], values[3] if len(values) == 4 else 255)
    match = re.fullmatch(r"rgba?\((.*)\)", raw)
    if match:
        parts = [part.strip() for part in match.group(1).split(",")]
        if len(parts) not in {3, 4}:
            return None
        try:
            rgb = [round(float(part[:-1]) * 2.55) if part.endswith("%") else round(float(part))
                   for part in parts[:3]]
            alpha = 255
            if len(parts) == 4:
                alpha = round(float(parts[3][:-1]) * 2.55) if parts[3].endswith("%") \
                    else round(float(parts[3]) * 255)
        except ValueError:
            return None
        if any(channel < 0 or channel > 255 for channel in (*rgb, alpha)):
            return None
        return NormalizedColor(*rgb, alpha)
    return None


@dataclass(frozen=True)
class DMDVisualSemanticProfile:
    structural_stroke: NormalizedColor = NormalizedColor(0, 0, 0)
    solid_fill: NormalizedColor = NormalizedColor(0, 0, 0)
    opening_color: NormalizedColor = NormalizedColor(255, 0, 0)
    room_fill: NormalizedColor = NormalizedColor(0, 255, 255)
    deck_region_color: NormalizedColor = NormalizedColor(0, 102, 255)
    stacked_deck_region_color: NormalizedColor = NormalizedColor(138, 43, 226)

    def roles(self, stroke: str | None, fill: str | None, closed: bool) -> tuple[VisualSemanticRole, ...]:
        stroke_color, fill_color = normalize_svg_color(stroke), normalize_svg_color(fill)
        roles: list[VisualSemanticRole] = []
        if stroke_color == self.structural_stroke:
            roles.append(VisualSemanticRole.STRUCTURAL_BOUNDARY)
        if fill_color == self.solid_fill and closed:
            roles.append(VisualSemanticRole.SOLID)
        if stroke_color == self.opening_color:
            roles.append(VisualSemanticRole.OPENING_MARKER)
        if fill_color == self.opening_color and closed:
            roles.append(VisualSemanticRole.OPENING_REGION)
        if fill_color == self.room_fill and closed:
            roles.append(VisualSemanticRole.ROOM)
        if stroke_color == self.deck_region_color or fill_color == self.deck_region_color:
            roles.append(VisualSemanticRole.DECK_REGION)
        if stroke_color == self.stacked_deck_region_color or fill_color == self.stacked_deck_region_color:
            roles.append(VisualSemanticRole.STACKED_DECK_REGION)
        return tuple(roles)


@dataclass(frozen=True)
class SpatialSemanticDiagnostic:
    code: str
    message: str
    object_id: str | None = None


@dataclass(frozen=True)
class SemanticSpatialRelation:
    first_id: str
    second_id: str
    relation_type: BoundaryRelation
    classification_source: str = "EVALUATED_PRODUCTION_TOPOLOGY"
    confidence: str = "HIGH"
    diagnostics: tuple[str, ...] = ()


@dataclass
class ContainmentNode:
    boundary_id: str
    parent_id: str | None = None
    children: list[str] = field(default_factory=list)
    depth: int = 0
    relation: BoundaryRelation | None = None
    semantic_hint: SemanticCandidateRole | None = None


@dataclass
class BoundarySemanticCandidate:
    id: str
    footprint: SVGImportedFootprint | None
    role: SemanticCandidateRole
    classification_source: str
    confidence: str
    review_required: bool
    visual_hints: tuple[VisualSemanticRole, ...] = ()
    metadata: dict[str, str] = field(default_factory=dict)
    diagnostics: list[SpatialSemanticDiagnostic] = field(default_factory=list)
    assigned_deck: str | None = None


@dataclass
class DeckRegionCandidate:
    id: str
    name: str
    footprint: SVGImportedFootprint
    stack_hint: bool = False
    deck_index: int | None = None
    contained_object_ids: list[str] = field(default_factory=list)
    relationships: list[SemanticSpatialRelation] = field(default_factory=list)
    review_required: bool = False


@dataclass
class SVGSpatialSemanticResult:
    authoring_mode: SVGAuthoringMode
    relationships: list[SemanticSpatialRelation] = field(default_factory=list)
    containment_nodes: dict[str, ContainmentNode] = field(default_factory=dict)
    candidates: list[BoundarySemanticCandidate] = field(default_factory=list)
    opening_candidates: list[BoundarySemanticCandidate] = field(default_factory=list)
    hole_candidates: list[BoundarySemanticCandidate] = field(default_factory=list)
    deck_regions: list[DeckRegionCandidate] = field(default_factory=list)
    diagnostics: list[SpatialSemanticDiagnostic] = field(default_factory=list)


def _points(imported: SVGImportedFootprint) -> tuple[Point, ...]:
    return tuple((vertex.x, vertex.y) for vertex in imported.footprint.vertices)


def _area(points: tuple[Point, ...]) -> float:
    return abs(sum(points[i][0] * points[(i + 1) % len(points)][1] -
                   points[(i + 1) % len(points)][0] * points[i][1]
                   for i in range(len(points))) / 2)


def _cross(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on(point: Point, a: Point, b: Point) -> bool:
    return abs(_cross(a, b, point)) <= EPSILON and min(a[0], b[0]) - EPSILON <= point[0] <= max(a[0], b[0]) + EPSILON and min(a[1], b[1]) - EPSILON <= point[1] <= max(a[1], b[1]) + EPSILON


def _edges(points: tuple[Point, ...]):
    return [(points[i], points[(i + 1) % len(points)]) for i in range(len(points))]


def _proper(a: Point, b: Point, c: Point, d: Point) -> bool:
    return _cross(a, b, c) * _cross(a, b, d) < -EPSILON and _cross(c, d, a) * _cross(c, d, b) < -EPSILON


def _shared(a: Point, b: Point, c: Point, d: Point) -> bool:
    if abs(_cross(a, b, c)) > EPSILON or abs(_cross(a, b, d)) > EPSILON:
        return False
    axis = 0 if abs(b[0] - a[0]) >= abs(b[1] - a[1]) else 1
    one, two = sorted((a[axis], b[axis])), sorted((c[axis], d[axis]))
    return min(one[1], two[1]) - max(one[0], two[0]) > EPSILON


def _inside(point: Point, polygon: tuple[Point, ...], boundary: bool = True) -> bool:
    if any(_on(point, *edge) for edge in _edges(polygon)):
        return boundary
    x, y = point
    result = False
    for a, b in _edges(polygon):
        if (a[1] > y) != (b[1] > y) and x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]:
            result = not result
    return result


def _identical(first: tuple[Point, ...], second: tuple[Point, ...]) -> bool:
    if len(first) != len(second):
        return False
    for candidate in (second, tuple(reversed(second))):
        for offset in range(len(candidate)):
            rotated = candidate[offset:] + candidate[:offset]
            if all(isclose(a[0], b[0], abs_tol=EPSILON) and isclose(a[1], b[1], abs_tol=EPSILON)
                   for a, b in zip(first, rotated)):
                return True
    return False


def classify_boundary_relation(first: Footprint2D, second: Footprint2D) -> BoundaryRelation:
    a = tuple((v.x, v.y) for v in first.vertices)
    b = tuple((v.x, v.y) for v in second.vertices)
    if _identical(a, b):
        return BoundaryRelation.IDENTICAL
    proper = any(_proper(*one, *two) for one in _edges(a) for two in _edges(b))
    if proper:
        return BoundaryRelation.INTERSECTING
    shared = any(_shared(*one, *two) for one in _edges(a) for two in _edges(b))
    touching = any(any((_on(one[0], *two), _on(one[1], *two), _on(two[0], *one), _on(two[1], *one)))
                   for one in _edges(a) for two in _edges(b))
    if shared:
        return BoundaryRelation.SHARED_BOUNDARY
    if touching:
        return BoundaryRelation.TOUCHING
    if all(_inside(point, b, False) for point in a) or all(_inside(point, a, False) for point in b):
        return BoundaryRelation.CONTAINED
    return BoundaryRelation.DISJOINT


def _element_map(document: SVGDocument) -> dict[str, SVGElement]:
    result: dict[str, SVGElement] = {}
    def visit(group: SVGGroup):
        result.update({item.id: item for item in group.elements if item.id})
        for child in group.groups:
            visit(child)
    result.update({item.id: item for item in document.elements if item.id})
    for group in document.groups:
        visit(group)
    return result


def _style(element: SVGElement | None, name: str) -> str | None:
    if element is None:
        return None
    if name in element.attributes:
        return element.attributes[name]
    for declaration in element.attributes.get("style", "").split(";"):
        key, separator, value = declaration.partition(":")
        if separator and key.strip().lower() == name:
            return value.strip()
    return None


def _mode(document: SVGDocument) -> SVGAuthoringMode:
    raw = document.attributes.get("data-dmd-authoring-mode") or document.attributes.get("data-dmd-profile")
    if raw:
        normalized = raw.strip().upper().replace("-", "_")
        if normalized in SVGAuthoringMode.__members__:
            return SVGAuthoringMode[normalized]
    return SVGAuthoringMode.GENERIC_SVG


class SVGSpatialSemanticAnalyzer:
    def __init__(self, profile: DMDVisualSemanticProfile | None = None, max_depth: int = 32):
        if max_depth < 1:
            raise ValueError("max_depth must be positive")
        self.profile = profile or DMDVisualSemanticProfile()
        self.max_depth = max_depth

    def analyze(self, path: str | Path) -> SVGSpatialSemanticResult:
        # Relationship ambiguity is precisely what this stage resolves, so it
        # must receive suitability-approved REVIEW elements as candidates too.
        pipeline = import_svg_to_footprints(
            path, SVGTopologyConversionOptions(allow_review_elements=True))
        document = pipeline.parse_result.document
        if document is None or pipeline.footprint_result is None:
            result = SVGSpatialSemanticResult(SVGAuthoringMode.GENERIC_SVG)
            result.diagnostics.append(SpatialSemanticDiagnostic("SVG_SPATIAL_ANALYSIS_UNAVAILABLE", "; ".join(pipeline.parse_result.errors)))
            return result
        mode = _mode(document)
        result = SVGSpatialSemanticResult(mode)
        elements = _element_map(document)
        footprints = [item for item in pipeline.footprint_result.footprints
                      if not any(metadata.get("data-dmd-role", "").strip().lower() == "reference"
                                 for metadata in item.group_metadata)]
        by_id = {item.footprint_id: item for item in footprints}
        for i, first in enumerate(footprints):
            for second in footprints[i + 1:]:
                relation = classify_boundary_relation(first.footprint, second.footprint)
                result.relationships.append(SemanticSpatialRelation(first.footprint_id, second.footprint_id, relation))
                code = {BoundaryRelation.CONTAINED: "NESTED_BOUNDARY_DETECTED", BoundaryRelation.IDENTICAL: "IDENTICAL_BOUNDARY_DETECTED", BoundaryRelation.INTERSECTING: "BOUNDARY_INTERSECTION"}.get(relation)
                if code:
                    result.diagnostics.append(SpatialSemanticDiagnostic(code, f"{first.footprint_id} / {second.footprint_id}: {relation.value}."))

        parents: dict[str, str] = {}
        for child in footprints:
            containers = [candidate for candidate in footprints if candidate is not child and
                          all(_inside(point, _points(candidate), False) for point in _points(child))]
            if containers:
                parents[child.footprint_id] = min(containers, key=lambda item: _area(_points(item))).footprint_id
        for item in footprints:
            result.containment_nodes[item.footprint_id] = ContainmentNode(item.footprint_id, parents.get(item.footprint_id))
        for child_id, parent_id in parents.items():
            result.containment_nodes[parent_id].children.append(child_id)
        for node in result.containment_nodes.values():
            seen: set[str] = set()
            cursor = node
            while cursor.parent_id:
                if cursor.parent_id in seen or node.depth >= self.max_depth:
                    node.semantic_hint = SemanticCandidateRole.UNKNOWN
                    result.diagnostics.append(SpatialSemanticDiagnostic("CONTAINMENT_DEPTH_LIMIT", "Containment depth safety limit reached.", node.boundary_id))
                    break
                seen.add(cursor.parent_id)
                node.depth += 1
                cursor = result.containment_nodes[cursor.parent_id]
            node.relation = BoundaryRelation.CONTAINED if node.parent_id else None

        for imported in footprints:
            element = elements.get(imported.source_svg_element_id or "")
            hints = self.profile.roles(_style(element, "stroke"), _style(element, "fill"), True)
            explicit = imported.metadata.get("data-dmd-type", "").strip().lower()
            role_map = {"room": SemanticCandidateRole.ROOM, "corridor": SemanticCandidateRole.CORRIDOR,
                        "solid": SemanticCandidateRole.SOLID, "hole": SemanticCandidateRole.HOLE,
                        "deck-region": SemanticCandidateRole.DECK_REGION,
                        "opening": SemanticCandidateRole.OPENING_REGION,
                        "opening-region": SemanticCandidateRole.OPENING_REGION}
            source = "EXPLICIT_METADATA" if explicit else "VISUAL_PROFILE"
            role = role_map.get(explicit)
            if role is None and mode is not SVGAuthoringMode.GENERIC_SVG:
                if VisualSemanticRole.STACKED_DECK_REGION in hints or VisualSemanticRole.DECK_REGION in hints:
                    role = SemanticCandidateRole.DECK_REGION
                elif VisualSemanticRole.OPENING_REGION in hints:
                    role = SemanticCandidateRole.OPENING_REGION
                elif VisualSemanticRole.SOLID in hints and result.containment_nodes[imported.footprint_id].parent_id:
                    role = SemanticCandidateRole.SOLID
                elif VisualSemanticRole.ROOM in hints:
                    role = SemanticCandidateRole.ROOM
                elif VisualSemanticRole.STRUCTURAL_BOUNDARY in hints:
                    role = SemanticCandidateRole.NESTED_STRUCTURAL_BOUNDARY if result.containment_nodes[imported.footprint_id].parent_id else SemanticCandidateRole.STRUCTURAL_BOUNDARY
            if role is None:
                role, source = SemanticCandidateRole.UNKNOWN, "GEOMETRY_CONTEXT"
            conflict = bool(explicit and hints and role not in {SemanticCandidateRole.DECK_REGION} and
                            ((VisualSemanticRole.OPENING_REGION in hints) != (role == SemanticCandidateRole.OPENING_REGION)))
            review = role in {SemanticCandidateRole.UNKNOWN, SemanticCandidateRole.NESTED_STRUCTURAL_BOUNDARY} or conflict
            candidate = BoundarySemanticCandidate(imported.footprint_id, imported, role, source,
                "HIGH" if explicit else "MEDIUM" if mode is not SVGAuthoringMode.GENERIC_SVG else "LOW",
                review, hints, dict(imported.metadata))
            if hints:
                candidate.diagnostics.append(SpatialSemanticDiagnostic("VISUAL_SEMANTIC_HINT", ", ".join(item.value for item in hints), candidate.id))
            if conflict:
                candidate.diagnostics.append(SpatialSemanticDiagnostic("VISUAL_SEMANTIC_CONFLICT", "Explicit metadata remains authoritative over a conflicting visual hint.", candidate.id))
            if role == SemanticCandidateRole.HOLE:
                candidate.diagnostics.append(SpatialSemanticDiagnostic("HOLE_CANDIDATE_DETECTED", "Hole intent preserved without CSG subtraction.", candidate.id)); result.hole_candidates.append(candidate)
            if role == SemanticCandidateRole.OPENING_REGION:
                candidate.diagnostics.append(SpatialSemanticDiagnostic("OPENING_HINT_DETECTED", "Opening region preserved without runtime materialization.", candidate.id)); result.opening_candidates.append(candidate)
            if role == SemanticCandidateRole.SOLID:
                candidate.diagnostics.append(SpatialSemanticDiagnostic("SOLID_HINT_DETECTED", "Contained Solid candidate detected.", candidate.id))
            result.candidates.append(candidate)
            result.containment_nodes[imported.footprint_id].semantic_hint = role

        self._open_markers(pipeline.footprint_result.open_topologies, elements, mode, result)
        self._deck_regions(by_id, result)
        result.diagnostics.extend(diagnostic for candidate in result.candidates for diagnostic in candidate.diagnostics)
        return result

    def _open_markers(self, topologies, elements, mode, result):
        for topology in topologies:
            if any(metadata.get("data-dmd-role", "").strip().lower() == "reference"
                   for metadata in topology.group_metadata):
                continue
            element = elements.get(topology.source_element_id or "")
            hints = self.profile.roles(_style(element, "stroke"), _style(element, "fill"), False)
            explicit = topology.metadata.get("data-dmd-type", "").strip().lower() in {"opening", "opening-marker", "gap"}
            visual = mode is not SVGAuthoringMode.GENERIC_SVG and VisualSemanticRole.OPENING_MARKER in hints
            if explicit or visual:
                candidate = BoundarySemanticCandidate(topology.topology_id, None, SemanticCandidateRole.OPENING_MARKER,
                    "EXPLICIT_METADATA" if explicit else "VISUAL_PROFILE", "HIGH" if explicit else "MEDIUM", False,
                    hints, dict(topology.metadata), [SpatialSemanticDiagnostic("OPENING_HINT_DETECTED", "Open marker preserved; no gap repair or Door creation performed.", topology.topology_id)])
                result.opening_candidates.append(candidate); result.candidates.append(candidate)

    def _deck_regions(self, by_id, result):
        candidate_by_id = {candidate.id: candidate for candidate in result.candidates}
        for candidate in result.candidates:
            if candidate.role != SemanticCandidateRole.DECK_REGION or candidate.footprint is None:
                continue
            metadata = candidate.metadata
            stack = metadata.get("data-dmd-stack", "").lower() in {"true", "1", "yes"} or VisualSemanticRole.STACKED_DECK_REGION in candidate.visual_hints
            raw_index = metadata.get("data-dmd-deck-index")
            try:
                deck_index = int(raw_index) if raw_index is not None else None
            except ValueError:
                deck_index = None; candidate.review_required = True
            region = DeckRegionCandidate(candidate.id, metadata.get("data-dmd-name") or candidate.footprint.source_svg_element_id or candidate.id, candidate.footprint, stack, deck_index)
            result.deck_regions.append(region)
            result.diagnostics.append(SpatialSemanticDiagnostic("DECK_REGION_DETECTED", f"Deck Region {region.name} detected without runtime Deck or Z.", region.id))
            if stack:
                result.diagnostics.append(SpatialSemanticDiagnostic("DECK_STACK_HINT_DETECTED", "Stack hint preserved; vertical resolution is deferred.", region.id))
        structural = [candidate for candidate in result.candidates if candidate.footprint and candidate.role != SemanticCandidateRole.DECK_REGION]
        for candidate in structural:
            explicit = candidate.metadata.get("data-dmd-deck")
            full, partial = [], []
            points = _points(candidate.footprint)
            for region in result.deck_regions:
                envelope = _points(region.footprint)
                count = sum(_inside(point, envelope) for point in points)
                if count == len(points): full.append(region)
                elif count or classify_boundary_relation(candidate.footprint.footprint,
                                                          region.footprint.footprint) in {
                        BoundaryRelation.INTERSECTING, BoundaryRelation.TOUCHING,
                        BoundaryRelation.SHARED_BOUNDARY}:
                    partial.append(region)
            if explicit:
                candidate.assigned_deck = explicit
                if full and all(region.name != explicit for region in full):
                    result.diagnostics.append(SpatialSemanticDiagnostic("DECK_EXPLICIT_OVERRIDE", "Explicit object Deck overrides envelope inference.", candidate.id))
            elif len(full) == 1:
                candidate.assigned_deck = full[0].name; full[0].contained_object_ids.append(candidate.id)
            elif len(full) > 1:
                candidate.review_required = True
                result.diagnostics.append(SpatialSemanticDiagnostic("DECK_REGION_AMBIGUOUS_ASSIGNMENT", "Object is fully contained by competing Deck Regions.", candidate.id))
            if partial:
                candidate.review_required = True
                result.diagnostics.append(SpatialSemanticDiagnostic("DECK_REGION_PARTIAL_CONTAINMENT", "Object crosses a Deck Region boundary; geometry was not clipped.", candidate.id))
        for i, first in enumerate(result.deck_regions):
            for second in result.deck_regions[i + 1:]:
                relation = classify_boundary_relation(first.footprint.footprint, second.footprint.footprint)
                spatial = SemanticSpatialRelation(first.id, second.id, relation)
                first.relationships.append(spatial); second.relationships.append(spatial)
                if relation == BoundaryRelation.INTERSECTING:
                    result.diagnostics.append(SpatialSemanticDiagnostic("DECK_REGION_OVERLAP", "Overlapping Deck Regions preserved for future vertical resolution."))


def analyze_svg_spatial_semantics(path: str | Path, profile: DMDVisualSemanticProfile | None = None,
                                  max_depth: int = 32) -> SVGSpatialSemanticResult:
    return SVGSpatialSemanticAnalyzer(profile, max_depth).analyze(path)
