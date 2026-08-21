"""M7.5 SVG centerline semantics to production parametric Corridors."""

from dataclasses import dataclass, field
from pathlib import Path

from dmd.core.corridor_offset import CorridorCapMode, CorridorJoinMode, CorridorOffsetError
from dmd.core.curve_resolution import CurveResolutionPolicy
from dmd.importers.svg_curve_adapter import SVGCurveAdapter, SVGParametricStatus
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.importers.svg_object_materializer import SVGMaterializationDefaults
from dmd.importers.svg_suitability import SVGStructuralSuitabilityAnalyzer
from dmd.objects.corridor import Corridor


@dataclass(frozen=True)
class SVGParametricCorridorDiagnostic:
    code: str
    message: str
    source_element_id: str | None = None


@dataclass
class SVGParametricCorridorImportResult:
    corridors: list[Corridor] = field(default_factory=list)
    diagnostics: list[SVGParametricCorridorDiagnostic] = field(default_factory=list)
    source_corridor_map: dict[str, list[Corridor]] = field(default_factory=dict)


def import_svg_parametric_corridors(
    path: str | Path, policy: CurveResolutionPolicy | None = None,
    defaults: SVGMaterializationDefaults | None = None,
) -> SVGParametricCorridorImportResult:
    result = SVGParametricCorridorImportResult()
    parsed = SVGDocumentParser().parse_file(path)
    if not parsed.ok:
        result.diagnostics.append(SVGParametricCorridorDiagnostic(
            "SVG_PARAMETRIC_CORRIDOR_PARSE_FAILED", "; ".join(parsed.errors)))
        return result
    compatibility = SVGStructuralSuitabilityAnalyzer().analyze(parsed)
    parametric = SVGCurveAdapter().convert(compatibility)
    by_source = {item.source_element_id: item for item in parametric.objects}
    settings = defaults or SVGMaterializationDefaults()
    for suitability in compatibility.elements:
        element = suitability.element
        metadata = element.metadata
        if metadata.get("data-dmd-type", "").strip().lower() != "corridor":
            continue
        mode = metadata.get("data-dmd-corridor-mode", "centerline").strip().lower()
        if mode != "centerline":
            continue
        if metadata.get("data-dmd-role", "").strip().lower() == "reference" or \
                metadata.get("data-dmd-type", "").strip().lower() == "deck-region":
            continue
        item = by_source.get(element.id)
        if item is None or not item.paths or item.status is SVGParametricStatus.REJECTED:
            result.diagnostics.append(SVGParametricCorridorDiagnostic(
                "SVG_CORRIDOR_CENTERLINE_UNAVAILABLE",
                "No safe parametric centerline is available.", element.id))
            continue
        if len(item.paths) != 1:
            result.diagnostics.append(SVGParametricCorridorDiagnostic(
                "SVG_CORRIDOR_CENTERLINE_GAP_REVIEW",
                "Multiple subpaths are not bridged automatically; review gap intent.", element.id))
            continue
        try:
            width = float(metadata.get("data-dmd-width", settings.corridor_width))
            height = float(metadata.get("data-dmd-height", settings.corridor_height))
            join = CorridorJoinMode(metadata.get("data-dmd-join", "MITER").strip().upper())
            cap = CorridorCapMode(metadata.get("data-dmd-cap", "BUTT").strip().upper())
            corridor = Corridor.from_centerline(
                metadata.get("data-dmd-name") or element.id or "svg_corridor",
                item.paths[0], width, settings.base_z, height, policy,
                join, cap, wall_thickness=settings.wall_thickness,
                floor_thickness=settings.floor_thickness,
                ceiling_thickness=settings.ceiling_thickness,
            )
        except (ValueError, CorridorOffsetError) as exc:
            code = exc.diagnostic.code if isinstance(exc, CorridorOffsetError) else "SVG_CORRIDOR_METADATA_INVALID"
            result.diagnostics.append(SVGParametricCorridorDiagnostic(code, str(exc), element.id))
            continue
        result.corridors.append(corridor)
        result.source_corridor_map.setdefault(element.id or corridor.name, []).append(corridor)
    return result
