from pathlib import Path
import importlib.util
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.deck_region import DeckBounds, DeckRegion
from dmd.core.deck_spatial import (
    DeckRelationshipModel, DeckStack, XYRelation, ZRelation,
    relation_between, relation_from_bounds,
)
from dmd.core.level import Level
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room


def bounds(x0, y0, z0, x1, y1, z1):
    return DeckBounds(x0, y0, z0, x1, y1, z1)


@pytest.mark.parametrize("other, expected, ratio", [
    (bounds(20, 0, 20, 30, 10, 30), XYRelation.NONE, 0),
    (bounds(10, 0, 20, 20, 10, 30), XYRelation.TOUCHING, 0),
    (bounds(5, 0, 20, 15, 10, 30), XYRelation.PARTIAL, .5),
    (bounds(2, 2, 20, 8, 8, 30), XYRelation.CONTAINED, 1),
    (bounds(0, 0, 20, 10, 10, 30), XYRelation.IDENTICAL_OR_NEAR_IDENTICAL, 1),
])
def test_bound_based_xy_classification_and_smaller_area_ratio(other, expected, ratio):
    relation = relation_from_bounds("a", bounds(0, 0, 0, 10, 10, 10), "b", other)
    assert relation.xy_relation is expected
    assert relation.xy_overlap_ratio == pytest.approx(ratio)
    assert relation.bounds_based is True


@pytest.mark.parametrize("other, forward, reverse, gap", [
    (bounds(0, 0, 20, 10, 10, 30), ZRelation.BELOW, ZRelation.ABOVE, 10),
    (bounds(0, 0, -20, 10, 10, -10), ZRelation.ABOVE, ZRelation.BELOW, 10),
    (bounds(0, 0, 10, 10, 10, 20), ZRelation.TOUCHING_Z, ZRelation.TOUCHING_Z, 0),
    (bounds(0, 0, 5, 10, 10, 20), ZRelation.OVERLAPPING_Z, ZRelation.OVERLAPPING_Z, 0),
])
def test_vertical_classification_is_symmetric(other, forward, reverse, gap):
    first = bounds(0, 0, 0, 10, 10, 10)
    ab = relation_from_bounds("a", first, "b", other)
    ba = relation_from_bounds("b", other, "a", first)
    assert (ab.z_relation, ba.z_relation) == (forward, reverse)
    assert ab.vertical_gap == ba.vertical_gap == gap


@pytest.mark.parametrize("other, candidate", [
    (bounds(0, 0, 20, 10, 10, 30), True),
    (bounds(5, 0, 20, 15, 10, 30), True),
    (bounds(10, 0, 20, 20, 10, 30), False),
    (bounds(20, 0, 20, 30, 10, 30), False),
    (bounds(0, 0, 5, 10, 10, 20), False),
])
def test_stack_candidate_is_only_geometric_evidence(other, candidate):
    relation = relation_from_bounds("a", bounds(0, 0, 0, 10, 10, 10), "b", other)
    assert relation.stack_candidate is candidate


def make_level():
    decks = [DeckRegion("a", "A"), DeckRegion("b", "B"),
             DeckRegion("c", "C"), DeckRegion("exterior", "Exterior")]
    rooms = [
        Room("a", 0, 0, 0, 128, 128, 128, deck_id="a"),
        Room("b", 0, 0, 256, 128, 128, 128, deck_id="b"),
        Room("c", 512, 0, 0, 128, 128, 128, deck_id="c"),
        Room("exterior", -128, -128, 0, 1024, 512, 160, deck_id="exterior"),
    ]
    return Level("spatial", decks=decks, rooms=rooms)


def test_relation_queries_current_aggregate_bounds_and_empty_deck_fails():
    level = make_level()
    assert relation_between(level, "a", "b").stack_candidate
    level.add_deck(DeckRegion("empty", "Empty"))
    assert level.deck_bounds("empty") is None
    with pytest.raises(ValueError, match="non-empty"):
        relation_between(level, "a", "empty")


def test_bounds_update_after_membership_change():
    level = make_level()
    before = level.deck_bounds("a")
    level.assign_to_deck(level.rooms[2], "a")
    after = level.deck_bounds("a")
    assert before.max_x < after.max_x


def test_multiple_local_stacks_have_single_membership_and_do_not_rewrite_z():
    level = make_level()
    model = DeckRelationshipModel(level)
    geometry = level.generate_brushes()
    z_values = [room.z for room in level.rooms]
    model.add_stack(DeckStack("building_a", "Building A", ("a", "b")))
    model.add_stack(DeckStack("building_b", "Building B", ("c",)))
    assert model.stack_of("a").id == "building_a"
    assert model.stack_of("c").id == "building_b"
    with pytest.raises(ValueError, match="already belongs"):
        model.add_stack(DeckStack("conflict", "Conflict", ("b", "c")))
    assert [room.z for room in level.rooms] == z_values
    assert level.generate_brushes() == geometry


def test_explicit_parent_cycle_protection_and_removal():
    model = DeckRelationshipModel(make_level())
    model.set_parent("a", "exterior")
    assert model.parent_of("a").id == "exterior"
    assert [deck.id for deck in model.children_of("exterior")] == ["a"]
    with pytest.raises(ValueError, match="itself"):
        model.set_parent("b", "b")
    model.set_parent("b", "a")
    with pytest.raises(ValueError, match="cycle"):
        model.set_parent("exterior", "b")
    model.remove_parent("a")
    assert model.parent_of("a") is None


def test_geometric_containment_never_creates_semantics_or_stack_membership():
    level = make_level()
    model = DeckRelationshipModel(level)
    relation = model.relation_between("exterior", "a")
    assert relation.xy_relation is XYRelation.CONTAINED
    assert model.parent_of("a") is None
    assert model.stack_of("exterior") is None
    model.add_stack(DeckStack("local", "Local", ("a", "b")))
    assert model.stack_of("exterior") is None


def test_same_z_different_decks_remain_distinct_and_not_stack_candidates():
    level = make_level()
    relation = relation_between(level, "a", "exterior")
    assert relation.z_relation is ZRelation.OVERLAPPING_Z
    assert not relation.stack_candidate
    assert level.get_deck("a") != level.get_deck("exterior")


def test_demo_map_excludes_all_spatial_and_semantic_metadata(tmp_path):
    path = ROOT / "tests"/"support"/"generate_stacked_decks.py"
    spec = importlib.util.spec_from_file_location("m8_3_demo", path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    project, report = module.build_demo()
    output = tmp_path / "demo.map"
    Doom3MapExporter().export_project(project, output)
    text = output.read_text()
    assert "brushDef3" in text
    assert all(token not in text for token in ("deck_stack", "deck_parent", "vertical_gap"))
    assert report["deck_stacks"] and report["relationships"]
