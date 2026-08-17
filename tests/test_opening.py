from pathlib import Path
import sys

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))


from dmd.objects.corridor import connect_rooms_with_corridor
from dmd.objects.opening import Opening, WallSide, split_wall_around_opening
from dmd.objects.room import Room


def make_room(name: str = "room", x: float = 0, y: float = 0) -> Room:
    return Room(name, x, y, 16, 512, 512, 256)


@pytest.mark.parametrize(
    ("width", "height", "message"),
    [(0, 64, "width"), (64, 0, "height")],
)
def test_opening_requires_positive_size(width: float, height: float, message: str):
    with pytest.raises(ValueError, match=message):
        Opening("invalid", 0, width, 16, height)


@pytest.mark.parametrize(
    "opening",
    [
        Opening("outside", 480, 64, 16, 128),
        Opening("below", 32, 64, 0, 128),
        Opening("tall", 32, 64, 16, 272),
    ],
)
def test_room_rejects_opening_outside_wall(opening: Opening):
    with pytest.raises(ValueError):
        make_room().add_wall_opening(WallSide.EAST, opening)


def test_floor_level_opening_produces_left_right_and_top_only():
    opening = Opening("passage", 160, 192, 16, 192)

    fragments = split_wall_around_opening(-16, 528, 16, 272, 160, opening)

    assert [fragment.name for fragment in fragments] == ["left", "right", "top"]
    assert all(fragment.min_u < fragment.max_u for fragment in fragments)
    assert all(fragment.min_z < fragment.max_z for fragment in fragments)
    for fragment in fragments:
        overlaps_open_u = fragment.min_u < 352 and fragment.max_u > 160
        overlaps_open_z = fragment.min_z < 208 and fragment.max_z > 16
        assert not (overlaps_open_u and overlaps_open_z)


def test_raised_opening_also_produces_bottom_fragment():
    opening = Opening("future_window", 160, 192, 80, 128)

    fragments = split_wall_around_opening(-16, 528, 16, 272, 160, opening)

    assert "bottom" in [fragment.name for fragment in fragments]


def test_x_connection_creates_facing_aligned_openings():
    room_a = make_room("room_a")
    room_b = make_room("room_b", x=1120)

    corridor = connect_rooms_with_corridor(
        "a_b", room_a, room_b, 192, 192, orientation="x",
    )
    opening_a = room_a.openings[WallSide.EAST][0]
    opening_b = room_b.openings[WallSide.WEST][0]

    assert opening_a.width == corridor.width == opening_b.width
    assert room_a.y + opening_a.offset + opening_a.width / 2 == corridor.y + corridor.width / 2
    assert room_b.y + opening_b.offset + opening_b.width / 2 == corridor.y + corridor.width / 2
    assert opening_a.bottom_z == corridor.z == opening_b.bottom_z
    assert opening_a.top_z == corridor.z + corridor.height == opening_b.top_z
    assert len(room_a.generate_shell().wall_brushes) == 6
    assert len(room_b.generate_shell().wall_brushes) == 6
    assert len(room_a.generate_brushes()) == 8
    assert len(room_b.generate_brushes()) == 8


def test_y_connection_creates_north_and_south_openings():
    room_a = make_room("room_a")
    room_b = make_room("room_b", y=1024)

    corridor = connect_rooms_with_corridor(
        "a_b", room_a, room_b, 192, 192, orientation="y",
    )

    assert WallSide.NORTH in room_a.openings
    assert WallSide.SOUTH in room_b.openings
    assert len(corridor.generate_brushes()) == 4
