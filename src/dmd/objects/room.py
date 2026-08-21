from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from dmd.core.config import (
    DEFAULT_CEILING_THICKNESS,
    DEFAULT_FLOOR_THICKNESS,
    DEFAULT_WALL_THICKNESS,
)
from dmd.core.extrusion import ExtrusionDefinition, build_hollow_shell
from dmd.core.analysis import GeometryAnalysisResult, GeometryComplexityAnalyzer
from dmd.core.boundary import BoundaryPath
from dmd.core.curve_resolution import (
    AdaptiveCurveResolver, CurvePathResolution, CurveResolutionPolicy,
)
from dmd.core.footprint import Footprint2D, Point2D
from dmd.core.geometry import Bounds2D, Brush, create_box_brush
from dmd.core.height_profile import HeightInput, HeightSelection, resolve_height, selection_for
from dmd.core.shell import StructuralShell, WallBrushProvenance
from dmd.core.vertical import VerticalParameters, resolve_object_z
from dmd.objects.connector import Connector
from dmd.objects.opening import (
    Opening,
    WallSide,
    split_wall_around_opening,
    split_wall_around_openings,
)


class ParametricGeometryState(str, Enum):
    SYNCHRONIZED = "synchronized"
    EVALUATED_GEOMETRY_MODIFIED = "evaluated_geometry_modified"


@dataclass(frozen=True)
class CurvedRoomDiagnostic:
    code: str
    message: str
    room_id: str


class CurvedRoomError(ValueError):
    def __init__(self, diagnostic: CurvedRoomDiagnostic):
        self.diagnostic = diagnostic
        super().__init__(f"{diagnostic.code}: {diagnostic.message}")


@dataclass
class Room:
    name: str

    x: float
    y: float
    z: float | None

    width: float
    depth: float
    height: HeightInput

    wall_thickness: float = DEFAULT_WALL_THICKNESS
    floor_thickness: float = DEFAULT_FLOOR_THICKNESS
    ceiling_thickness: float = DEFAULT_CEILING_THICKNESS

    material: str = "_emptyname"
    openings: dict[WallSide, list[Opening]] = field(default_factory=dict)
    connectors: list[Connector] = field(default_factory=list)
    deck_id: str | None = None
    z_offset: float = 0
    _footprint: Footprint2D | None = field(default=None, repr=False)
    boundary_source: BoundaryPath | None = field(default=None, repr=False)
    curve_resolution_policy: CurveResolutionPolicy | None = field(default=None, repr=False)
    curve_evaluation: CurvePathResolution | None = field(default=None, repr=False)
    parametric_id: str | None = None
    semantic_metadata: dict[str, Any] = field(default_factory=dict)
    parametric_geometry_state: ParametricGeometryState = ParametricGeometryState.SYNCHRONIZED
    geometry_analysis: GeometryAnalysisResult | None = field(default=None, repr=False)
    height_selection: HeightSelection | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        self.height_selection = selection_for(self.height)
        self.height = resolve_height(self.height)
        if self.z is not None:
            self.vertical_parameters()
        else:
            # Deck-based legacy objects still validate every local dimension;
            # their final base plane is validated when resolved.
            VerticalParameters(
                0, self.height, self.floor_thickness,
                self.ceiling_thickness, self.wall_thickness,
            )

    @classmethod
    def from_footprint(
        cls,
        name: str,
        footprint: Footprint2D,
        z: float | None,
        height: float,
        wall_thickness: float = DEFAULT_WALL_THICKNESS,
        floor_thickness: float = DEFAULT_FLOOR_THICKNESS,
        ceiling_thickness: float = DEFAULT_CEILING_THICKNESS,
        material: str = "_emptyname",
        deck_id: str | None = None,
        z_offset: float = 0,
    ) -> "Room":
        bounds = footprint.bounds
        return cls(
            name=name,
            x=bounds.min_x,
            y=bounds.min_y,
            z=z,
            width=bounds.width,
            depth=bounds.depth,
            height=height,
            wall_thickness=wall_thickness,
            floor_thickness=floor_thickness,
            ceiling_thickness=ceiling_thickness,
            material=material,
            deck_id=deck_id,
            z_offset=z_offset,
            _footprint=footprint,
        )

    @classmethod
    def from_boundary_path(
        cls,
        name: str,
        boundary_path: BoundaryPath,
        z: float | None,
        height: float,
        curve_resolution_policy: CurveResolutionPolicy | None = None,
        wall_thickness: float = DEFAULT_WALL_THICKNESS,
        floor_thickness: float = DEFAULT_FLOOR_THICKNESS,
        ceiling_thickness: float = DEFAULT_CEILING_THICKNESS,
        material: str = "_emptyname",
        deck_id: str | None = None,
        z_offset: float = 0,
        room_id: str | None = None,
        semantic_metadata: dict[str, Any] | None = None,
    ) -> "Room":
        stable_id = room_id or name
        if not boundary_path.closed:
            metadata = semantic_metadata or {}
            opening = any(str(value).lower() in {"opening", "door", "connector"}
                          for value in metadata.values())
            code = "CURVED_ROOM_DEFERRED_OPENING" if opening else "CURVED_ROOM_OPEN_BOUNDARY"
            raise CurvedRoomError(CurvedRoomDiagnostic(
                code, "A Room requires a closed parametric boundary before Hollow generation.", stable_id,
            ))
        policy = curve_resolution_policy or CurveResolutionPolicy()
        resolver = AdaptiveCurveResolver(policy)
        try:
            evaluation = resolver.resolve_path(boundary_path)
            footprint = boundary_path.evaluate(resolver)
        except ValueError as exc:
            code = ("CURVED_ROOM_SELF_INTERSECTION" if "self-intersect" in str(exc).lower()
                    else "CURVED_ROOM_EVALUATION_INVALID")
            raise CurvedRoomError(CurvedRoomDiagnostic(code, str(exc), stable_id)) from exc
        analysis = GeometryComplexityAnalyzer().analyze(footprint, wall_thickness)
        if analysis.wall_overlap_detected:
            raise CurvedRoomError(CurvedRoomDiagnostic(
                "CURVED_ROOM_RADIUS_TOO_SMALL",
                "Evaluated curve clearance is too small for the requested wall thickness.", stable_id,
            ))
        if not analysis.hollow_supported:
            raise CurvedRoomError(CurvedRoomDiagnostic(
                "CURVED_ROOM_COMPLEXITY_UNSUPPORTED",
                "; ".join([*analysis.errors, *analysis.warnings]) or "Curved Room is structurally unsupported.",
                stable_id,
            ))
        room = cls.from_footprint(
            name, footprint, z, height, wall_thickness, floor_thickness,
            ceiling_thickness, material, deck_id, z_offset,
        )
        room.boundary_source = boundary_path
        room.curve_resolution_policy = policy
        room.curve_evaluation = evaluation
        room.parametric_id = stable_id
        room.semantic_metadata = dict(semantic_metadata or {})
        room.geometry_analysis = analysis
        return room

    @property
    def is_parametric(self) -> bool:
        return self.boundary_source is not None

    def mark_evaluated_geometry_modified(self) -> None:
        if self.is_parametric:
            self.parametric_geometry_state = ParametricGeometryState.EVALUATED_GEOMETRY_MODIFIED

    def reevaluate_boundary(
        self, policy: CurveResolutionPolicy | None = None,
    ) -> Footprint2D:
        if self.boundary_source is None:
            raise ValueError("Legacy Room has no parametric BoundaryPath to re-evaluate")
        selected = policy or self.curve_resolution_policy or CurveResolutionPolicy()
        resolver = AdaptiveCurveResolver(selected)
        try:
            evaluation = resolver.resolve_path(self.boundary_source)
            footprint = self.boundary_source.evaluate(resolver)
        except ValueError as exc:
            code = ("CURVED_ROOM_SELF_INTERSECTION" if "self-intersect" in str(exc).lower()
                    else "CURVED_ROOM_EVALUATION_INVALID")
            raise CurvedRoomError(CurvedRoomDiagnostic(
                code, str(exc), self.parametric_id or self.name,
            )) from exc
        analysis = GeometryComplexityAnalyzer().analyze(footprint, self.wall_thickness)
        if analysis.wall_overlap_detected:
            raise CurvedRoomError(CurvedRoomDiagnostic(
                "CURVED_ROOM_RADIUS_TOO_SMALL",
                "Evaluated curve clearance is too small for the requested wall thickness.",
                self.parametric_id or self.name,
            ))
        if not analysis.hollow_supported:
            raise CurvedRoomError(CurvedRoomDiagnostic(
                "CURVED_ROOM_COMPLEXITY_UNSUPPORTED",
                "; ".join([*analysis.errors, *analysis.warnings]), self.parametric_id or self.name,
            ))
        self._footprint = footprint
        self.curve_evaluation = evaluation
        self.curve_resolution_policy = selected
        self.geometry_analysis = analysis
        bounds = footprint.bounds
        self.x, self.y, self.width, self.depth = bounds.min_x, bounds.min_y, bounds.width, bounds.depth
        self.parametric_geometry_state = ParametricGeometryState.SYNCHRONIZED
        return footprint

    def effective_z(self, level=None) -> float:
        return resolve_object_z(self.z, self.deck_id, self.z_offset, level)

    @property
    def base_z(self) -> float | None:
        """M8 semantic name; ``z`` remains the backward-compatible alias."""
        return self.z

    @property
    def clear_height(self) -> float:
        """M8 semantic name; ``height`` remains the backward-compatible alias."""
        return self.height

    def vertical_parameters(self, level=None) -> VerticalParameters:
        return VerticalParameters(
            self.effective_z(level), self.height, self.floor_thickness,
            self.ceiling_thickness, self.wall_thickness,
        )

    def outer_bottom_z(self, level=None) -> float:
        return self.vertical_parameters(level).structural_bottom_z

    def outer_top_z(self, level=None) -> float:
        return self.vertical_parameters(level).structural_top_z

    def add_connector(self, connector: Connector) -> None:
        if connector.owner is not self:
            raise ValueError("Connector owner must be this Room")
        self.connectors.append(connector)

    def add_wall_opening(self, wall: WallSide, opening: Opening, level=None) -> None:
        """Attach a validated rectangular Opening to one Room wall."""
        self.validate_wall_opening(wall, opening, level)
        self.openings.setdefault(wall, []).append(opening)

    def validate_wall_opening(self, wall: WallSide, opening: Opening, level=None) -> None:
        """Validate an Opening without changing the Room."""
        wall_length = self.depth if wall in (WallSide.WEST, WallSide.EAST) else self.width
        if opening.offset < 0 or opening.offset + opening.width > wall_length:
            raise ValueError("Opening extends outside Room wall range")
        effective_z = self.effective_z(level)
        if opening.bottom_z < effective_z:
            raise ValueError("Opening bottom is below Room wall range")
        if opening.top_z > effective_z + self.height:
            raise ValueError("Opening top exceeds Room wall height")

    @property
    def interior_bounds(self) -> Bounds2D:
        if self._footprint is not None:
            return self._footprint.bounds
        return Bounds2D(
            min_x=self.x,
            max_x=self.x + self.width,
            min_y=self.y,
            max_y=self.y + self.depth,
        )

    @property
    def bounds(self) -> Bounds2D:
        """XY bounds of the complete structural shell, including walls."""
        if self._footprint is not None:
            bounds = self._footprint.bounds
            return Bounds2D(
                bounds.min_x - self.wall_thickness,
                bounds.max_x + self.wall_thickness,
                bounds.min_y - self.wall_thickness,
                bounds.max_y + self.wall_thickness,
            )
        return Bounds2D(
            min_x=self.x - self.wall_thickness,
            max_x=self.x + self.width + self.wall_thickness,
            min_y=self.y - self.wall_thickness,
            max_y=self.y + self.depth + self.wall_thickness,
        )

    @property
    def footprint(self) -> Footprint2D:
        if self._footprint is not None:
            return self._footprint
        return Footprint2D(points=[
            Point2D(self.x, self.y),
            Point2D(self.x + self.width, self.y),
            Point2D(self.x + self.width, self.y + self.depth),
            Point2D(self.x, self.y + self.depth),
        ])

    @property
    def extrusion(self) -> ExtrusionDefinition:
        return ExtrusionDefinition(
            base_z=self.z,
            height=self.height,
            wall_thickness=self.wall_thickness,
            floor_thickness=self.floor_thickness,
            ceiling_thickness=self.ceiling_thickness,
        )

    def generate_shell(self, level=None) -> StructuralShell:
        """Build the six-brush hollow shell for a rectangular room."""
        if self._footprint is not None:
            if self.openings:
                raise ValueError("Openings on arbitrary Edges are not implemented in M4")
            shell = build_hollow_shell(
                self._footprint,
                ExtrusionDefinition(
                    base_z=self.effective_z(level),
                    height=self.height,
                    wall_thickness=self.wall_thickness,
                    floor_thickness=self.floor_thickness,
                    ceiling_thickness=self.ceiling_thickness,
                ),
                self.material,
            )
            if self.is_parametric and self.curve_evaluation is not None:
                shell.wall_provenance = self._wall_provenance()
            return shell

        x0 = self.x
        x1 = self.x + self.width

        y0 = self.y
        y1 = self.y + self.depth

        z0 = self.effective_z(level)
        z1 = z0 + self.height

        wt = self.wall_thickness
        ft = self.floor_thickness
        ct = self.ceiling_thickness

        floor_brushes = [
            create_box_brush(
                x0 - wt,
                y0 - wt,
                z0 - ft,
                x1 + wt,
                y1 + wt,
                z0,
                self.material,
            )
        ]

        # Ceiling
        ceiling_brushes = [
            create_box_brush(
                x0 - wt,
                y0 - wt,
                z1,
                x1 + wt,
                y1 + wt,
                z1 + ct,
                self.material,
            )
        ]

        wall_brushes = []
        for side in WallSide:
            wall_brushes.extend(self._generate_wall_brushes(side, level))

        return StructuralShell(
            floor_brushes=floor_brushes,
            wall_brushes=wall_brushes,
            ceiling_brushes=ceiling_brushes,
        )

    def _generate_wall_brushes(self, side: WallSide, level=None) -> list[Brush]:
        openings = self.openings.get(side, [])
        x0 = self.x
        x1 = self.x + self.width
        y0 = self.y
        y1 = self.y + self.depth
        z0 = self.effective_z(level)
        z1 = z0 + self.height
        wt = self.wall_thickness

        if not openings:
            bounds = {
                WallSide.WEST: (x0 - wt, y0 - wt, x0, y1 + wt),
                WallSide.EAST: (x1, y0 - wt, x1 + wt, y1 + wt),
                WallSide.SOUTH: (x0, y0 - wt, x1, y0),
                WallSide.NORTH: (x0, y1, x1, y1 + wt),
            }[side]
            min_x, min_y, max_x, max_y = bounds
            return [create_box_brush(
                min_x, min_y, z0, max_x, max_y, z1, self.material,
            )]

        vertical_wall = side in (WallSide.WEST, WallSide.EAST)
        wall_min_u = (y0 - wt) if vertical_wall else x0
        wall_max_u = (y1 + wt) if vertical_wall else x1
        interior_start_u = y0 if vertical_wall else x0
        if len(openings) == 1:
            fragments = split_wall_around_opening(
                wall_min_u, wall_max_u, z0, z1,
                interior_start_u + openings[0].offset, openings[0])
        else:
            fragments = split_wall_around_openings(
                wall_min_u, wall_max_u, z0, z1,
                [(interior_start_u + opening.offset, opening) for opening in openings])

        brushes = []
        for fragment in fragments:
            if side is WallSide.WEST:
                bounds = (
                    x0 - wt, fragment.min_u, fragment.min_z,
                    x0, fragment.max_u, fragment.max_z,
                )
            elif side is WallSide.EAST:
                bounds = (
                    x1, fragment.min_u, fragment.min_z,
                    x1 + wt, fragment.max_u, fragment.max_z,
                )
            elif side is WallSide.SOUTH:
                bounds = (
                    fragment.min_u, y0 - wt, fragment.min_z,
                    fragment.max_u, y0, fragment.max_z,
                )
            else:
                bounds = (
                    fragment.min_u, y1, fragment.min_z,
                    fragment.max_u, y1 + wt, fragment.max_z,
                )
            brushes.append(create_box_brush(*bounds, self.material))
        return brushes

    def generate_brushes(self, level=None) -> list[Brush]:
        """Generate the room shell as a flat M0-compatible brush list."""
        return self.generate_shell(level).generate_brushes()

    def _wall_provenance(self) -> list[WallBrushProvenance]:
        by_geometry = {}
        for segment in self.curve_evaluation.segments:
            key = (round(segment.start.x, 9), round(segment.start.y, 9),
                   round(segment.end.x, 9), round(segment.end.y, 9))
            by_geometry[key] = segment.provenance
            by_geometry[(key[2], key[3], key[0], key[1])] = segment.provenance
        records = []
        vertices = self._footprint.normalized_vertices()
        for index, (start, end) in enumerate(zip(vertices, vertices[1:] + vertices[:1])):
            provenance = by_geometry.get((round(start.x, 9), round(start.y, 9),
                                          round(end.x, 9), round(end.y, 9)))
            parameters = provenance.source_parameters if provenance else {}
            records.append(WallBrushProvenance(
                self.parametric_id or self.name, index,
                parameters.get("source_boundary_path", self.boundary_source.id),
                parameters.get("source_path_segment") if provenance else None,
                parameters.get("source_t0"), parameters.get("source_t1"),
            ))
        return records
