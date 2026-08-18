from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from dmd.core.level import Level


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
    return level.get_deck(deck_id).base_z + z_offset
