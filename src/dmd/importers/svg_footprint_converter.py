"""M6.3 adapter from M6.2 production topology to Footprint2D."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import hypot, isfinite
from pathlib import Path
import re

from dmd.core.footprint import Edge, Footprint2D, Vertex
from dmd.importers.svg_importer import SVGDocumentParser, SVGParseResult
from dmd.importers.svg_suitability import (
    SVGCompatibilityReport, SVGRelationship, SVGStructuralSuitabilityAnalyzer,
)
from dmd.importers.svg_topology_converter import (
    SVGGeometryConversionResult, SVGTopologyConversionOptions,
    SVGTopologyConverter, SVGTopologyObject,
)


EPSILON = 1e-8


@dataclass(frozen=True)
class SVGFootprintDiagnostic:
    code: str
    message: str
    topology_id: str | None = None
    footprint_id: str | None = None


@dataclass
class SVGImportedFootprint:
    footprint_id: str
    footprint: Footprint2D
    source_svg_element_id: str | None
    source_svg_element_type: str
    source_group_path: tuple[str, ...]
    source_topology_id: str
    metadata: dict[str, str]
    diagnostics: list[SVGFootprintDiagnostic] = field(default_factory=list)
    group_metadata: tuple[dict[str, str], ...] = ()


@dataclass(frozen=True)
class SVGFootprintRelationship:
    first_footprint_id: str
    second_footprint_id: str
    relationship: str
    first_source_element_id: str
    second_source_element_id: str


@dataclass
class SVGFootprintConversionResult:
    footprints: list[SVGImportedFootprint] = field(default_factory=list)
    open_topologies: list[SVGTopologyObject] = field(default_factory=list)
    deferred: list[SVGTopologyObject] = field(default_factory=list)
    rejected: list[SVGTopologyObject] = field(default_factory=list)
    relationships: list[SVGFootprintRelationship] = field(default_factory=list)
    warnings: list[SVGFootprintDiagnostic] = field(default_factory=list)
    errors: list[SVGFootprintDiagnostic] = field(default_factory=list)


@dataclass
class SVGToFootprintsPipelineResult:
    parse_result: SVGParseResult
    compatibility_report: SVGCompatibilityReport | None
    topology_result: SVGGeometryConversionResult | None
    footprint_result: SVGFootprintConversionResult | None

    @property
    def footprints(self) -> list[SVGImportedFootprint]:
        return self.footprint_result.footprints if self.footprint_result else []

    @property
    def open_topologies(self) -> list[SVGTopologyObject]:
        return self.footprint_result.open_topologies if self.footprint_result else []


def _footprint_id(topology_id: str) -> str:
    replaced = re.sub(r"_t(\d+)$", r"_fp\1", topology_id)
    return replaced if replaced != topology_id else f"{topology_id}_fp000"


def _ordered_loop(topology: SVGTopologyObject) -> tuple[list[Vertex], list[Edge]]:
    if not topology.closed:
        raise ValueError("Open topology is not eligible for Footprint2D")
    vertices = topology.vertices
    edges = topology.edges
    if len(vertices) < 3:
        raise ValueError("Closed topology requires at least 3 Vertices")
    vertex_map = {vertex.id: vertex for vertex in vertices}
    if len(vertex_map) != len(vertices):
        raise ValueError("Closed topology contains duplicate Vertex IDs")
    if len(edges) != len(vertices):
        raise ValueError("Closed topology Edge count does not match Vertex count")
    outgoing: dict[str, Edge] = {}
    incoming: dict[str, int] = {vertex.id: 0 for vertex in vertices}
    for edge in edges:
        if edge.start_vertex_id not in vertex_map or edge.end_vertex_id not in vertex_map:
            raise ValueError("Edge references an unknown Vertex")
        if edge.start_vertex_id in outgoing:
            raise ValueError("Vertex has multiple outgoing Edges")
        outgoing[edge.start_vertex_id] = edge
        incoming[edge.end_vertex_id] += 1
    if set(outgoing) != set(vertex_map) or any(count != 1 for count in incoming.values()):
        raise ValueError("Closed topology does not form one continuous loop")
    ordered_vertices: list[Vertex] = []
    ordered_edges: list[Edge] = []
    start_id = vertices[0].id
    current_id = start_id
    visited: set[str] = set()
    for _ in range(len(edges)):
        if current_id in visited:
            raise ValueError("Closed topology contains a disconnected Edge loop")
        visited.add(current_id)
        ordered_vertices.append(vertex_map[current_id])
        edge = outgoing[current_id]
        ordered_edges.append(edge)
        current_id = edge.end_vertex_id
    if current_id != start_id or len(visited) != len(vertices):
        raise ValueError("Closed topology is missing its closing Edge")
    return ordered_vertices, ordered_edges


def _reject_duplicate_positions(vertices: list[Vertex], tolerance: float):
    for first_index, first in enumerate(vertices):
        for second in vertices[first_index + 1:]:
            if hypot(first.x - second.x, first.y - second.y) <= tolerance:
                raise ValueError("Closed topology contains duplicate Vertex positions")


def _reverse_loop(vertices: list[Vertex], edges: list[Edge]) -> tuple[list[Vertex], list[Edge]]:
    for edge in edges:
        edge.start_vertex_id, edge.end_vertex_id = edge.end_vertex_id, edge.start_vertex_id
    reversed_topology = SVGTopologyObject(
        None, "internal", (), "internal", True, vertices, edges, {}, [],
    )
    return _ordered_loop(reversed_topology)


class SVGFootprintConverter:
    def __init__(self, coordinate_tolerance: float = EPSILON):
        if coordinate_tolerance <= 0:
            raise ValueError("coordinate_tolerance must be positive")
        self.coordinate_tolerance = coordinate_tolerance

    def convert(
        self,
        topology_result: SVGGeometryConversionResult,
        compatibility_report: SVGCompatibilityReport | None = None,
    ) -> SVGFootprintConversionResult:
        result = SVGFootprintConversionResult()
        for topology in topology_result.converted_objects:
            if not topology.closed:
                result.open_topologies.append(topology)
                continue
            imported = self._convert_topology(topology, result)
            if imported:
                result.footprints.append(imported)
        if compatibility_report:
            self._carry_relationships(compatibility_report.relationships, result)
        return result

    def _convert_topology(
        self, topology: SVGTopologyObject, result: SVGFootprintConversionResult,
    ) -> SVGImportedFootprint | None:
        footprint_id = _footprint_id(topology.topology_id)
        try:
            vertices, edges = _ordered_loop(topology)
            _reject_duplicate_positions(vertices, self.coordinate_tolerance)
            footprint = Footprint2D(vertices=vertices, edges=edges, closed=True)
            if footprint.winding != "counter-clockwise":
                vertices, edges = _reverse_loop(vertices, edges)
                footprint = Footprint2D(vertices=vertices, edges=edges, closed=True)
            bounds = footprint.bounds
            if not all(isfinite(value) for value in (
                bounds.min_x, bounds.max_x, bounds.min_y, bounds.max_y,
                bounds.width, bounds.depth,
            )) or bounds.width <= self.coordinate_tolerance or bounds.depth <= self.coordinate_tolerance:
                raise ValueError("Footprint bounds must be finite and non-zero")
        except ValueError as error:
            diagnostic = SVGFootprintDiagnostic(
                "SVG_FOOTPRINT_REJECTED", str(error), topology.topology_id, footprint_id,
            )
            result.errors.append(diagnostic)
            result.rejected.append(topology)
            return None
        diagnostic = SVGFootprintDiagnostic(
            "SVG_FOOTPRINT_CREATED", "Production Footprint2D created.",
            topology.topology_id, footprint_id,
        )
        return SVGImportedFootprint(
            footprint_id, footprint, topology.source_element_id,
            topology.source_element_type, topology.source_group_path,
            topology.topology_id, dict(topology.metadata), [diagnostic],
            tuple(dict(item) for item in topology.group_metadata),
        )

    @staticmethod
    def _carry_relationships(
        relationships: list[SVGRelationship], result: SVGFootprintConversionResult,
    ):
        by_source: dict[str, list[SVGImportedFootprint]] = {}
        for imported in result.footprints:
            if imported.source_svg_element_id:
                by_source.setdefault(imported.source_svg_element_id, []).append(imported)
        for relationship in relationships:
            for first in by_source.get(relationship.first_id, []):
                for second in by_source.get(relationship.second_id, []):
                    carried = SVGFootprintRelationship(
                        first.footprint_id, second.footprint_id,
                        relationship.relationship.value,
                        relationship.first_id, relationship.second_id,
                    )
                    result.relationships.append(carried)
                    if relationship.relationship.value in {
                        "PARTIAL_OVERLAP", "IDENTICAL", "CONTAINED",
                    }:
                        diagnostic = SVGFootprintDiagnostic(
                            f"SVG_{relationship.relationship.value}_PRESERVED",
                            "M6.1B relationship preserved without semantic resolution.",
                        )
                        result.warnings.append(diagnostic)
                        first.diagnostics.append(diagnostic)
                        second.diagnostics.append(diagnostic)


def import_svg_to_footprints(
    path: str | Path,
    topology_options: SVGTopologyConversionOptions | None = None,
) -> SVGToFootprintsPipelineResult:
    parse_result = SVGDocumentParser().parse_file(path)
    if not parse_result.ok:
        return SVGToFootprintsPipelineResult(parse_result, None, None, None)
    compatibility = SVGStructuralSuitabilityAnalyzer().analyze(parse_result)
    topology = SVGTopologyConverter(topology_options).convert(compatibility)
    footprints = SVGFootprintConverter().convert(topology, compatibility)
    return SVGToFootprintsPipelineResult(parse_result, compatibility, topology, footprints)
