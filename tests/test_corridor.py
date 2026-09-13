from pathlib import Path
import sys

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))


from dmd.core.level import Level
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room


def make_corridor(
    start_cap: bool = False,
    end_cap: bool = False,
    orientation: str = "y",
) -> Corridor:
    return Corridor(
        name="corridor",
        x=0,
        y=0,
        z=16,
        width=192,
        length=512,
        height=192,
        start_cap=start_cap,
        end_cap=end_cap,
        orientation=orientation,
    )


@pytest.mark.parametrize("orientation", ["x", "y"])
@pytest.mark.parametrize(
    ("start_cap", "end_cap", "expected_brushes"),
    [
        (False, False, 4),
        (True, False, 5),
        (False, True, 5),
        (True, True, 6),
    ],
)
def test_corridor_cap_configurations(
    start_cap: bool,
    end_cap: bool,
    expected_brushes: int,
    orientation: str,
):
    corridor = make_corridor(
        start_cap=start_cap,
        end_cap=end_cap,
        orientation=orientation,
    )

    assert len(corridor.generate_brushes()) == expected_brushes


def test_open_corridor_shell_has_two_side_walls():
    shell = make_corridor().generate_shell()

    assert len(shell.floor_brushes) == 1
    assert len(shell.wall_brushes) == 2
    assert len(shell.ceiling_brushes) == 1


def test_closed_corridor_shell_has_side_walls_and_caps():
    shell = make_corridor(start_cap=True, end_cap=True).generate_shell()

    assert len(shell.floor_brushes) == 1
    assert len(shell.wall_brushes) == 4
    assert len(shell.ceiling_brushes) == 1


@pytest.mark.parametrize(
    ("orientation", "expected_x_span", "expected_y_span"),
    [("x", 512, 192), ("y", 192, 512)],
)
def test_corridor_orientation_controls_footprint_bounds(
    orientation: str,
    expected_x_span: float,
    expected_y_span: float,
):
    footprint = make_corridor(orientation=orientation).footprint
    xs = [point.x for point in footprint.points]
    ys = [point.y for point in footprint.points]

    assert max(xs) - min(xs) == expected_x_span
    assert max(ys) - min(ys) == expected_y_span


def test_corridor_rejects_unknown_orientation():
    with pytest.raises(ValueError, match="orientation must be 'x' or 'y'"):
        make_corridor(orientation="z")


def test_level_collects_rooms_and_corridor():
    level = Level(name="M2.1")
    level.add_room(Room("room_a", 0, 0, 16, 512, 512, 256))
    level.add_corridor(make_corridor(start_cap=True, end_cap=True))
    level.add_room(Room("room_b", 1024, 0, 16, 512, 512, 256))

    assert len(level.rooms) == 2
    assert len(level.corridors) == 1
    assert len(level.generate_brushes()) == 18


def test_x_corridor_between_rooms_spans_facing_shell_boundaries():
    room_a = Room("room_a", 0, 0, 16, 512, 512, 256)
    room_b = Room("room_b", 1120, 0, 16, 512, 512, 256)

    corridor = Corridor.between_rooms(
        "a_to_b", room_a, room_b, width=192, height=192, orientation="x",
    )

    assert corridor.x == room_a.bounds.max_x
    assert corridor.x + corridor.length == room_b.bounds.min_x
    assert corridor.length == room_b.bounds.min_x - room_a.bounds.max_x
    assert corridor.y + corridor.width / 2 == room_a.interior_bounds.center_y
    assert corridor.start_cap is False
    assert corridor.end_cap is False
    assert len(corridor.generate_brushes()) == 4


def test_y_corridor_between_rooms_spans_facing_shell_boundaries():
    room_a = Room("room_a", 0, 0, 16, 512, 512, 256)
    room_b = Room("room_b", 0, 1024, 16, 512, 512, 256)

    corridor = Corridor.between_rooms(
        "a_to_b", room_a, room_b, width=192, height=192, orientation="y",
    )

    assert corridor.y == room_a.bounds.max_y
    assert corridor.y + corridor.length == room_b.bounds.min_y
    assert corridor.x + corridor.width / 2 == room_a.interior_bounds.center_x


def test_between_rooms_rejects_overlap_or_reverse_order():
    room_a = Room("room_a", 0, 0, 16, 512, 512, 256)
    room_b = Room("room_b", 256, 0, 16, 512, 512, 256)

    with pytest.raises(ValueError, match="valid horizontal corridor span"):
        Corridor.between_rooms(
            "invalid", room_a, room_b, 192, 192, orientation="x",
        )


def test_between_rooms_rejects_insufficient_transverse_overlap():
    room_a = Room("room_a", 0, 0, 16, 512, 512, 256)
    room_b = Room("room_b", 1024, 448, 16, 512, 512, 256)

    with pytest.raises(ValueError, match="valid horizontal corridor span"):
        Corridor.between_rooms(
            "invalid", room_a, room_b, 192, 192, orientation="x",
        )
