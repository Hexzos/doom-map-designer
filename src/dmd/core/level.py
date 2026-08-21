from dataclasses import dataclass, field
from math import ceil

from dmd.core.connection import Connection
from dmd.core.deck import Deck
from dmd.core.deck_region import DEFAULT_DECK, DEFAULT_DECK_ID, DeckBounds, DeckRegion
from dmd.core.geometry import Brush
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room
from dmd.objects.solid import Solid


@dataclass
class Level:
    """An individual map that can contain decks and architectural objects."""

    name: str
    decks: list[Deck | DeckRegion] = field(default_factory=list)
    rooms: list[Room] = field(default_factory=list)
    corridors: list[Corridor] = field(default_factory=list)
    connections: list[Connection] = field(default_factory=list)
    solids: list[Solid] = field(default_factory=list)
    # Approved pre-extrusion records. They carry Deck/Z semantics but generate
    # no brushes until explicitly materialized by the extrusion pipeline.
    incoming_layouts: list[object] = field(default_factory=list)
    connector_records: list[object] = field(default_factory=list)
    connector_reservations: list[object] = field(default_factory=list)
    # M9 committed semantic openings. Geometry remains owned by Room shells.
    opening_records: list[object] = field(default_factory=list)
    svg_import_sources: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        deck_ids = [deck.id for deck in self.decks]
        deck_indexes = [deck.index for deck in self.decks if hasattr(deck, "index")]
        if len(deck_ids) != len(set(deck_ids)):
            raise ValueError("Duplicate Deck ID")
        if len(deck_indexes) != len(set(deck_indexes)):
            raise ValueError("Duplicate Deck index")

    def add_deck(self, deck: Deck | DeckRegion) -> None:
        if any(existing.id == deck.id for existing in self.decks):
            raise ValueError(f"Duplicate Deck ID: {deck.id}")
        if (hasattr(deck, "index") and
                any(hasattr(existing, "index") and existing.index == deck.index
                    for existing in self.decks)):
            raise ValueError(f"Duplicate Deck index: {deck.index}")
        self.decks.append(deck)

    def get_deck(self, deck_id: str) -> Deck | DeckRegion:
        if deck_id == DEFAULT_DECK_ID and not any(
                deck.id == DEFAULT_DECK_ID for deck in self.decks):
            return DEFAULT_DECK
        for deck in self.decks:
            if deck.id == deck_id:
                return deck
        raise ValueError(f"Unknown Deck ID: {deck_id}")

    def get_decks_by_height(self) -> list[Deck]:
        return sorted(self.decks, key=lambda deck: deck.base_z)

    def get_rooms_on_deck(self, deck_id: str) -> list[Room]:
        self.get_deck(deck_id)
        return [room for room in self.rooms if room.deck_id == deck_id]

    def get_corridors_on_deck(self, deck_id: str) -> list[Corridor]:
        self.get_deck(deck_id)
        return [corridor for corridor in self.corridors if corridor.deck_id == deck_id]

    def get_solids_on_deck(self, deck_id: str) -> list[Solid]:
        self.get_deck(deck_id)
        return [solid for solid in self.solids if solid.deck_id == deck_id]

    def get_deck_occupied_range(self, deck_id: str) -> tuple[float, float] | None:
        objects = [
            *self.get_rooms_on_deck(deck_id),
            *self.get_corridors_on_deck(deck_id),
            *self.get_solids_on_deck(deck_id),
        ]
        if not objects:
            return None
        return (
            min(obj.outer_bottom_z(self) for obj in objects),
            max(obj.outer_top_z(self) for obj in objects),
        )

    def suggest_next_deck_z(
        self,
        lower_deck_id: str,
        clearance: float = 64,
        grid_size: float = 16,
    ) -> float:
        occupied_range = self.get_deck_occupied_range(lower_deck_id)
        if occupied_range is None:
            raise ValueError("Cannot suggest Z from an empty Deck")
        return ceil((occupied_range[1] + clearance) / grid_size) * grid_size

    def get_overlapping_deck_pairs(self) -> list[tuple[Deck, Deck]]:
        occupied = [
            (deck, self.get_deck_occupied_range(deck.id))
            for deck in self.get_decks_by_height()
        ]
        overlaps = []
        for (lower, lower_range), (upper, upper_range) in zip(occupied, occupied[1:]):
            if lower_range and upper_range and lower_range[1] >= upper_range[0]:
                overlaps.append((lower, upper))
        return overlaps

    def add_room(self, room: Room) -> None:
        self.rooms.append(room)

    def add_corridor(self, corridor: Corridor) -> None:
        self.corridors.append(corridor)

    def add_connection(self, connection: Connection) -> None:
        self.connections.append(connection)

    def add_solid(self, solid: Solid) -> None:
        self.solids.append(solid)

    def iter_architectural_objects(self):
        yield from self.rooms
        yield from self.corridors
        yield from self.solids

    def deck_of(self, obj) -> Deck | DeckRegion:
        """Return primary organizational Deck; unassigned legacy objects are default."""
        if not any(candidate is obj for candidate in self.iter_architectural_objects()):
            raise ValueError("Object is not a member of this Level")
        return self.get_deck(obj.deck_id or DEFAULT_DECK_ID)

    def members_of(self, deck_id: str) -> list[object]:
        self.get_deck(deck_id)
        return [obj for obj in self.iter_architectural_objects()
                if (obj.deck_id or DEFAULT_DECK_ID) == deck_id]

    def objects_by_type(self, deck_id: str, object_type: type) -> list[object]:
        return [obj for obj in self.members_of(deck_id) if isinstance(obj, object_type)]

    def assign_to_deck(self, obj, deck_id: str) -> None:
        self.get_deck(deck_id)
        if not any(candidate is obj for candidate in self.iter_architectural_objects()):
            raise ValueError("Object is not a member of this Level")
        obj.deck_id = deck_id

    def remove_deck(self, deck_id: str) -> Deck | DeckRegion:
        if deck_id == DEFAULT_DECK_ID:
            raise ValueError("Default Deck cannot be removed")
        deck = self.get_deck(deck_id)
        if self.members_of(deck_id):
            raise ValueError("Cannot remove a Deck while it has members")
        self.decks.remove(deck)
        return deck

    def validate_deck_membership(self) -> None:
        identities = [id(obj) for obj in self.iter_architectural_objects()]
        if len(identities) != len(set(identities)):
            raise ValueError("Duplicate architectural object membership")
        for obj in self.iter_architectural_objects():
            self.get_deck(obj.deck_id or DEFAULT_DECK_ID)

    def deck_bounds(self, deck_id: str) -> DeckBounds | None:
        members = self.members_of(deck_id)
        if not members:
            return None
        xy_bounds = []
        for obj in members:
            if isinstance(obj, Room):
                xy_bounds.append(obj.bounds)
            else:
                xy_bounds.append(obj.footprint.bounds)
        return DeckBounds(
            min(item.min_x for item in xy_bounds),
            min(item.min_y for item in xy_bounds),
            min(obj.outer_bottom_z(self) for obj in members),
            max(item.max_x for item in xy_bounds),
            max(item.max_y for item in xy_bounds),
            max(obj.outer_top_z(self) for obj in members),
        )

    def generate_brushes(self) -> list[Brush]:
        objects = [*self.rooms, *self.corridors, *self.solids]
        return [brush for obj in objects for brush in obj.generate_brushes(self)]
