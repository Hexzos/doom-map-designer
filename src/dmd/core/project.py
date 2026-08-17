from dataclasses import dataclass, field

from dmd.core.geometry import Brush
from dmd.core.level import Level
from dmd.objects.room import Room


@dataclass
class Project:
    """Collection of architectural objects that make up a DMD map."""

    name: str
    levels: list[Level] = field(default_factory=list)
    # Direct rooms remain supported for M1 compatibility.
    rooms: list[Room] = field(default_factory=list)

    def add_level(self, level: Level) -> None:
        self.levels.append(level)

    def add_room(self, room: Room) -> None:
        self.rooms.append(room)

    def generate_brushes(self) -> list[Brush]:
        """Return all direct and level-owned room brushes."""
        return [
            brush
            for room in self.iter_rooms()
            for brush in room.generate_brushes()
        ]

    def iter_rooms(self):
        yield from self.rooms
        for level in self.levels:
            yield from level.rooms
