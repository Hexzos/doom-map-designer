"""M6.6 single-Level assembly and Doom 3 map export for the SVG pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from math import isfinite
from pathlib import Path
import re

from dmd.core.analysis import GeometryComplexityAnalyzer
from dmd.core.deck import Deck
from dmd.core.geometry import Brush
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.diagnostics.bsp_isolation import _is_degenerate
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.importers.svg_object_materializer import (
    RuntimeObject, SVGImportResult, SVGMaterializationDefaults,
    SVGMaterializationOptions, SVGObjectProvenance, import_svg_runtime_objects,
)
from dmd.importers.svg_semantic_classifier import SVGSemanticHeuristics
from dmd.importers.svg_topology_converter import SVGTopologyConversionOptions
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room
from dmd.objects.solid import Solid


class SVGExportStatus(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


class SVGExportStage(str, Enum):
    PARSE = "PARSE"
    SUITABILITY = "SUITABILITY"
    TOPOLOGY = "TOPOLOGY"
    FOOTPRINT = "FOOTPRINT"
    SEMANTIC = "SEMANTIC"
    MATERIALIZATION = "MATERIALIZATION"
    LEVEL_ASSEMBLY = "LEVEL_ASSEMBLY"
    EXTRUSION = "EXTRUSION"
    EXPORT = "EXPORT"


@dataclass(frozen=True)
class SVGExportDiagnostic:
    stage: SVGExportStage
    code: str
    message: str
    runtime_id: str | None = None


@dataclass
class SVGExportStatistics:
    svg_elements_parsed: int = 0
    structural_candidates: int = 0
    approved_elements: int = 0
    topology_objects: int = 0
    footprints: int = 0
    semantic_candidates: int = 0
    rooms_materialized: int = 0
    corridors_materialized: int = 0
    solids_materialized: int = 0
    objects_exported: int = 0
    brush_count: int = 0


@dataclass
class SVGLevelAssemblyResult:
    import_result: SVGImportResult
    level: Level | None
    project: Project | None
    export_status: SVGExportStatus
    exported_objects: list[RuntimeObject] = field(default_factory=list)
    skipped_objects: list[RuntimeObject] = field(default_factory=list)
    diagnostics: list[SVGExportDiagnostic] = field(default_factory=list)
    statistics: SVGExportStatistics = field(default_factory=SVGExportStatistics)
    provenance: dict[str, SVGObjectProvenance] = field(default_factory=dict)


@dataclass
class SVGMapExportResult:
    assembly: SVGLevelAssemblyResult
    export_status: SVGExportStatus
    export_path: Path | None
    diagnostics: list[SVGExportDiagnostic]

    @property
    def level(self) -> Level | None:
        return self.assembly.level

    @property
    def project(self) -> Project | None:
        return self.assembly.project

    @property
    def statistics(self) -> SVGExportStatistics:
        return self.assembly.statistics

    @property
    def exported_objects(self) -> list[RuntimeObject]:
        return self.assembly.exported_objects

    @property
    def skipped_objects(self) -> list[RuntimeObject]:
        return self.assembly.skipped_objects

    @property
    def provenance(self) -> dict[str, SVGObjectProvenance]:
        return self.assembly.provenance


def _safe_name(raw: str) -> str:
    value = re.sub(r"[^a-z0-9_]+", "_", raw.lower()).strip("_")
    return value or "svg_level_001"


def _valid_brushes(brushes: list[Brush]) -> bool:
    return bool(brushes) and all(
        all(isfinite(value) for plane in brush.planes
            for value in (plane.a, plane.b, plane.c, plane.d))
        and not _is_degenerate(brush)
        for brush in brushes
    )


class SVGLevelAssembler:
    DEFAULT_DECK_ID = "deck_0"
    DEFAULT_DECK_NAME = "Default SVG Deck"
    DEFAULT_DECK_INDEX = 0
    DEFAULT_BASE_Z = 16.0

    def __init__(self, geometry_analyzer: GeometryComplexityAnalyzer | None = None):
        self.geometry_analyzer = geometry_analyzer or GeometryComplexityAnalyzer()

    def assemble(self, import_result: SVGImportResult) -> SVGLevelAssemblyResult:
        statistics = self._statistics(import_result)
        diagnostics: list[SVGExportDiagnostic] = []
        materialization = import_result.materialization_result
        if materialization is None:
            parse_result = import_result.semantic_pipeline.footprint_pipeline.parse_result
            stage = SVGExportStage.PARSE if not parse_result.ok else SVGExportStage.MATERIALIZATION
            code = "SVG_PARSE_FAILED" if not parse_result.ok else "SVG_MATERIALIZATION_UNAVAILABLE"
            message = ("; ".join(parse_result.errors) if not parse_result.ok
                       else "Runtime materialization did not complete.")
            diagnostics.append(SVGExportDiagnostic(
                stage, code, message,
            ))
            return SVGLevelAssemblyResult(
                import_result, None, None, SVGExportStatus.FAILED,
                diagnostics=diagnostics, statistics=statistics,
            )
        source_path = self._source_path(materialization.provenance)
        level_name = _safe_name(Path(source_path).stem) if source_path else "svg_level_001"
        level = Level(level_name, decks=[Deck(
            self.DEFAULT_DECK_ID, self.DEFAULT_DECK_NAME,
            self.DEFAULT_DECK_INDEX, self.DEFAULT_BASE_Z,
        )])
        provenance_by_object = {
            id(item.runtime_object): (runtime_id, item)
            for runtime_id, item in materialization.provenance.items()
        }
        valid: list[tuple[str, RuntimeObject]] = []
        skipped: list[RuntimeObject] = []
        brush_count = 0
        for runtime_object in materialization.runtime_objects:
            runtime_id, provenance = provenance_by_object[id(runtime_object)]
            metadata = provenance.metadata
            deck_value = metadata.get("data-dmd-deck")
            if deck_value is not None and deck_value.strip().lower() not in {
                "0", "deck_0", "default", "",
            }:
                diagnostics.append(SVGExportDiagnostic(
                    SVGExportStage.LEVEL_ASSEMBLY, "SVG_DECK_DEFERRED",
                    f"Non-default Deck metadata {deck_value!r} was deferred.", runtime_id,
                ))
                skipped.append(runtime_object)
                continue
            if "data-dmd-z" in metadata:
                diagnostics.append(SVGExportDiagnostic(
                    SVGExportStage.LEVEL_ASSEMBLY, "SVG_Z_DEFERRED",
                    "data-dmd-z is preserved but not applied in M6.6.", runtime_id,
                ))
            if "data-dmd-material" in metadata:
                diagnostics.append(SVGExportDiagnostic(
                    SVGExportStage.LEVEL_ASSEMBLY, "SVG_MATERIAL_DEFERRED",
                    "data-dmd-material is preserved but not applied in M6.6.", runtime_id,
                ))
            runtime_object.deck_id = self.DEFAULT_DECK_ID
            analysis = self.geometry_analyzer.analyze(runtime_object.footprint)
            suitable = analysis.solid_supported if isinstance(runtime_object, Solid) else analysis.hollow_supported
            if not suitable:
                diagnostics.append(SVGExportDiagnostic(
                    SVGExportStage.EXTRUSION, "SVG_RUNTIME_GEOMETRY_INVALID",
                    "Runtime object failed production feasibility before extrusion.", runtime_id,
                ))
                skipped.append(runtime_object)
                continue
            try:
                brushes = runtime_object.generate_brushes(level)
            except (ValueError, RuntimeError) as error:
                diagnostics.append(SVGExportDiagnostic(
                    SVGExportStage.EXTRUSION, "SVG_EXTRUSION_FAILED", str(error), runtime_id,
                ))
                skipped.append(runtime_object)
                continue
            if not _valid_brushes(brushes):
                diagnostics.append(SVGExportDiagnostic(
                    SVGExportStage.EXTRUSION, "SVG_INVALID_GENERATED_BRUSH",
                    "Generated brushes contain non-finite planes or degenerate volume.", runtime_id,
                ))
                skipped.append(runtime_object)
                continue
            valid.append((runtime_id, runtime_object))
            brush_count += len(brushes)

        # Deterministic type-group ordering, then deterministic runtime ID.
        rooms = sorted((item for item in valid if isinstance(item[1], Room)), key=lambda item: item[0])
        corridors = sorted((item for item in valid if isinstance(item[1], Corridor)), key=lambda item: item[0])
        solids = sorted((item for item in valid if isinstance(item[1], Solid)), key=lambda item: item[0])
        for _, room in rooms:
            level.add_room(room)
        for _, corridor in corridors:
            level.add_corridor(corridor)
        for _, solid in solids:
            level.add_solid(solid)
        exported = [obj for _, obj in [*rooms, *corridors, *solids]]
        statistics.objects_exported = len(exported)
        statistics.brush_count = brush_count
        footprint_pipeline = import_result.semantic_pipeline.footprint_pipeline
        topology_result = footprint_pipeline.topology_result
        footprint_result = footprint_pipeline.footprint_result
        upstream_partial = bool(
            topology_result and (
                topology_result.statistics.elements_rejected
                or topology_result.statistics.elements_deferred
            )
        ) or bool(footprint_result and (footprint_result.rejected or footprint_result.errors))
        partial = bool(
            skipped or materialization.unresolved_candidates
            or materialization.deferred_open_topologies
            or materialization.errors
            or upstream_partial
            or any(item.code in {"SVG_Z_DEFERRED", "SVG_MATERIAL_DEFERRED"}
                   for item in diagnostics)
        )
        if not exported or not level.rooms:
            status = SVGExportStatus.FAILED
            diagnostics.append(SVGExportDiagnostic(
                SVGExportStage.LEVEL_ASSEMBLY, "SVG_EXPORT_REQUIRES_ROOM",
                "A valid Room is required for the minimal player/light export baseline.",
            ))
        else:
            status = SVGExportStatus.PARTIAL if partial else SVGExportStatus.COMPLETE
        project = Project(level_name, levels=[level]) if status != SVGExportStatus.FAILED else None
        return SVGLevelAssemblyResult(
            import_result, level, project, status, exported, skipped,
            diagnostics, statistics, dict(materialization.provenance),
        )

    @staticmethod
    def _source_path(provenance: dict[str, SVGObjectProvenance]) -> str | None:
        return next((item.source_svg_document for item in provenance.values()
                     if item.source_svg_document), None)

    @staticmethod
    def _statistics(import_result: SVGImportResult) -> SVGExportStatistics:
        semantic_pipeline = import_result.semantic_pipeline
        footprint_pipeline = semantic_pipeline.footprint_pipeline
        compatibility = footprint_pipeline.compatibility_report
        topology = footprint_pipeline.topology_result
        footprints = footprint_pipeline.footprint_result
        semantics = semantic_pipeline.semantic_result
        materialization = import_result.materialization_result
        return SVGExportStatistics(
            svg_elements_parsed=compatibility.statistics.element_count if compatibility else 0,
            structural_candidates=compatibility.statistics.structural_candidate_count if compatibility else 0,
            approved_elements=len(compatibility.approved_elements) if compatibility else 0,
            topology_objects=topology.statistics.topology_objects_created if topology else 0,
            footprints=len(footprints.footprints) if footprints else 0,
            semantic_candidates=len(semantics.candidates) if semantics else 0,
            rooms_materialized=len(materialization.rooms) if materialization else 0,
            corridors_materialized=len(materialization.corridors) if materialization else 0,
            solids_materialized=len(materialization.solids) if materialization else 0,
        )


class SVGMapExportPipeline:
    def export(self, assembly: SVGLevelAssemblyResult, output_path: str | Path) -> SVGMapExportResult:
        diagnostics = list(assembly.diagnostics)
        if assembly.export_status == SVGExportStatus.FAILED or assembly.project is None:
            return SVGMapExportResult(assembly, SVGExportStatus.FAILED, None, diagnostics)
        try:
            path = Doom3MapExporter().export_project(assembly.project, output_path)
        except (OSError, ValueError) as error:
            diagnostics.append(SVGExportDiagnostic(
                SVGExportStage.EXPORT, "SVG_MAP_EXPORT_FAILED", str(error),
            ))
            return SVGMapExportResult(assembly, SVGExportStatus.FAILED, None, diagnostics)
        return SVGMapExportResult(
            assembly, assembly.export_status, path, diagnostics,
        )


def export_svg_to_map(
    svg_path: str | Path,
    output_path: str | Path,
    topology_options: SVGTopologyConversionOptions | None = None,
    heuristics: SVGSemanticHeuristics | None = None,
    defaults: SVGMaterializationDefaults | None = None,
    materialization_options: SVGMaterializationOptions | None = None,
) -> SVGMapExportResult:
    imported = import_svg_runtime_objects(
        svg_path, topology_options, heuristics, defaults, materialization_options,
    )
    assembly = SVGLevelAssembler().assemble(imported)
    return SVGMapExportPipeline().export(assembly, output_path)
