from dataclasses import dataclass
from math import isfinite


@dataclass
class Deck:
    """Logical vertical division inside a level, not a physical floor."""

    id: str
    name: str
    index: int
    base_z: float = 0

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("Deck ID must not be empty")
        if not isfinite(self.base_z):
            raise ValueError("Deck base_z must be finite")
