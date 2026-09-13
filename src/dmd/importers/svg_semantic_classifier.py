"""M6.4 semantic classification of imported SVG Footprint2D geometry."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from dmd.core.analysis import GeometryAnalysisResult, GeometryComplexityAnalyzer
from dmd.core.footprint import Footprint2D
from dmd.core.corridor_geometry import analyze_corridor_geometry
from dmd.importers.svg_footprint_converter import (
    SVGFootprintConversionResult, SVGFootprintRelationship, SVGImportedFootprint,
    SVGToFootprintsPipelineResult, import_svg_to_footprints,
)
from dmd.importers.svg_topology_converter import SVGTopologyConversionOptions, SVGTopologyObject


class SVGStructuralType(str, Enum):
    ROOM = "ROOM"
    CORRIDOR = "CORRIDOR"
    SOLID = "SOLID"
    UNKNOWN = "UNKNOWN"


class SVGClassificationSource(str, Enum):
    EXPLICIT_METADATA = "EXPLICIT_METADATA"
    GROUP_METADATA = "GROUP_METADATA"
    HEURISTIC = "HEURISTIC"
    UNRESOLVED = "UNRESOLVED"


class SVGSemanticConfidence(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


@dataclass(frozen=True)
class SVGSemanticHeuristics:
    enabled: bool = True
    corridor_aspect_ratio_threshold: float = 4.0
    room_aspect_ratio_max: float = 2.0
    allow_room_fallback: bool = True
    allow_solid_inference: bool = False

    def __post_init__(self):
        if self.corridor_aspect_ratio_threshold <= 1:
            raise ValueError("corridor_aspect_ratio_threshold must be greater than 1")
        if self.room_aspect_ratio_max < 1:
            raise ValueError("room_aspect_ratio_max must be at least 1")


@dataclass(frozen=True)
class SVGSemanticDiagnostic:
    code: str
    message: str
    candidate_id: str | None = None


@dataclass
class ImportedSemanticCandidate:
    id: str
    name: str
    semantic_type: SVGStructuralType
    requested_type: SVGStructuralType | None
    imported_footprint: SVGImportedFootprint
    classification_source: SVGClassificationSource
    confidence: SVGSemanticConfidence | None
    review_required: bool
    geometry_analysis: GeometryAnalysisResult
    metadata: dict[str, str]
    diagnostics: list[SVGSemanticDiagnostic] = field(default_factory=list)

    @property
    def footprint(self) -> Footprint2D:
        return self.imported_footprint.footprint


@dataclass
class SVGSemanticClassificationResult:
    candidates: list[ImportedSemanticCandidate] = field(default_factory=list)
    open_topologies: list[SVGTopologyObject] = field(default_factory=list)
    relationships: list[SVGFootprintRelationship] = field(default_factory=list)
    diagnostics: list[SVGSemanticDiagnostic] = field(default_factory=list)

    @property
    def review_candidates(self) -> list[ImportedSemanticCandidate]:
        return [candidate for candidate in self.candidates if candidate.review_required]


@dataclass
class SVGToSemanticsPipelineResult:
    footprint_pipeline: SVGToFootprintsPipelineResult
    semantic_result: SVGSemanticClassificationResult | None

    @property
    def candidates(self) -> list[ImportedSemanticCandidate]:
        return self.semantic_result.candidates if self.semantic_result else []

    @property
    def open_topologies(self) -> list[SVGTopologyObject]:
        return self.semantic_result.open_topologies if self.semantic_result else []


TYPE_VALUES = {
    "room": SVGStructuralType.ROOM,
    "corridor": SVGStructuralType.CORRIDOR,
    "solid": SVGStructuralType.SOLID,
}


class SVGSemanticClassifier:
    def __init__(
        self,
        heuristics: SVGSemanticHeuristics | None = None,
        geometry_analyzer: GeometryComplexityAnalyzer | None = None,
    ):
        self.heuristics = heuristics or SVGSemanticHeuristics()
        self.geometry_analyzer = geometry_analyzer or GeometryComplexityAnalyzer()

    def classify(self, footprint_result: SVGFootprintConversionResult) -> SVGSemanticClassificationResult:
        result = SVGSemanticClassificationResult(
            open_topologies=list(footprint_result.open_topologies),
            relationships=list(footprint_result.relationships),
        )
        review_footprints = {
            footprint_id
            for relationship in footprint_result.relationships
            if relationship.relationship in {"PARTIAL_OVERLAP", "IDENTICAL"}
            for footprint_id in (relationship.first_footprint_id, relationship.second_footprint_id)
        }
        for index, imported in enumerate(footprint_result.footprints, 1):
            candidate = self._classify_one(imported, index, imported.footprint_id in review_footprints)
            result.candidates.append(candidate)
            result.diagnostics.extend(candidate.diagnostics)
        return result

    def _classify_one(
        self, imported: SVGImportedFootprint, index: int, relationship_review: bool,
    ) -> ImportedSemanticCandidate:
        candidate_id = f"semantic_{imported.footprint_id}"
        metadata = dict(imported.metadata)
        name = metadata.get("data-dmd-name") or imported.source_svg_element_id or f"svg_object_{index:03d}"
        diagnostics: list[SVGSemanticDiagnostic] = []
        analysis = self.geometry_analyzer.analyze(imported.footprint)
        semantic_type = SVGStructuralType.UNKNOWN
        requested: SVGStructuralType | None = None
        source = SVGClassificationSource.UNRESOLVED
        confidence: SVGSemanticConfidence | None = None

        element_raw = metadata.get("data-dmd-type")
        group_raw, group_depth = self._nearest_group_type(imported)
        if element_raw is not None:
            requested = TYPE_VALUES.get(element_raw.strip().lower())
            source = SVGClassificationSource.EXPLICIT_METADATA
            if requested is None:
                diagnostics.append(SVGSemanticDiagnostic(
                    "SVG_UNKNOWN_DMD_TYPE",
                    f"Unsupported data-dmd-type value: {element_raw!r}.", candidate_id,
                ))
            else:
                semantic_type = requested
                diagnostics.append(SVGSemanticDiagnostic(
                    f"SVG_SEMANTIC_EXPLICIT_{requested.value}",
                    f"{requested.value} requested by element metadata.", candidate_id,
                ))
                if group_raw and group_raw.strip().lower() != element_raw.strip().lower():
                    diagnostics.append(SVGSemanticDiagnostic(
                        "SVG_SEMANTIC_CONFLICT",
                        "Element type overrides conflicting inherited group metadata.", candidate_id,
                    ))
        elif group_raw is not None:
            requested = TYPE_VALUES.get(group_raw.strip().lower())
            source = SVGClassificationSource.GROUP_METADATA
            if requested is None:
                diagnostics.append(SVGSemanticDiagnostic(
                    "SVG_UNKNOWN_DMD_TYPE",
                    f"Unsupported inherited data-dmd-type value: {group_raw!r}.", candidate_id,
                ))
            else:
                semantic_type = requested
                diagnostics.append(SVGSemanticDiagnostic(
                    f"SVG_SEMANTIC_GROUP_{requested.value}",
                    f"{requested.value} inherited from group metadata level {group_depth}.", candidate_id,
                ))
        else:
            hint = self._group_name_hint(imported.source_group_path)
            if hint:
                semantic_type = hint
                source = SVGClassificationSource.GROUP_METADATA
                confidence = SVGSemanticConfidence.LOW
                diagnostics.append(SVGSemanticDiagnostic(
                    f"SVG_SEMANTIC_GROUP_HINT_{hint.value}",
                    "Conservative semantic hint derived from a recognized group ID.", candidate_id,
                ))
            elif self.heuristics.enabled:
                semantic_type, confidence = self._heuristic(imported.footprint, analysis)
                if semantic_type != SVGStructuralType.UNKNOWN:
                    source = SVGClassificationSource.HEURISTIC
                    diagnostics.append(SVGSemanticDiagnostic(
                        f"SVG_SEMANTIC_HEURISTIC_{semantic_type.value}",
                        f"{semantic_type.value} assigned by configured geometry heuristic.", candidate_id,
                    ))

        if semantic_type in {SVGStructuralType.ROOM, SVGStructuralType.CORRIDOR} and not analysis.hollow_supported:
            requested = requested or semantic_type
            diagnostics.append(SVGSemanticDiagnostic(
                f"SVG_{semantic_type.value}_UNSUITABLE",
                f"Requested {semantic_type.value} intent is incompatible with the production Hollow precheck.",
                candidate_id,
            ))
            semantic_type = SVGStructuralType.UNKNOWN
            confidence = None
        elif semantic_type == SVGStructuralType.SOLID and not analysis.solid_supported:
            requested = requested or semantic_type
            diagnostics.append(SVGSemanticDiagnostic(
                "SVG_SOLID_UNSUITABLE",
                "Requested SOLID intent is incompatible with the production Solid precheck.",
                candidate_id,
            ))
            semantic_type = SVGStructuralType.UNKNOWN
            confidence = None

        review_required = relationship_review or semantic_type == SVGStructuralType.UNKNOWN
        if relationship_review:
            diagnostics.append(SVGSemanticDiagnostic(
                "SVG_SEMANTIC_OVERLAP_REVIEW",
                "Unresolved overlap relationship requires review; no semantic merge was performed.",
                candidate_id,
            ))
        if semantic_type == SVGStructuralType.UNKNOWN:
            diagnostics.append(SVGSemanticDiagnostic(
                "SVG_SEMANTIC_UNKNOWN", "Semantic intent remains unresolved.", candidate_id,
            ))
        return ImportedSemanticCandidate(
            candidate_id, name, semantic_type, requested, imported, source,
            confidence, review_required, analysis, metadata, diagnostics,
        )

    @staticmethod
    def _nearest_group_type(imported: SVGImportedFootprint) -> tuple[str | None, int | None]:
        for reverse_index, metadata in enumerate(reversed(imported.group_metadata), 1):
            if "data-dmd-type" in metadata:
                return metadata["data-dmd-type"], len(imported.group_metadata) - reverse_index
        return None, None

    @staticmethod
    def _group_name_hint(group_path: tuple[str, ...]) -> SVGStructuralType | None:
        hints = {
            "rooms": SVGStructuralType.ROOM,
            "corridors": SVGStructuralType.CORRIDOR,
            "solids": SVGStructuralType.SOLID,
        }
        for name in reversed(group_path):
            if name.strip().lower() in hints:
                return hints[name.strip().lower()]
        return None

    def _heuristic(
        self, footprint: Footprint2D, analysis: GeometryAnalysisResult,
    ) -> tuple[SVGStructuralType, SVGSemanticConfidence | None]:
        if not analysis.hollow_supported:
            return SVGStructuralType.UNKNOWN, None
        metrics=analyze_corridor_geometry(footprint,self.heuristics.corridor_aspect_ratio_threshold)
        if metrics.corridor_like:
            return SVGStructuralType.CORRIDOR, SVGSemanticConfidence.MEDIUM
        bounds = footprint.bounds
        short_side = min(bounds.width, bounds.depth)
        long_side = max(bounds.width, bounds.depth)
        if short_side <= 0:return SVGStructuralType.UNKNOWN, None
        aspect = long_side / short_side
        if (self.heuristics.allow_room_fallback and footprint.is_convex
                and aspect <= self.heuristics.room_aspect_ratio_max):
            return SVGStructuralType.ROOM, SVGSemanticConfidence.MEDIUM
        return SVGStructuralType.UNKNOWN, None


def import_svg_semantics(
    path: str | Path,
    topology_options: SVGTopologyConversionOptions | None = None,
    heuristics: SVGSemanticHeuristics | None = None,
) -> SVGToSemanticsPipelineResult:
    footprint_pipeline = import_svg_to_footprints(path, topology_options)
    if footprint_pipeline.footprint_result is None:
        return SVGToSemanticsPipelineResult(footprint_pipeline, None)
    semantic_result = SVGSemanticClassifier(heuristics).classify(
        footprint_pipeline.footprint_result)
    return SVGToSemanticsPipelineResult(footprint_pipeline, semantic_result)
