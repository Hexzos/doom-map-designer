from dataclasses import dataclass
from math import isfinite
from typing import TYPE_CHECKING

from dmd.core.config import (
    DEFAULT_CEILING_THICKNESS,
    DEFAULT_FLOOR_THICKNESS,
    DEFAULT_WALL_THICKNESS,
)

if TYPE_CHECKING:
    from dmd.core.level import Level


@dataclass(frozen=True)
class VerticalParameters:
    """Object-local Z semantics for one Room or Corridor.

    ``base_z`` is the finished floor plane and ``clear_height`` is the usable
    floor-to-ceiling separation. Structural slabs extend outside that clear
    span according to their thicknesses.
    """

    base_z: float
    clear_height: float
    floor_thickness: float = DEFAULT_FLOOR_THICKNESS
    ceiling_thickness: float = DEFAULT_CEILING_THICKNESS
    wall_thickness: float = DEFAULT_WALL_THICKNESS

    def __post_init__(self) -> None:
        values = {
            "base_z": self.base_z,
            "clear_height": self.clear_height,
            "floor_thickness": self.floor_thickness,
            "ceiling_thickness": self.ceiling_thickness,
            "wall_thickness": self.wall_thickness,
        }
        for name, value in values.items():
            if not isfinite(value):
                raise ValueError(f"{name} must be finite")
        if self.clear_height <= 0:
            raise ValueError("clear_height must be greater than zero")
        for name in ("floor_thickness", "ceiling_thickness", "wall_thickness"):
            if values[name] <= 0:
                raise ValueError(f"{name} must be greater than zero")

    @property
    def floor_clear_z(self) -> float:
        return self.base_z

    @property
    def ceiling_clear_z(self) -> float:
        return self.base_z + self.clear_height

    @property
    def structural_bottom_z(self) -> float:
        return self.base_z - self.floor_thickness

    @property
    def structural_top_z(self) -> float:
        return self.ceiling_clear_z + self.ceiling_thickness


def resolve_object_z(
    explicit_z: float | None,
    deck_id: str | None,
    z_offset: float,
    level: "Level | None" = None,
) -> float:
    """Resolve explicit Z first, otherwise Deck base Z plus offset."""
    if explicit_z is not None:
        return explicit_z
    if deck_id is None:
        raise ValueError("Object requires either explicit Z or a Deck assignment")
    if level is None:
        raise ValueError("Level context is required to resolve Deck-based Z")
    deck = level.get_deck(deck_id)
    if not hasattr(deck, "base_z"):
        raise ValueError(
            "DeckRegion reference_z is organizational; object requires explicit base_z"
        )
    return deck.base_z + z_offset
