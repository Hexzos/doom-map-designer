from dataclasses import dataclass, field

from dmd.core.geometry import Brush
from dmd.core.level import Level
from dmd.core.patch import PatchSurface
from dmd.objects.room import Room


@dataclass
class Project:
    """Collection of architectural objects that make up a DMD map."""

    name: str
    levels: list[Level] = field(default_factory=list)
    # Direct rooms remain supported for M1 compatibility.
    rooms: list[Room] = field(default_factory=list)
    patches: list[PatchSurface] = field(default_factory=list)
    geometry_generators: list[object] = field(default_factory=list)

    def add_level(self, level: Level) -> None:
        self.levels.append(level)

    def add_room(self, room: Room) -> None:
        self.rooms.append(room)

    def add_patch(self, patch: PatchSurface) -> None:
        self.patches.append(patch)

    def generate_patches(self) -> list[PatchSurface]:
        return list(self.patches)

    def generate_brushes(self) -> list[Brush]:
        """Return all brushes owned directly or by project levels."""
        direct_brushes = [
            brush
            for room in self.rooms
            for brush in room.generate_brushes()
        ]
        level_brushes = [
            brush
            for level in self.levels
            for brush in level.generate_brushes()
        ]
        generated_brushes = [
            brush
            for generator in self.geometry_generators
            for brush in generator.generate_brushes()
        ]
        return [*direct_brushes, *level_brushes, *generated_brushes]

    def iter_rooms(self):
        yield from self.rooms
        for level in self.levels:
            yield from level.rooms

    def iter_room_contexts(self):
        for room in self.rooms:
            yield room, None
        for level in self.levels:
            for room in level.rooms:
                yield room, level
