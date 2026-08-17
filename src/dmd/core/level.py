from dataclasses import dataclass, field

from dmd.core.connection import Connection
from dmd.core.deck import Deck
from dmd.core.geometry import Brush
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room


@dataclass
class Level:
    """An individual map that can contain decks and architectural objects."""

    name: str
    decks: list[Deck] = field(default_factory=list)
    rooms: list[Room] = field(default_factory=list)
    corridors: list[Corridor] = field(default_factory=list)
    connections: list[Connection] = field(default_factory=list)

    def add_deck(self, deck: Deck) -> None:
        self.decks.append(deck)

    def add_room(self, room: Room) -> None:
        self.rooms.append(room)

    def add_corridor(self, corridor: Corridor) -> None:
        self.corridors.append(corridor)

    def add_connection(self, connection: Connection) -> None:
        self.connections.append(connection)

    def generate_brushes(self) -> list[Brush]:
        objects = [*self.rooms, *self.corridors]
        return [brush for obj in objects for brush in obj.generate_brushes()]
