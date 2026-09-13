"""M6.5 materialization of semantic SVG candidates into runtime DMD objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from pathlib import Path
import re

from dmd.core.analysis import GeometryComplexityAnalyzer
from dmd.core.config import (
    DEFAULT_CEILING_THICKNESS, DEFAULT_CORRIDOR_WIDTH, DEFAULT_FLOOR_THICKNESS,
    DEFAULT_WALL_THICKNESS,
)
from dmd.importers.svg_semantic_classifier import (
    ImportedSemanticCandidate, SVGSemanticClassificationResult,
    SVGSemanticHeuristics, SVGStructuralType, SVGToSemanticsPipelineResult,
    import_svg_semantics,
)
from dmd.importers.svg_topology_converter import SVGTopologyConversionOptions, SVGTopologyObject
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room
from dmd.objects.solid import Solid


RuntimeObject = Room | Corridor | Solid


@dataclass(frozen=True)
class SVGMaterializationDefaults:
    room_height: float = 256.0
    corridor_height: float = 256.0
    solid_height: float = 256.0
    base_z: float = 16.0
    wall_thickness: float = DEFAULT_WALL_THICKNESS
    floor_thickness: float = DEFAULT_FLOOR_THICKNESS
    ceiling_thickness: float = DEFAULT_CEILING_THICKNESS
    corridor_width: float = DEFAULT_CORRIDOR_WIDTH

    def __post_init__(self):
        values = (
            self.room_height, self.corridor_height, self.solid_height,
            self.wall_thickness, self.floor_thickness, self.ceiling_thickness,
            self.corridor_width,
        )
        if not all(isfinite(value) and value > 0 for value in values):
            raise ValueError("Materialization dimensions must be finite and positive")
        if not isfinite(self.base_z):
            raise ValueError("base_z must be finite")


@dataclass(frozen=True)
class SVGMaterializationOptions:
    allow_review_candidates: bool = False


@dataclass(frozen=True)
class SVGMaterializationDiagnostic:
    code: str
    message: str
    candidate_id: str | None = None
    runtime_id: str | None = None


@dataclass
class SVGObjectProvenance:
    runtime_id: str
    runtime_object: RuntimeObject
    source_svg_document: str | None
    source_svg_element_id: str | None
    source_svg_element_type: str
    source_group_path: tuple[str, ...]
    semantic_candidate_id: str
    metadata: dict[str, str]
    classification_source: str


@dataclass
class SVGMaterializationResult:
    rooms: list[Room] = field(default_factory=list)
    corridors: list[Corridor] = field(default_factory=list)
    solids: list[Solid] = field(default_factory=list)
    unresolved_candidates: list[ImportedSemanticCandidate] = field(default_factory=list)
    deferred_open_topologies: list[SVGTopologyObject] = field(default_factory=list)
    warnings: list[SVGMaterializationDiagnostic] = field(default_factory=list)
    errors: list[SVGMaterializationDiagnostic] = field(default_factory=list)
    source_object_map: dict[str, list[RuntimeObject]] = field(default_factory=dict)
    provenance: dict[str, SVGObjectProvenance] = field(default_factory=dict)

    @property
    def runtime_objects(self) -> list[RuntimeObject]:
        return [*self.rooms, *self.corridors, *self.solids]


@dataclass
class SVGImportResult:
    semantic_pipeline: SVGToSemanticsPipelineResult
    materialization_result: SVGMaterializationResult | None

    @property
    def rooms(self) -> list[Room]:
        return self.materialization_result.rooms if self.materialization_result else []

    @property
    def corridors(self) -> list[Corridor]:
        return self.materialization_result.corridors if self.materialization_result else []

    @property
    def solids(self) -> list[Solid]:
        return self.materialization_result.solids if self.materialization_result else []

    @property
    def unresolved(self) -> list[ImportedSemanticCandidate]:
        return self.materialization_result.unresolved_candidates if self.materialization_result else []

    @property
    def open_topologies(self) -> list[SVGTopologyObject]:
        return self.materialization_result.deferred_open_topologies if self.materialization_result else []


def _identifier(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9_]+", "_", value.strip().lower()).strip("_")
    return normalized or "object"


class SVGSemanticMaterializer:
    def __init__(
        self,
        defaults: SVGMaterializationDefaults | None = None,
        options: SVGMaterializationOptions | None = None,
        geometry_analyzer: GeometryComplexityAnalyzer | None = None,
    ):
        self.defaults = defaults or SVGMaterializationDefaults()
        self.options = options or SVGMaterializationOptions()
        self.geometry_analyzer = geometry_analyzer or GeometryComplexityAnalyzer()

    def materialize(
        self,
        semantic_result: SVGSemanticClassificationResult,
        source_svg_document: str | Path | None = None,
    ) -> SVGMaterializationResult:
        result = SVGMaterializationResult(
            deferred_open_topologies=list(semantic_result.open_topologies),
        )
        source_document = str(source_svg_document) if source_svg_document is not None else None
        id_counts: dict[str, int] = {}
        for candidate in semantic_result.candidates:
            if candidate.semantic_type == SVGStructuralType.UNKNOWN:
                result.unresolved_candidates.append(candidate)
                continue
            if candidate.review_required and not self.options.allow_review_candidates:
                result.unresolved_candidates.append(candidate)
                result.warnings.append(SVGMaterializationDiagnostic(
                    "SVG_REVIEW_CANDIDATE_DEFERRED",
                    "Review-required semantic candidate was not materialized by default.",
                    candidate.id,
                ))
                continue
            height = self._height(candidate, result)
            if height is None:
                result.unresolved_candidates.append(candidate)
                continue
            analysis = self.geometry_analyzer.analyze(candidate.footprint)
            if candidate.semantic_type in {SVGStructuralType.ROOM, SVGStructuralType.CORRIDOR}:
                suitable = analysis.hollow_supported
            else:
                suitable = analysis.solid_supported
            if not suitable:
                result.unresolved_candidates.append(candidate)
                result.errors.append(SVGMaterializationDiagnostic(
                    f"SVG_RUNTIME_{candidate.semantic_type.value}_UNSUITABLE",
                    "Runtime geometry feasibility validation rejected the semantic candidate.",
                    candidate.id,
                ))
                continue
            runtime_id = self._runtime_id(candidate, id_counts, result)
            runtime_object = self._create(candidate, height)
            if candidate.semantic_type == SVGStructuralType.ROOM:
                result.rooms.append(runtime_object)
            elif candidate.semantic_type == SVGStructuralType.CORRIDOR:
                result.corridors.append(runtime_object)
            else:
                result.solids.append(runtime_object)
            source_key = candidate.imported_footprint.source_svg_element_id or candidate.id
            result.source_object_map.setdefault(source_key, []).append(runtime_object)
            imported = candidate.imported_footprint
            result.provenance[runtime_id] = SVGObjectProvenance(
                runtime_id, runtime_object, source_document,
                imported.source_svg_element_id, imported.source_svg_element_type,
                imported.source_group_path, candidate.id, dict(candidate.metadata),
                candidate.classification_source.value,
            )
        return result

    def _height(
        self, candidate: ImportedSemanticCandidate, result: SVGMaterializationResult,
    ) -> float | None:
        raw = candidate.metadata.get("data-dmd-height")
        if raw is None:
            return {
                SVGStructuralType.ROOM: self.defaults.room_height,
                SVGStructuralType.CORRIDOR: self.defaults.corridor_height,
                SVGStructuralType.SOLID: self.defaults.solid_height,
            }[candidate.semantic_type]
        try:
            value = float(raw.strip())
        except (ValueError, AttributeError):
            value = float("nan")
        if not isfinite(value) or value <= 0:
            result.errors.append(SVGMaterializationDiagnostic(
                "SVG_INVALID_DMD_HEIGHT",
                f"Invalid data-dmd-height value {raw!r}; object was not materialized.",
                candidate.id,
            ))
            return None
        return value

    def _runtime_id(
        self, candidate: ImportedSemanticCandidate, counts: dict[str, int],
        result: SVGMaterializationResult,
    ) -> str:
        base = f"{candidate.semantic_type.value.lower()}_{_identifier(candidate.name)}"
        counts[base] = counts.get(base, 0) + 1
        if counts[base] == 1:
            return base
        runtime_id = f"{base}_{counts[base]:03d}"
        result.warnings.append(SVGMaterializationDiagnostic(
            "SVG_RUNTIME_ID_COLLISION",
            f"Runtime ID collision resolved deterministically as {runtime_id}.",
            candidate.id, runtime_id,
        ))
        return runtime_id

    def _create(self, candidate: ImportedSemanticCandidate, height: float) -> RuntimeObject:
        footprint = candidate.footprint
        common = dict(
            name=candidate.name, footprint=footprint, z=self.defaults.base_z,
            height=height,
        )
        if candidate.semantic_type == SVGStructuralType.ROOM:
            return Room.from_footprint(
                **common, wall_thickness=self.defaults.wall_thickness,
                floor_thickness=self.defaults.floor_thickness,
                ceiling_thickness=self.defaults.ceiling_thickness,
            )
        if candidate.semantic_type == SVGStructuralType.CORRIDOR:
            return Corridor.from_footprint(
                **common, wall_thickness=self.defaults.wall_thickness,
                floor_thickness=self.defaults.floor_thickness,
                ceiling_thickness=self.defaults.ceiling_thickness,
            )
        return Solid(**common)


def import_svg_runtime_objects(
    path: str | Path,
    topology_options: SVGTopologyConversionOptions | None = None,
    heuristics: SVGSemanticHeuristics | None = None,
    defaults: SVGMaterializationDefaults | None = None,
    materialization_options: SVGMaterializationOptions | None = None,
) -> SVGImportResult:
    semantic_pipeline = import_svg_semantics(path, topology_options, heuristics)
    if semantic_pipeline.semantic_result is None:
        return SVGImportResult(semantic_pipeline, None)
    materialization = SVGSemanticMaterializer(
        defaults, materialization_options,
    ).materialize(semantic_pipeline.semantic_result, path)
    return SVGImportResult(semantic_pipeline, materialization)
