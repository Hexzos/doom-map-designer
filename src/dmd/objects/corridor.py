from dataclasses import dataclass, field
from enum import Enum
from typing import Literal
from typing import TYPE_CHECKING

from dmd.core.config import (
    DEFAULT_CEILING_THICKNESS,
    DEFAULT_FLOOR_THICKNESS,
    DEFAULT_WALL_THICKNESS,
)
from dmd.core.analysis import GeometryAnalysisResult, GeometryComplexityAnalyzer
from dmd.core.boundary import BoundaryPath
from dmd.core.corridor_offset import (
    CorridorCapMode, CorridorJoinMode, CorridorOffsetDiagnostic, CorridorOffsetError,
    CorridorOffsetResolver, CorridorOffsetResult,
)
from dmd.core.curve_resolution import CurveResolutionPolicy
from dmd.core.extrusion import ExtrusionDefinition, build_hollow_shell
from dmd.core.footprint import Footprint2D, Point2D
from dmd.core.geometry import Brush, create_box_brush
from dmd.core.height_profile import HeightInput, HeightSelection, resolve_height, selection_for
from dmd.core.shell import StructuralShell, WallBrushProvenance
from dmd.core.vertical import VerticalParameters, resolve_object_z
from dmd.objects.connector import Connector, Point3D, Vector3D

if TYPE_CHECKING:
    from dmd.objects.room import Room


class CorridorSourceMode(str, Enum):
    LEGACY = "LEGACY"
    FOOTPRINT = "FOOTPRINT"
    CENTERLINE = "CENTERLINE"


@dataclass
class Corridor:
    """Axis-aligned hollow passage with optional terminal caps.

    Length is longitudinal, width is transverse, and height follows Z. For X
    orientation, start/end are the minimum/maximum X endpoints. For Y
    orientation, they are the minimum/maximum Y endpoints. A cap generates a
    structural wall at that endpoint; it is not an Opening or Connector.
    """

    name: str
    x: float
    y: float
    z: float | None
    width: float
    length: float
    height: HeightInput
    wall_thickness: float = DEFAULT_WALL_THICKNESS
    floor_thickness: float = DEFAULT_FLOOR_THICKNESS
    ceiling_thickness: float = DEFAULT_CEILING_THICKNESS
    start_cap: bool = False
    end_cap: bool = False
    material: str = "_emptyname"
    orientation: Literal["x", "y"] = "y"
    start_connector: Connector = field(init=False)
    end_connector: Connector = field(init=False)
    deck_id: str | None = None
    z_offset: float = 0
    _footprint: Footprint2D | None = field(default=None, repr=False)
    source_mode: CorridorSourceMode = CorridorSourceMode.LEGACY
    centerline_source: BoundaryPath | None = field(default=None, repr=False)
    join_mode: CorridorJoinMode = CorridorJoinMode.MITER
    cap_mode: CorridorCapMode = CorridorCapMode.BUTT
    corridor_miter_limit: float = 4.0
    curve_resolution_policy: CurveResolutionPolicy | None = field(default=None, repr=False)
    offset_evaluation: CorridorOffsetResult | None = field(default=None, repr=False)
    geometry_analysis: GeometryAnalysisResult | None = field(default=None, repr=False)
    height_selection: HeightSelection | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        self.height_selection = selection_for(self.height)
        self.height = resolve_height(self.height)
        if self.orientation not in ("x", "y"):
            raise ValueError("Corridor orientation must be 'x' or 'y'")
        if self.z is not None:
            self.vertical_parameters()
        else:
            VerticalParameters(
                0, self.height, self.floor_thickness,
                self.ceiling_thickness, self.wall_thickness,
            )
        if self.z is not None and self._footprint is None:
            self._create_endpoint_connectors(self.z)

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
    ) -> "Corridor":
        """Create a semantic Corridor around generic editable topology."""
        bounds = footprint.bounds
        orientation: Literal["x", "y"] = "x" if bounds.width >= bounds.depth else "y"
        width = bounds.depth if orientation == "x" else bounds.width
        length = bounds.width if orientation == "x" else bounds.depth
        return cls(
            name=name, x=bounds.min_x, y=bounds.min_y, z=z,
            width=width, length=length, height=height,
            wall_thickness=wall_thickness,
            floor_thickness=floor_thickness,
            ceiling_thickness=ceiling_thickness,
            material=material, orientation=orientation,
            deck_id=deck_id, z_offset=z_offset, _footprint=footprint,
            source_mode=CorridorSourceMode.FOOTPRINT,
        )

    @classmethod
    def from_centerline(
        cls, name: str, centerline: BoundaryPath, width: float, z: float | None,
        height: float, curve_resolution_policy: CurveResolutionPolicy | None = None,
        join_mode: CorridorJoinMode = CorridorJoinMode.MITER,
        cap_mode: CorridorCapMode = CorridorCapMode.BUTT,
        corridor_miter_limit: float = 4.0,
        wall_thickness: float = DEFAULT_WALL_THICKNESS,
        floor_thickness: float = DEFAULT_FLOOR_THICKNESS,
        ceiling_thickness: float = DEFAULT_CEILING_THICKNESS,
        material: str = "_emptyname", deck_id: str | None = None,
        z_offset: float = 0,
    ) -> "Corridor":
        """Create a production Corridor while preserving its centerline source."""
        policy = curve_resolution_policy or CurveResolutionPolicy()
        result = CorridorOffsetResolver(policy, corridor_miter_limit).resolve(
            centerline, width, join_mode, cap_mode)
        analysis = GeometryComplexityAnalyzer().analyze(result.footprint, wall_thickness)
        if not analysis.hollow_supported:
            raise CorridorOffsetError(result.diagnostics[0] if result.diagnostics else
                CorridorOffsetDiagnostic(
                    "CORRIDOR_COMPLEXITY_UNSUPPORTED",
                    "; ".join([*analysis.errors, *analysis.warnings]) or "Corridor Hollow is unsupported."))
        bounds = result.footprint.bounds
        orientation: Literal["x", "y"] = "x" if bounds.width >= bounds.depth else "y"
        corridor = cls(
            name, bounds.min_x, bounds.min_y, z, width,
            bounds.width if orientation == "x" else bounds.depth, height,
            wall_thickness, floor_thickness, ceiling_thickness,
            False, False, material, orientation, deck_id=deck_id,
            z_offset=z_offset, _footprint=result.footprint,
            source_mode=CorridorSourceMode.CENTERLINE,
            centerline_source=centerline, join_mode=join_mode, cap_mode=cap_mode,
            corridor_miter_limit=corridor_miter_limit,
            curve_resolution_policy=policy, offset_evaluation=result,
            geometry_analysis=analysis,
        )
        return corridor

    @property
    def is_parametric(self) -> bool:
        return self.source_mode is CorridorSourceMode.CENTERLINE

    def reevaluate_centerline(
        self, *, width: float | None = None, centerline: BoundaryPath | None = None,
        join_mode: CorridorJoinMode | None = None,
        cap_mode: CorridorCapMode | None = None,
        policy: CurveResolutionPolicy | None = None,
    ) -> Footprint2D:
        """Regenerate atomically; an invalid edit leaves the last footprint valid."""
        if self.centerline_source is None:
            raise ValueError("Legacy Corridor has no centerline to re-evaluate")
        selected_centerline = centerline or self.centerline_source
        selected_width = self.width if width is None else width
        selected_join = join_mode or self.join_mode
        selected_cap = cap_mode or self.cap_mode
        selected_policy = policy or self.curve_resolution_policy or CurveResolutionPolicy()
        result = CorridorOffsetResolver(selected_policy, self.corridor_miter_limit).resolve(
            selected_centerline, selected_width, selected_join, selected_cap)
        analysis = GeometryComplexityAnalyzer().analyze(result.footprint, self.wall_thickness)
        if not analysis.hollow_supported:
            raise CorridorOffsetError(CorridorOffsetDiagnostic(
                "CORRIDOR_COMPLEXITY_UNSUPPORTED",
                "; ".join([*analysis.errors, *analysis.warnings]) or "Corridor Hollow is unsupported."))
        self.centerline_source, self.width = selected_centerline, selected_width
        self.join_mode, self.cap_mode = selected_join, selected_cap
        self.curve_resolution_policy, self.offset_evaluation = selected_policy, result
        self._footprint, self.geometry_analysis = result.footprint, analysis
        bounds = result.footprint.bounds
        self.x, self.y = bounds.min_x, bounds.min_y
        self.orientation = "x" if bounds.width >= bounds.depth else "y"
        self.length = bounds.width if self.orientation == "x" else bounds.depth
        return result.footprint

    def effective_z(self, level=None) -> float:
        return resolve_object_z(self.z, self.deck_id, self.z_offset, level)

    @property
    def base_z(self) -> float | None:
        return self.z

    @property
    def clear_height(self) -> float:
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

    def ensure_connectors(self, level=None) -> None:
        if self._footprint is not None:
            raise ValueError("Automatic Connectors for generic Corridor Footprints are not implemented")
        if not hasattr(self, "start_connector"):
            self._create_endpoint_connectors(self.effective_z(level))

    def _create_endpoint_connectors(self, effective_z: float) -> None:
        center_z = effective_z + self.height / 2
        if self.orientation == "x":
            start_position = Point3D(self.x, self.y + self.width / 2, center_z)
            end_position = Point3D(
                self.x + self.length, self.y + self.width / 2, center_z,
            )
            start_normal = Vector3D(-1, 0, 0)
            end_normal = Vector3D(1, 0, 0)
        else:
            start_position = Point3D(self.x + self.width / 2, self.y, center_z)
            end_position = Point3D(
                self.x + self.width / 2, self.y + self.length, center_z,
            )
            start_normal = Vector3D(0, -1, 0)
            end_normal = Vector3D(0, 1, 0)

        self.start_connector = Connector(
            id=f"{self.name}_start",
            owner=self,
            position=start_position,
            normal=start_normal,
            width=self.width,
            height=self.height,
            endpoint_role="start",
        )
        self.end_connector = Connector(
            id=f"{self.name}_end",
            owner=self,
            position=end_position,
            normal=end_normal,
            width=self.width,
            height=self.height,
            endpoint_role="end",
        )

    @classmethod
    def between_rooms(
        cls,
        name: str,
        room_a: "Room",
        room_b: "Room",
        width: float,
        height: float,
        orientation: Literal["x", "y"],
        level=None,
        **kwargs,
    ) -> "Corridor":
        """Create an open Corridor spanning the facing outer Room walls.

        For X, ``room_a`` must be left of ``room_b``. For Y, ``room_a`` must
        be below ``room_b``. Transverse placement is centered in the Rooms'
        shared interior range.
        """
        if orientation == "x":
            start = room_a.bounds.max_x
            end = room_b.bounds.min_x
            overlap_min = max(
                room_a.interior_bounds.min_y,
                room_b.interior_bounds.min_y,
            )
            overlap_max = min(
                room_a.interior_bounds.max_y,
                room_b.interior_bounds.max_y,
            )
            error = "Rooms do not provide a valid horizontal corridor span"
        elif orientation == "y":
            start = room_a.bounds.max_y
            end = room_b.bounds.min_y
            overlap_min = max(
                room_a.interior_bounds.min_x,
                room_b.interior_bounds.min_x,
            )
            overlap_max = min(
                room_a.interior_bounds.max_x,
                room_b.interior_bounds.max_x,
            )
            error = "Rooms do not provide a valid vertical corridor span"
        else:
            raise ValueError("Corridor orientation must be 'x' or 'y'")

        length = end - start
        if length <= 0 or overlap_max - overlap_min < width:
            raise ValueError(error)

        transverse_start = (overlap_min + overlap_max - width) / 2
        if orientation == "x":
            x, y = start, transverse_start
        else:
            x, y = transverse_start, start

        return cls(
            name=name,
            x=x,
            y=y,
            z=room_a.effective_z(level),
            width=width,
            length=length,
            height=height,
            start_cap=False,
            end_cap=False,
            orientation=orientation,
            deck_id=room_a.deck_id,
            z_offset=room_a.z_offset,
            **kwargs,
        )

    @property
    def x_span(self) -> float:
        return self.length if self.orientation == "x" else self.width

    @property
    def y_span(self) -> float:
        return self.width if self.orientation == "x" else self.length

    @property
    def footprint(self) -> Footprint2D:
        if self._footprint is not None:
            return self._footprint
        return Footprint2D(points=[
            Point2D(self.x, self.y),
            Point2D(self.x + self.x_span, self.y),
            Point2D(self.x + self.x_span, self.y + self.y_span),
            Point2D(self.x, self.y + self.y_span),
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
        """Build an intentionally open or capped rectangular shell."""
        if self._footprint is not None:
            points=[(value.x,value.y) for value in self._footprint.vertices]
            rectangular=len(points)==4 and all(abs(a[0]-b[0])<1e-7 or abs(a[1]-b[1])<1e-7 for a,b in zip(points,points[1:]+points[:1]))
            if rectangular and self.source_mode is CorridorSourceMode.FOOTPRINT:
                # Root cause M15.2: trivial rectangles were routed through the
                # generic polygon wall-joint/miter path, which could reconcile
                # endpoint drift with a diagonal residual. Use the canonical
                # native 90-degree cap builder with identical footprint bounds.
                direct=Corridor(self.name,self.x,self.y,self.effective_z(level),self.width,self.length,self.height,self.wall_thickness,self.floor_thickness,self.ceiling_thickness,True,True,self.material,self.orientation,deck_id=self.deck_id,z_offset=0,source_mode=CorridorSourceMode.LEGACY)
                return direct.generate_shell()
            shell = build_hollow_shell(
                self._footprint,
                ExtrusionDefinition(
                    base_z=self.effective_z(level), height=self.height,
                    wall_thickness=self.wall_thickness,
                    floor_thickness=self.floor_thickness,
                    ceiling_thickness=self.ceiling_thickness,
                ),
                self.material,
            )
            if self.offset_evaluation is not None:
                shell.wall_provenance = [WallBrushProvenance(
                    self.name, index, item.source_centerline_path,
                    item.source_segment_id, item.source_t0, item.source_t1,
                ) for index, item in enumerate(self.offset_evaluation.edge_provenance)]
            return shell
        x0 = self.x
        x1 = self.x + self.x_span
        y0 = self.y
        y1 = self.y + self.y_span
        z0 = self.effective_z(level)
        z1 = z0 + self.height
        wt = self.wall_thickness

        if self.orientation == "x":
            shell_x0 = x0 - wt if self.start_cap else x0
            shell_x1 = x1 + wt if self.end_cap else x1
            shell_y0 = y0 - wt
            shell_y1 = y1 + wt
        else:
            shell_x0 = x0 - wt
            shell_x1 = x1 + wt
            shell_y0 = y0 - wt if self.start_cap else y0
            shell_y1 = y1 + wt if self.end_cap else y1

        floor_brushes = [create_box_brush(
            shell_x0,
            shell_y0,
            z0 - self.floor_thickness,
            shell_x1,
            shell_y1,
            z0,
            self.material,
        )]
        ceiling_brushes = [create_box_brush(
            shell_x0,
            shell_y0,
            z1,
            shell_x1,
            shell_y1,
            z1 + self.ceiling_thickness,
            self.material,
        )]
        if self.orientation == "x":
            wall_brushes = [
                create_box_brush(
                    shell_x0, y0 - wt, z0, shell_x1, y0, z1, self.material,
                ),
                create_box_brush(
                    shell_x0, y1, z0, shell_x1, y1 + wt, z1, self.material,
                ),
            ]
            if self.start_cap:
                wall_brushes.append(create_box_brush(
                    x0 - wt, y0, z0, x0, y1, z1, self.material,
                ))
            if self.end_cap:
                wall_brushes.append(create_box_brush(
                    x1, y0, z0, x1 + wt, y1, z1, self.material,
                ))
        else:
            wall_brushes = [
                create_box_brush(
                    x0 - wt, shell_y0, z0, x0, shell_y1, z1, self.material,
                ),
                create_box_brush(
                    x1, shell_y0, z0, x1 + wt, shell_y1, z1, self.material,
                ),
            ]
            if self.start_cap:
                wall_brushes.append(create_box_brush(
                    x0, y0 - wt, z0, x1, y0, z1, self.material,
                ))
            if self.end_cap:
                wall_brushes.append(create_box_brush(
                    x0, y1, z0, x1, y1 + wt, z1, self.material,
                ))

        return StructuralShell(
            floor_brushes=floor_brushes,
            wall_brushes=wall_brushes,
            ceiling_brushes=ceiling_brushes,
        )

    def generate_brushes(self, level=None) -> list[Brush]:
        return self.generate_shell(level).generate_brushes()


def connect_rooms_with_corridor(
    name: str,
    room_a: "Room",
    room_b: "Room",
    width: float,
    height: float,
    orientation: Literal["x", "y"],
    level=None,
    **kwargs,
) -> Corridor:
    """Create an open Corridor and matching openings in both Rooms."""
    from dmd.core.connection import Connection
    from dmd.objects.opening import Opening, WallSide

    corridor = Corridor.between_rooms(
        name,
        room_a,
        room_b,
        width,
        height,
        orientation,
        level=level,
        **kwargs,
    )
    if orientation == "x":
        room_a_side = WallSide.EAST
        room_b_side = WallSide.WEST
        room_a_offset = corridor.y - room_a.y
        room_b_offset = corridor.y - room_b.y
        room_a_normal = Vector3D(1, 0, 0)
        room_b_normal = Vector3D(-1, 0, 0)
    else:
        room_a_side = WallSide.NORTH
        room_b_side = WallSide.SOUTH
        room_a_offset = corridor.x - room_a.x
        room_b_offset = corridor.x - room_b.x
        room_a_normal = Vector3D(0, 1, 0)
        room_b_normal = Vector3D(0, -1, 0)

    room_a_connector = Connector(
        id=f"{name}_room_a",
        owner=room_a,
        position=corridor.start_connector.position,
        normal=room_a_normal,
        width=corridor.start_connector.width,
        height=corridor.start_connector.height,
    )
    room_b_connector = Connector(
        id=f"{name}_room_b",
        owner=room_b,
        position=corridor.end_connector.position,
        normal=room_b_normal,
        width=corridor.end_connector.width,
        height=corridor.end_connector.height,
    )

    opening_a = Opening(
        name=f"{name}_start",
        offset=room_a_offset,
        width=room_a_connector.width,
        bottom_z=room_a_connector.position.z - room_a_connector.height / 2,
        height=room_a_connector.height,
    )
    opening_b = Opening(
        name=f"{name}_end",
        offset=room_b_offset,
        width=room_b_connector.width,
        bottom_z=room_b_connector.position.z - room_b_connector.height / 2,
        height=room_b_connector.height,
    )
    room_a.validate_wall_opening(room_a_side, opening_a, level)
    room_b.validate_wall_opening(room_b_side, opening_b, level)
    connection_a = Connection(room_a_connector, corridor.start_connector)
    connection_b = Connection(corridor.end_connector, room_b_connector)
    room_a.add_connector(room_a_connector)
    room_b.add_connector(room_b_connector)
    room_a.add_wall_opening(room_a_side, opening_a, level)
    room_b.add_wall_opening(room_b_side, opening_b, level)
    if level is not None:
        level.add_connection(connection_a)
        level.add_connection(connection_b)
    return corridor
