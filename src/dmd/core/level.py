from dataclasses import dataclass, field

from dmd.core.deck import Deck
from dmd.core.geometry import Brush
from dmd.objects.room import Room


@dataclass
class Level:
    """An individual map that can contain decks and architectural objects."""

    name: str
    decks: list[Deck] = field(default_factory=list)
    rooms: list[Room] = field(default_factory=list)

    def add_deck(self, deck: Deck) -> None:
        self.decks.append(deck)

    def add_room(self, room: Room) -> None:
        self.rooms.append(room)

    def generate_brushes(self) -> list[Brush]:
        return [
            brush
            for room in self.rooms
            for brush in room.generate_brushes()
        ]
