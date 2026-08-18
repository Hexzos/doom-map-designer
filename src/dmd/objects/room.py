from dataclasses import dataclass, field

from dmd.core.config import (
    DEFAULT_CEILING_THICKNESS,
    DEFAULT_FLOOR_THICKNESS,
    DEFAULT_WALL_THICKNESS,
)
from dmd.core.extrusion import ExtrusionDefinition, build_convex_hollow_shell
from dmd.core.footprint import Footprint2D, Point2D
from dmd.core.geometry import Bounds2D, Brush, create_box_brush
from dmd.core.shell import StructuralShell
from dmd.core.vertical import resolve_object_z
from dmd.objects.connector import Connector
from dmd.objects.opening import (
    Opening,
    WallSide,
    split_wall_around_opening,
)


@dataclass
class Room:
    name: str

    x: float
    y: float
    z: float | None

    width: float
    depth: float
    height: float

    wall_thickness: float = DEFAULT_WALL_THICKNESS
    floor_thickness: float = DEFAULT_FLOOR_THICKNESS
    ceiling_thickness: float = DEFAULT_CEILING_THICKNESS

    material: str = "_emptyname"
    openings: dict[WallSide, list[Opening]] = field(default_factory=dict)
    connectors: list[Connector] = field(default_factory=list)
    deck_id: str | None = None
    z_offset: float = 0
    _footprint: Footprint2D | None = field(default=None, repr=False)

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

    def effective_z(self, level=None) -> float:
        return resolve_object_z(self.z, self.deck_id, self.z_offset, level)

    def outer_bottom_z(self, level=None) -> float:
        return self.effective_z(level) - self.floor_thickness

    def outer_top_z(self, level=None) -> float:
        return self.effective_z(level) + self.height + self.ceiling_thickness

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
            return build_convex_hollow_shell(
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
        if len(openings) > 1:
            raise ValueError("Multiple openings on one wall are not supported yet")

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

        opening = openings[0]
        vertical_wall = side in (WallSide.WEST, WallSide.EAST)
        wall_min_u = (y0 - wt) if vertical_wall else x0
        wall_max_u = (y1 + wt) if vertical_wall else x1
        interior_start_u = y0 if vertical_wall else x0
        fragments = split_wall_around_opening(
            wall_min_u,
            wall_max_u,
            z0,
            z1,
            interior_start_u + opening.offset,
            opening,
        )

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
