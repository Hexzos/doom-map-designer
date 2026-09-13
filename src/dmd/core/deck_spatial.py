"""Pure bound-based Deck analysis and explicit M8.3 semantic relationships."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from dmd.core.deck_region import DeckBounds


DECK_SPATIAL_TOLERANCE = 1e-6


class XYRelation(str, Enum):
    NONE = "NONE"
    TOUCHING = "TOUCHING"
    PARTIAL = "PARTIAL"
    CONTAINED = "CONTAINED"
    IDENTICAL_OR_NEAR_IDENTICAL = "IDENTICAL_OR_NEAR_IDENTICAL"


class ZRelation(str, Enum):
    ABOVE = "ABOVE"
    BELOW = "BELOW"
    OVERLAPPING_Z = "OVERLAPPING_Z"
    TOUCHING_Z = "TOUCHING_Z"


@dataclass(frozen=True)
class DeckSpatialRelation:
    deck_a_id: str
    deck_b_id: str
    xy_relation: XYRelation
    xy_overlap_ratio: float
    xy_intersection_area: float
    z_relation: ZRelation
    vertical_gap: float
    stack_candidate: bool
    bounds_based: bool = True


def relation_from_bounds(
    deck_a_id: str, bounds_a: DeckBounds,
    deck_b_id: str, bounds_b: DeckBounds,
    tolerance: float = DECK_SPATIAL_TOLERANCE,
) -> DeckSpatialRelation:
    if tolerance < 0:
        raise ValueError("Spatial tolerance cannot be negative")
    dx = min(bounds_a.max_x, bounds_b.max_x) - max(bounds_a.min_x, bounds_b.min_x)
    dy = min(bounds_a.max_y, bounds_b.max_y) - max(bounds_a.min_y, bounds_b.min_y)
    intersection = max(0.0, dx) * max(0.0, dy)
    area_a = (bounds_a.max_x - bounds_a.min_x) * (bounds_a.max_y - bounds_a.min_y)
    area_b = (bounds_b.max_x - bounds_b.min_x) * (bounds_b.max_y - bounds_b.min_y)
    ratio = intersection / min(area_a, area_b) if min(area_a, area_b) > tolerance else 0.0

    if dx < -tolerance or dy < -tolerance:
        xy = XYRelation.NONE
    elif dx <= tolerance or dy <= tolerance:
        xy = XYRelation.TOUCHING
    else:
        same = all(abs(a - b) <= tolerance for a, b in (
            (bounds_a.min_x, bounds_b.min_x), (bounds_a.max_x, bounds_b.max_x),
            (bounds_a.min_y, bounds_b.min_y), (bounds_a.max_y, bounds_b.max_y),
        ))
        contains = (
            bounds_a.min_x <= bounds_b.min_x + tolerance
            and bounds_a.max_x >= bounds_b.max_x - tolerance
            and bounds_a.min_y <= bounds_b.min_y + tolerance
            and bounds_a.max_y >= bounds_b.max_y - tolerance
        ) or (
            bounds_b.min_x <= bounds_a.min_x + tolerance
            and bounds_b.max_x >= bounds_a.max_x - tolerance
            and bounds_b.min_y <= bounds_a.min_y + tolerance
            and bounds_b.max_y >= bounds_a.max_y - tolerance
        )
        xy = (XYRelation.IDENTICAL_OR_NEAR_IDENTICAL if same
              else XYRelation.CONTAINED if contains else XYRelation.PARTIAL)

    if abs(bounds_a.max_z - bounds_b.min_z) <= tolerance or abs(
            bounds_b.max_z - bounds_a.min_z) <= tolerance:
        z, gap = ZRelation.TOUCHING_Z, 0.0
    elif bounds_a.max_z < bounds_b.min_z:
        z, gap = ZRelation.BELOW, bounds_b.min_z - bounds_a.max_z
    elif bounds_a.min_z > bounds_b.max_z:
        z, gap = ZRelation.ABOVE, bounds_a.min_z - bounds_b.max_z
    else:
        z, gap = ZRelation.OVERLAPPING_Z, 0.0
    candidate = intersection > tolerance and z in {
        ZRelation.ABOVE, ZRelation.BELOW, ZRelation.TOUCHING_Z,
    }
    return DeckSpatialRelation(deck_a_id, deck_b_id, xy, ratio, intersection,
                               z, gap, candidate)


def relation_between(level, deck_a_id: str, deck_b_id: str) -> DeckSpatialRelation:
    level.get_deck(deck_a_id)
    level.get_deck(deck_b_id)
    if deck_a_id == deck_b_id:
        raise ValueError("Spatial relation requires two different Decks")
    bounds_a, bounds_b = level.deck_bounds(deck_a_id), level.deck_bounds(deck_b_id)
    if bounds_a is None or bounds_b is None:
        raise ValueError("Spatial relation requires non-empty Deck bounds")
    return relation_from_bounds(deck_a_id, bounds_a, deck_b_id, bounds_b)


@dataclass(frozen=True)
class DeckStack:
    id: str
    name: str
    deck_ids: tuple[str, ...]

    def __post_init__(self):
        if not self.id or not self.name:
            raise ValueError("DeckStack ID and name must not be empty")
        if not self.deck_ids or len(set(self.deck_ids)) != len(self.deck_ids):
            raise ValueError("DeckStack requires unique Deck IDs")


@dataclass
class DeckRelationshipModel:
    """Explicit semantics kept separate from calculated spatial evidence."""

    level: object
    stacks: list[DeckStack] = field(default_factory=list)
    parents: dict[str, str] = field(default_factory=dict)

    def add_stack(self, stack: DeckStack) -> None:
        if any(item.id == stack.id for item in self.stacks):
            raise ValueError(f"Duplicate DeckStack ID: {stack.id}")
        owned = {deck_id for item in self.stacks for deck_id in item.deck_ids}
        for deck_id in stack.deck_ids:
            self.level.get_deck(deck_id)
            if deck_id in owned:
                raise ValueError(f"Deck already belongs to a DeckStack: {deck_id}")
        self.stacks.append(stack)

    def stack_of(self, deck_id: str) -> DeckStack | None:
        self.level.get_deck(deck_id)
        return next((stack for stack in self.stacks if deck_id in stack.deck_ids), None)

    def set_parent(self, child_id: str, parent_id: str) -> None:
        self.level.get_deck(child_id)
        self.level.get_deck(parent_id)
        if child_id == parent_id:
            raise ValueError("Deck cannot parent itself")
        cursor = parent_id
        while cursor in self.parents:
            cursor = self.parents[cursor]
            if cursor == child_id:
                raise ValueError("Deck parent cycle detected")
        self.parents[child_id] = parent_id

    def remove_parent(self, child_id: str) -> None:
        self.parents.pop(child_id, None)

    def parent_of(self, child_id: str):
        parent_id = self.parents.get(child_id)
        return self.level.get_deck(parent_id) if parent_id else None

    def children_of(self, parent_id: str) -> list[object]:
        self.level.get_deck(parent_id)
        return [self.level.get_deck(child) for child, parent in self.parents.items()
                if parent == parent_id]

    def relation_between(self, deck_a_id: str, deck_b_id: str) -> DeckSpatialRelation:
        return relation_between(self.level, deck_a_id, deck_b_id)

    def stack_candidates(self, deck_id: str) -> list[DeckSpatialRelation]:
        self.level.get_deck(deck_id)
        return [relation for deck in self.level.decks if deck.id != deck_id
                and (relation := relation_between(self.level, deck_id, deck.id)).stack_candidate]
