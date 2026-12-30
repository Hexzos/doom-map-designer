from dataclasses import replace
from pathlib import Path
import importlib.util
import json
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.deck_region import DEFAULT_DECK_ID, DeckRegion
from dmd.core.height_profile import BuiltInHeight, CustomHeight
from dmd.core.level import Level
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room


def load_demo():
    path = ROOT / "tests"/"support"/"generate_deck_regions.py"
    spec = importlib.util.spec_from_file_location("m8_2_demo", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_deck_region_has_stable_id_display_name_and_optional_reference():
    deck = DeckRegion("deck_main", "Main", reference_z=64, display_order=2)
    renamed = replace(deck, name="Operations")
    assert renamed.id == deck.id == "deck_main"
    assert renamed.name == "Operations"
    assert renamed.reference_z == 64


@pytest.mark.parametrize("deck", [
    lambda: DeckRegion("", "Main"),
    lambda: DeckRegion("main", ""),
    lambda: DeckRegion("main", "Main", reference_z=float("inf")),
])
def test_invalid_deck_region_is_rejected(deck):
    with pytest.raises((ValueError, TypeError)):
        deck()


def test_default_deck_is_implicit_and_backward_compatible():
    room = Room("legacy", 0, 0, 0, 128, 128, 160)
    level = Level("legacy", rooms=[room])
    assert level.deck_of(room).id == DEFAULT_DECK_ID
    assert level.members_of(DEFAULT_DECK_ID) == [room]


def test_explicit_assignment_queries_and_one_primary_deck():
    room = Room("room", 0, 0, 0, 128, 128, 160)
    main = DeckRegion("main", "Main")
    upper = DeckRegion("upper", "Upper")
    level = Level("test", decks=[main, upper], rooms=[room])
    level.assign_to_deck(room, "main")
    assert level.deck_of(room) is main
    assert level.members_of("main") == [room]
    level.assign_to_deck(room, "upper")
    assert level.deck_of(room) is upper
    assert level.members_of("main") == []
    assert level.members_of("upper") == [room]


def test_duplicate_and_invalid_deck_references_are_rejected():
    with pytest.raises(ValueError, match="Duplicate Deck ID"):
        Level("bad", decks=[DeckRegion("a", "A"), DeckRegion("a", "Again")])
    room = Room("room", 0, 0, 0, 128, 128, 160, deck_id="missing")
    level = Level("bad-ref", rooms=[room])
    with pytest.raises(ValueError, match="Unknown Deck ID"):
        level.validate_deck_membership()
    with pytest.raises(ValueError, match="Unknown Deck ID"):
        level.assign_to_deck(room, "missing")
    duplicated = Level("duplicate-member", rooms=[room, room])
    with pytest.raises(ValueError, match="Duplicate architectural object"):
        duplicated.validate_deck_membership()


def test_reference_z_never_implicitly_becomes_object_base_z():
    room = Room("room", 0, 0, None, 128, 128, 160, deck_id="main")
    level = Level("test", decks=[DeckRegion("main", "Main", reference_z=256)], rooms=[room])
    with pytest.raises(ValueError, match="organizational"):
        room.effective_z(level)


def test_deck_deletion_refuses_members_and_default_but_allows_empty():
    room = Room("room", 0, 0, 0, 128, 128, 160, deck_id="main")
    level = Level("test", decks=[DeckRegion("main", "Main"),
                                 DeckRegion("empty", "Empty")], rooms=[room])
    with pytest.raises(ValueError, match="has members"):
        level.remove_deck("main")
    with pytest.raises(ValueError, match="Default"):
        level.remove_deck(DEFAULT_DECK_ID)
    assert level.remove_deck("empty").id == "empty"


def test_same_deck_supports_different_absolute_z_heights_and_types():
    deck = DeckRegion("main", "Main", reference_z=999)
    room_a = Room("a", 0, 0, 0, 128, 128, BuiltInHeight("doom3_160"), deck_id="main")
    room_b = Room("b", 256, 0, 16, 128, 128, CustomHeight(176), deck_id="main")
    corridor = Corridor("c", 0, 256, 0, 64, 256, BuiltInHeight("doom3_144"),
                        orientation="x", deck_id="main")
    level = Level("test", decks=[deck], rooms=[room_a, room_b], corridors=[corridor])
    assert [obj.effective_z(level) for obj in level.members_of("main")] == [0, 16, 0]
    assert [obj.clear_height for obj in level.members_of("main")] == [160, 176, 144]
    assert len(level.objects_by_type("main", Room)) == 2


def test_different_decks_can_share_z_and_height_profile():
    a = Room("a", 0, 0, 64, 128, 128, BuiltInHeight("doom3_160"), deck_id="a")
    b = Room("b", 256, 0, 64, 128, 128, BuiltInHeight("doom3_160"), deck_id="b")
    level = Level("test", decks=[DeckRegion("a", "A"), DeckRegion("b", "B")],
                  rooms=[a, b])
    assert level.deck_of(a) != level.deck_of(b)
    assert a.effective_z(level) == b.effective_z(level) == 64
    assert a.height_selection == b.height_selection


def test_reassignment_preserves_vertical_state_and_brush_geometry():
    room = Room("room", 3.5, 7.25, 32, 128, 96, CustomHeight(176),
                wall_thickness=32, deck_id="a")
    level = Level("test", decks=[DeckRegion("a", "A"), DeckRegion("b", "B", 4096)],
                  rooms=[room])
    state = (room.z, room.clear_height, room.wall_thickness, room.generate_brushes(level))
    level.assign_to_deck(room, "b")
    assert (room.z, room.clear_height, room.wall_thickness) == state[:3]
    assert room.generate_brushes(level) == state[3]


def test_deck_bounds_unions_member_xy_and_structural_z():
    room_a = Room("a", 0, 0, 0, 128, 128, 160, deck_id="main")
    room_b = Room("b", 256, 64, 32, 64, 96, 128, deck_id="main")
    level = Level("test", decks=[DeckRegion("main", "Main")], rooms=[room_a, room_b])
    bounds = level.deck_bounds("main")
    assert bounds is not None
    assert (bounds.min_x, bounds.min_y, bounds.min_z) == (-16, -16, -16)
    assert (bounds.max_x, bounds.max_y, bounds.max_z) == (336, 176, 176)


def test_demo_report_and_map_export_contain_separate_semantics(tmp_path):
    project, report = load_demo().build_demo()
    output = tmp_path / "deck.map"
    Doom3MapExporter().export_project(project, output)
    map_text = output.read_text()
    assert "brushDef3" in map_text
    assert "deck_main" not in map_text and "deck_upper" not in map_text
    assert [deck["id"] for deck in report["decks"]] == ["deck_main", "deck_upper"]
    assert json.loads(json.dumps(report)) == report
