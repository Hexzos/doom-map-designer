"""M7.4 curve-preserving SVG Room materialization path."""

from dataclasses import dataclass, field
from pathlib import Path

from dmd.core.curve_resolution import CurveResolutionPolicy
from dmd.importers.svg_curve_adapter import SVGCurveAdapter, SVGParametricStatus
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.importers.svg_object_materializer import SVGMaterializationDefaults
from dmd.importers.svg_suitability import SVGStructuralSuitabilityAnalyzer
from dmd.objects.room import CurvedRoomError, Room


@dataclass(frozen=True)
class SVGParametricRoomDiagnostic:
    code: str
    message: str
    source_element_id: str | None = None


@dataclass
class SVGParametricRoomImportResult:
    rooms: list[Room] = field(default_factory=list)
    diagnostics: list[SVGParametricRoomDiagnostic] = field(default_factory=list)
    source_room_map: dict[str, list[Room]] = field(default_factory=dict)


def import_svg_parametric_rooms(
    path: str | Path,
    policy: CurveResolutionPolicy | None = None,
    defaults: SVGMaterializationDefaults | None = None,
) -> SVGParametricRoomImportResult:
    result = SVGParametricRoomImportResult()
    parsed = SVGDocumentParser().parse_file(path)
    if not parsed.ok:
        result.diagnostics.append(SVGParametricRoomDiagnostic(
            "SVG_PARAMETRIC_ROOM_PARSE_FAILED", "; ".join(parsed.errors),
        ))
        return result
    compatibility = SVGStructuralSuitabilityAnalyzer().analyze(parsed)
    parametric = SVGCurveAdapter().convert(compatibility)
    by_source = {item.source_element_id: item for item in parametric.objects}
    settings = defaults or SVGMaterializationDefaults()
    for suitability in compatibility.elements:
        element = suitability.element
        if element.metadata.get("data-dmd-type", "").strip().lower() != "room":
            continue
        item = by_source.get(element.id)
        if item is None or not item.paths:
            result.diagnostics.append(SVGParametricRoomDiagnostic(
                "SVG_PARAMETRIC_ROOM_BOUNDARY_UNAVAILABLE",
                "No preserved parametric boundary is available for this Room.", element.id,
            ))
            continue
        if item.status is SVGParametricStatus.REJECTED:
            result.diagnostics.append(SVGParametricRoomDiagnostic(
                "SVG_PARAMETRIC_ROOM_REJECTED", "Parametric curve import rejected this Room.", element.id,
            ))
            continue
        for index, boundary in enumerate(item.paths):
            room_id = f"room_{element.id or 'svg'}" + (f"_{index:03d}" if len(item.paths) > 1 else "")
            try:
                height = float(element.metadata.get("data-dmd-height", settings.room_height))
                room = Room.from_boundary_path(
                    element.id or room_id, boundary, settings.base_z, height, policy,
                    settings.wall_thickness, settings.floor_thickness,
                    settings.ceiling_thickness, room_id=room_id,
                    semantic_metadata={
                        **element.metadata,
                        "source_svg_element_id": element.id,
                        "source_svg_tag": element.tag,
                    },
                )
            except (CurvedRoomError, ValueError) as exc:
                code = exc.diagnostic.code if isinstance(exc, CurvedRoomError) else "SVG_PARAMETRIC_ROOM_INVALID"
                result.diagnostics.append(SVGParametricRoomDiagnostic(code, str(exc), element.id))
                continue
            result.rooms.append(room)
            result.source_room_map.setdefault(element.id or room_id, []).append(room)
    return result
