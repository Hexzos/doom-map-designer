from dataclasses import dataclass

from dmd.core.config import (
    DEFAULT_CEILING_THICKNESS,
    DEFAULT_FLOOR_THICKNESS,
    DEFAULT_WALL_THICKNESS,
)
from dmd.core.extrusion import ExtrusionDefinition
from dmd.core.footprint import Footprint2D, Point2D
from dmd.core.geometry import Bounds2D, Brush, create_box_brush
from dmd.core.shell import StructuralShell


@dataclass
class Room:
    name: str

    x: float
    y: float
    z: float

    width: float
    depth: float
    height: float

    wall_thickness: float = DEFAULT_WALL_THICKNESS
    floor_thickness: float = DEFAULT_FLOOR_THICKNESS
    ceiling_thickness: float = DEFAULT_CEILING_THICKNESS

    material: str = "_emptyname"

    @property
    def interior_bounds(self) -> Bounds2D:
        return Bounds2D(
            min_x=self.x,
            max_x=self.x + self.width,
            min_y=self.y,
            max_y=self.y + self.depth,
        )

    @property
    def bounds(self) -> Bounds2D:
        """XY bounds of the complete structural shell, including walls."""
        return Bounds2D(
            min_x=self.x - self.wall_thickness,
            max_x=self.x + self.width + self.wall_thickness,
            min_y=self.y - self.wall_thickness,
            max_y=self.y + self.depth + self.wall_thickness,
        )

    @property
    def footprint(self) -> Footprint2D:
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

    def generate_shell(self) -> StructuralShell:
        """Build the six-brush hollow shell for a rectangular room."""

        x0 = self.x
        x1 = self.x + self.width

        y0 = self.y
        y1 = self.y + self.depth

        z0 = self.z
        z1 = self.z + self.height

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

        # West wall
        wall_brushes = [
            create_box_brush(
                x0 - wt,
                y0 - wt,
                z0,
                x0,
                y1 + wt,
                z1,
                self.material,
            ),

        # East wall
            create_box_brush(
                x1,
                y0 - wt,
                z0,
                x1 + wt,
                y1 + wt,
                z1,
                self.material,
            ),

        # South wall
            create_box_brush(
                x0,
                y0 - wt,
                z0,
                x1,
                y0,
                z1,
                self.material,
            ),

        # North wall
            create_box_brush(
                x0,
                y1,
                z0,
                x1,
                y1 + wt,
                z1,
                self.material,
            ),
        ]

        return StructuralShell(
            floor_brushes=floor_brushes,
            wall_brushes=wall_brushes,
            ceiling_brushes=ceiling_brushes,
        )

    def generate_brushes(self) -> list[Brush]:
        """Generate the room shell as a flat M0-compatible brush list."""
        return self.generate_shell().generate_brushes()
