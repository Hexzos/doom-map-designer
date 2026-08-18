from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))


from dmd.core.config import DEFAULT_GRID_SIZE
from dmd.core.deck import Deck
from dmd.core.footprint import Edge2D, Point2D
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.core.shell import SurfaceRole
from dmd.objects.ceiling import Ceiling
from dmd.objects.floor import Floor
from dmd.objects.room import Room
from dmd.objects.wall import Wall


def make_room() -> Room:
    return Room("room", 0, 0, 16, 512, 512, 256)


def test_default_grid_is_sixteen_units():
    assert DEFAULT_GRID_SIZE == 16


def test_structural_surface_roles_are_distinct():
    edge = Edge2D(Point2D(0, 0), Point2D(64, 0))

    assert Floor().role is SurfaceRole.FLOOR
    assert Wall(edge).role is SurfaceRole.WALL
    assert Ceiling().role is SurfaceRole.CEILING


def test_rectangular_room_generates_hollow_shell():
    room = make_room()
    shell = room.generate_shell()

    assert len(shell.floor_brushes) == 1
    assert len(shell.wall_brushes) == 4
    assert len(shell.ceiling_brushes) == 1
    assert isinstance(shell.floor_brushes, list)
    assert isinstance(shell.ceiling_brushes, list)
    assert len(room.generate_brushes()) == 6


def test_project_can_generate_rooms_owned_by_a_level():
    deck = Deck(id="deck_1", name="Deck 1", index=1, base_z=384)
    level = Level(name="level_one", decks=[deck], rooms=[make_room()])
    project = Project(name="Campaign", levels=[level])

    assert len(project.generate_brushes()) == 6
