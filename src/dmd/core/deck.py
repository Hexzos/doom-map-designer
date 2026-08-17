from dataclasses import dataclass


@dataclass
class Deck:
    """Logical vertical division inside a level, not a physical floor."""

    name: str
    base_z: float = 0
