from dataclasses import dataclass, field
from math import ceil

from dmd.core.connection import Connection
from dmd.core.deck import Deck
from dmd.core.geometry import Brush
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room
from dmd.objects.solid import Solid


@dataclass
class Level:
    """An individual map that can contain decks and architectural objects."""

    name: str
    decks: list[Deck] = field(default_factory=list)
    rooms: list[Room] = field(default_factory=list)
    corridors: list[Corridor] = field(default_factory=list)
    connections: list[Connection] = field(default_factory=list)
    solids: list[Solid] = field(default_factory=list)

    def __post_init__(self) -> None:
        deck_ids = [deck.id for deck in self.decks]
        deck_indexes = [deck.index for deck in self.decks]
        if len(deck_ids) != len(set(deck_ids)):
            raise ValueError("Duplicate Deck ID")
        if len(deck_indexes) != len(set(deck_indexes)):
            raise ValueError("Duplicate Deck index")

    def add_deck(self, deck: Deck) -> None:
        if any(existing.id == deck.id for existing in self.decks):
            raise ValueError(f"Duplicate Deck ID: {deck.id}")
        if any(existing.index == deck.index for existing in self.decks):
            raise ValueError(f"Duplicate Deck index: {deck.index}")
        self.decks.append(deck)

    def get_deck(self, deck_id: str) -> Deck:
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

    def generate_brushes(self) -> list[Brush]:
        objects = [*self.rooms, *self.corridors, *self.solids]
        return [brush for obj in objects for brush in obj.generate_brushes(self)]
