from pathlib import Path
import math
import sys

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))


from dmd.core.deck import Deck
from dmd.core.level import Level
from dmd.objects.corridor import Corridor, connect_rooms_with_corridor
from dmd.objects.opening import WallSide
from dmd.objects.room import Room


def test_deck_creation_and_negative_index():
    deck = Deck("deck_-1", "Basement", -1, -384)

    assert deck.id == "deck_-1"
    assert deck.index == -1
    assert deck.base_z == -384


def test_deck_rejects_non_finite_base_z():
    with pytest.raises(ValueError, match="finite"):
        Deck("invalid", "Invalid", 0, math.inf)


def test_level_add_lookup_order_and_duplicate_validation():
    level = Level("test")
    upper = Deck("upper", "Upper", 1, 384)
    lower = Deck("lower", "Lower", 0, 0)
    level.add_deck(upper)
    level.add_deck(lower)

    assert level.get_deck("lower") is lower
    assert level.get_decks_by_height() == [lower, upper]
    with pytest.raises(ValueError, match="ID"):
        level.add_deck(Deck("lower", "Duplicate", 2, 768))
    with pytest.raises(ValueError, match="index"):
        level.add_deck(Deck("other", "Duplicate", 1, 768))


def test_unknown_deck_reference_fails_during_resolution():
    room = Room("room", 0, 0, None, 512, 512, 256, deck_id="missing")

    with pytest.raises(ValueError, match="Unknown Deck ID"):
        room.effective_z(Level("test"))


def test_effective_z_uses_deck_and_offset():
    level = Level("test", decks=[Deck("upper", "Upper", 1, 384)])
    room_a = Room("a", 0, 0, None, 512, 512, 256, deck_id="upper")
    room_b = Room(
        "b", 0, 0, None, 512, 512, 256, deck_id="upper", z_offset=64,
    )

    assert room_a.effective_z(level) == 384
    assert room_b.effective_z(level) == 448


def test_explicit_z_has_priority_and_preserves_legacy_geometry():
    level = Level("test", decks=[Deck("upper", "Upper", 1, 384)])
    room = Room(
        "room", 0, 0, 512, 512, 512, 256,
        deck_id="upper", z_offset=64,
    )
    legacy_room = Room("legacy", 0, 0, 16, 512, 512, 256)

    assert room.effective_z(level) == 512
    assert len(legacy_room.generate_brushes()) == 6


def test_corridor_deck_assignment_and_effective_z():
    level = Level("test", decks=[Deck("upper", "Upper", 1, 384)])
    corridor = Corridor(
        "corridor", 0, 0, None, 192, 512, 192,
        deck_id="upper",
        z_offset=64,
    )

    assert corridor.deck_id == "upper"
    assert corridor.effective_z(level) == 448
    assert len(corridor.generate_brushes(level)) == 4


def test_occupied_range_and_suggested_next_deck_z_use_outer_shell():
    level = Level("test")
    level.add_deck(Deck("lower", "Lower", 0, 16))
    level.add_room(Room(
        "room", 0, 0, None, 512, 512, 256, deck_id="lower",
    ))

    assert level.get_deck_occupied_range("lower") == (0, 288)
    assert level.suggest_next_deck_z("lower", clearance=64) == 352


def test_multiple_decks_generate_separated_geometry_and_detect_overlap():
    level = Level("test")
    level.add_deck(Deck("lower", "Lower", 0, 16))
    level.add_deck(Deck("upper", "Upper", 1, 400))
    level.add_room(Room(
        "lower_room", 0, 0, None, 512, 512, 256, deck_id="lower",
    ))
    level.add_room(Room(
        "upper_room", 0, 0, None, 512, 512, 256,
        deck_id="upper", z_offset=32,
    ))

    assert len(level.generate_brushes()) == 12
    assert level.get_overlapping_deck_pairs() == []


def test_same_deck_z_offset_moves_entire_room_geometry_by_sixty_four():
    level = Level("offset", decks=[Deck("deck_0", "Main Deck", 0, 16)])
    room_a = Room(
        "room_a", 0, 0, None, 512, 512, 256,
        deck_id="deck_0",
        z_offset=0,
    )
    room_b = Room(
        "room_b", 0, 0, None, 512, 512, 256,
        deck_id="deck_0",
        z_offset=64,
    )

    assert room_a.deck_id == room_b.deck_id == "deck_0"
    assert room_a.effective_z(level) == 16
    assert room_b.effective_z(level) == 80
    assert room_b.effective_z(level) - room_a.effective_z(level) == 64
    assert room_b.outer_bottom_z(level) == room_a.outer_bottom_z(level) + 64
    assert room_b.outer_top_z(level) == room_a.outer_top_z(level) + 64

    brushes_a = room_a.generate_brushes(level)
    brushes_b = room_b.generate_brushes(level)
    assert len(brushes_a) == len(brushes_b) == 6
    for brush_a, brush_b in zip(brushes_a, brushes_b):
        for plane_a, plane_b in zip(brush_a.planes, brush_b.planes):
            assert (plane_a.a, plane_a.b, plane_a.c) == (
                plane_b.a, plane_b.b, plane_b.c,
            )
            expected_delta = 64 * -plane_a.c
            assert plane_b.d - plane_a.d == expected_delta


def test_final_multideck_layout_keeps_geometry_and_connections_independent():
    level = Level("multideck")
    level.add_deck(Deck("deck_0", "Lower", 0, 16))
    level.add_deck(Deck("deck_1", "Upper", 1, 400))
    room_a = Room("a", 0, 0, None, 512, 512, 256, deck_id="deck_0")
    room_b = Room("b", 1024, 0, None, 512, 512, 256, deck_id="deck_0")
    room_c = Room("c", 256, 640, None, 512, 512, 256, deck_id="deck_1")
    room_d = Room("d", 1280, 640, None, 512, 512, 256, deck_id="deck_1")
    room_e = Room(
        "e", 768, 1280, None, 512, 512, 256,
        deck_id="deck_1", z_offset=64,
    )
    corridor_ab = connect_rooms_with_corridor(
        "ab", room_a, room_b, 192, 192, "x", level=level,
    )
    corridor_cd = connect_rooms_with_corridor(
        "cd", room_c, room_d, 192, 192, "x", level=level,
    )
    for room in (room_a, room_b, room_c, room_d, room_e):
        level.add_room(room)
    level.add_corridor(corridor_ab)
    level.add_corridor(corridor_cd)

    assert len(level.decks) == 2
    assert len({deck.id for deck in level.decks}) == 2
    assert len({deck.index for deck in level.decks}) == 2
    assert level.get_deck("deck_0").base_z != level.get_deck("deck_1").base_z
    assert (room_a.x, room_a.y) == (0, 0)
    assert (room_c.x, room_c.y) == (256, 640)
    assert room_a.effective_z(level) == room_b.effective_z(level) == 16
    assert room_c.effective_z(level) == room_d.effective_z(level) == 400
    assert room_e.effective_z(level) == 464
    assert level.get_deck_occupied_range("deck_0")[1] < level.get_deck_occupied_range("deck_1")[0]
    assert level.get_overlapping_deck_pairs() == []
    assert len(level.connections) == 4
    assert len(level.get_rooms_on_deck("deck_0")) == 2
    assert len(level.get_rooms_on_deck("deck_1")) == 3
    assert len(level.get_corridors_on_deck("deck_0")) == 1
    assert len(level.get_corridors_on_deck("deck_1")) == 1

    for connection in level.connections:
        owner_decks = {
            connection.connector_a.owner.deck_id,
            connection.connector_b.owner.deck_id,
        }
        assert len(owner_decks) == 1
    assert room_a.openings[WallSide.EAST][0].bottom_z == 16
    assert room_c.openings[WallSide.EAST][0].bottom_z == 400
    assert corridor_cd.start_connector.position.z > corridor_ab.start_connector.position.z
    assert len(level.generate_brushes()) == 46
