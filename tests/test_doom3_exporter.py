from pathlib import Path
import sys

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))


from dmd.core.project import Project
from dmd.core.level import Level
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.corridor import Corridor, connect_rooms_with_corridor
from dmd.objects.room import Room


def make_room(name: str, x: float = 0) -> Room:
    return Room(
        name=name,
        x=x,
        y=0,
        z=16,
        width=512,
        depth=512,
        height=256,
    )


def test_project_starts_without_rooms():
    project = Project(name="Empty")

    assert len(project.rooms) == 0


def test_add_room_increases_room_count():
    project = Project(name="One room")

    project.add_room(make_room("room_a"))

    assert len(project.rooms) == 1


@pytest.mark.parametrize(
    ("room_count", "expected_brush_count"),
    [(1, 6), (2, 12)],
)
def test_project_generates_all_room_brushes(
    room_count: int,
    expected_brush_count: int,
):
    project = Project(name="Brush count")
    for index in range(room_count):
        project.add_room(make_room(f"room_{index}", x=index * 1024))

    assert len(project.generate_brushes()) == expected_brush_count


def test_export_two_room_project(tmp_path: Path):
    project = Project(name="DMD M1 Test")
    project.add_room(make_room("room_a"))
    project.add_room(make_room("room_b", x=1024))

    output_path = Doom3MapExporter().export_project(
        project,
        tmp_path / "two_rooms.map",
    )
    map_text = output_path.read_text(encoding="utf-8")

    assert "Version 2" in map_text
    assert '"classname" "worldspawn"' in map_text
    assert map_text.count("brushDef3") == 12
    assert '"classname" "info_player_start"' in map_text
    assert '"classname" "light"' in map_text
    assert "// primitive 0" in map_text
    assert "// primitive 11" in map_text


def test_export_empty_project_raises_clear_error(tmp_path: Path):
    project = Project(name="Empty")

    with pytest.raises(ValueError, match="Project contains no rooms"):
        Doom3MapExporter().export_project(project, tmp_path / "empty.map")


def test_export_level_with_rooms_and_closed_corridor(tmp_path: Path):
    level = Level(name="M2.1")
    level.add_room(make_room("room_a"))
    level.add_corridor(Corridor(
        "corridor_a", 672, 0, 16, 192, 512, 192,
        start_cap=True,
        end_cap=True,
        orientation="x",
    ))
    level.add_room(make_room("room_b", x=1024))
    project = Project(name="M2.1", levels=[level])

    output_path = Doom3MapExporter().export_project(
        project,
        tmp_path / "m2_corridor.map",
    )
    map_text = output_path.read_text(encoding="utf-8")

    assert "Version 2" in map_text
    assert '"classname" "worldspawn"' in map_text
    assert map_text.count("brushDef3") == 18
    assert "// primitive 0" in map_text
    assert "// primitive 17" in map_text
    assert "// primitive 18" not in map_text
    assert map_text.count('"classname" "info_player_start"') == 1
    assert map_text.count('"classname" "light"') == 1


def test_export_room_to_room_corridor_level(tmp_path: Path):
    room_a = make_room("room_a")
    room_b = make_room("room_b", x=1120)
    corridor = Corridor.between_rooms(
        "corridor_a_b",
        room_a,
        room_b,
        width=192,
        height=192,
        orientation="x",
    )
    level = Level(
        name="M2.2",
        rooms=[room_a, room_b],
        corridors=[corridor],
    )

    output_path = Doom3MapExporter().export_project(
        Project(name="M2.2", levels=[level]),
        tmp_path / "room_to_room.map",
    )
    map_text = output_path.read_text(encoding="utf-8")

    assert map_text.count("brushDef3") == 16
    assert "// primitive 0" in map_text
    assert "// primitive 15" in map_text
    assert "// primitive 16" not in map_text


def test_export_room_connection_with_openings(tmp_path: Path):
    room_a = make_room("room_a")
    room_b = make_room("room_b", x=1120)
    corridor = connect_rooms_with_corridor(
        "corridor_a_b", room_a, room_b, 192, 192, orientation="x",
    )
    level = Level(
        name="M2.3",
        rooms=[room_a, room_b],
        corridors=[corridor],
    )

    output_path = Doom3MapExporter().export_project(
        Project(name="M2.3", levels=[level]),
        tmp_path / "openings.map",
    )
    map_text = output_path.read_text(encoding="utf-8")

    assert map_text.count("brushDef3") == 20
    assert "// primitive 19" in map_text
    assert "// primitive 20" not in map_text
