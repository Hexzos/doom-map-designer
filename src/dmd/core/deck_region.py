"""M8.2 logical Deck Regions and aggregate authoring queries."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


DEFAULT_DECK_ID = "default"
DEFAULT_DECK_NAME = "Default Deck"


@dataclass(frozen=True)
class DeckRegion:
    """Stable organizational identity; never an object-height authority."""

    id: str
    name: str
    reference_z: float | None = None
    display_order: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("Deck ID must not be empty")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Deck display name must not be empty")
        if self.reference_z is not None and not isfinite(self.reference_z):
            raise ValueError("Deck reference_z must be finite")
        if self.display_order is not None and isinstance(self.display_order, bool):
            raise TypeError("Deck display_order must be an integer")
        if self.display_order is not None and not isinstance(self.display_order, int):
            raise TypeError("Deck display_order must be an integer")


DEFAULT_DECK = DeckRegion(DEFAULT_DECK_ID, DEFAULT_DECK_NAME)


@dataclass(frozen=True)
class DeckBounds:
    min_x: float
    min_y: float
    min_z: float
    max_x: float
    max_y: float
    max_z: float
