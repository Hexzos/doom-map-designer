from pathlib import Path
from math import cos, pi, sin
import sys


PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"

sys.path.insert(0, str(SRC_DIR))


from dmd.core.footprint import Footprint2D, Vertex, create_circle_footprint
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room
from dmd.objects.solid import Solid


def main():
    def footprint(coordinates):
        return Footprint2D(vertices=[
            Vertex(f"v{index}", x, y)
            for index, (x, y) in enumerate(coordinates)
        ])

    project = Project(name="DMD M5 Complex Geometry")
    level = Level(name="dmd_m5_complex_geometry")

    triangle = footprint([(0, 0), (512, 0), (256, 448)])
    l_room = footprint([
        (768, 0), (1280, 0), (1280, 160),
        (928, 160), (928, 512), (768, 512),
    ])
    u_room = footprint([
        (1536, 0), (2176, 0), (2176, 512), (2016, 512),
        (2016, 160), (1696, 160), (1696, 512), (1536, 512),
    ])
    star_points = []
    for index in range(10):
        radius = 256 if index % 2 == 0 else 128
        angle = -pi / 2 + index * pi / 5
        star_points.append((2560 + radius * cos(angle), 256 + radius * sin(angle)))
    star_room = footprint(star_points)
    circle_room = create_circle_footprint(3328, 256, 256, 16)

    for name, shape in (
        ("triangle_hollow", triangle),
        ("l_hollow", l_room),
        ("u_hollow", u_room),
        ("star_hollow", star_room),
        ("circle_hollow", circle_room),
    ):
        level.add_room(Room.from_footprint(name, shape, z=16, height=192))

    convex_solid = Solid(
        "convex_solid",
        footprint([(3840, 0), (4352, 0), (4352, 512), (3840, 512)]),
        z=16,
        height=192,
    )
    concave_solid = Solid(
        "concave_solid",
        footprint([
            (4608, 0), (5120, 0), (5120, 160),
            (4768, 160), (4768, 512), (4608, 512),
        ]),
        z=16,
        height=192,
    )
    level.add_solid(convex_solid)
    level.add_solid(concave_solid)
    project.add_level(level)

    exporter = Doom3MapExporter()

    output = exporter.export_project(
        project,
        PROJECT_ROOT
        / "examples"
        / "generated"
        / "dmd_m5_1_optimized_decomposition.map",
    )

    print("Doom 3 MAP generated:")
    print(output)


if __name__ == "__main__":
    main()
