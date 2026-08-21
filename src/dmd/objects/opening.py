from dataclasses import dataclass
from enum import Enum


class WallSide(Enum):
    WEST = "west"
    EAST = "east"
    SOUTH = "south"
    NORTH = "north"


@dataclass(frozen=True)
class Opening:
    """Rectangular absence in wall-local U/Z coordinates.

    ``offset`` is measured from the start of the Room's interior wall span.
    ``bottom_z`` is an absolute world elevation.
    """

    name: str
    offset: float
    width: float
    bottom_z: float
    height: float

    def __post_init__(self) -> None:
        if self.width <= 0:
            raise ValueError("Opening width must be greater than zero")
        if self.height <= 0:
            raise ValueError("Opening height must be greater than zero")

    @property
    def top_z(self) -> float:
        return self.bottom_z + self.height


@dataclass(frozen=True)
class WallFragment:
    """Positive rectangular remainder in wall-local U/Z coordinates."""

    name: str
    min_u: float
    max_u: float
    min_z: float
    max_z: float


def split_wall_around_opening(
    wall_min_u: float,
    wall_max_u: float,
    wall_min_z: float,
    wall_max_z: float,
    opening_min_u: float,
    opening: Opening,
) -> list[WallFragment]:
    """Return positive Left/Right/Top/Bottom wall rectangles."""
    opening_max_u = opening_min_u + opening.width
    if opening_min_u < wall_min_u or opening_max_u > wall_max_u:
        raise ValueError("Opening extends outside wall horizontal range")
    if opening.bottom_z < wall_min_z:
        raise ValueError("Opening bottom is below wall range")
    if opening.top_z > wall_max_z:
        raise ValueError("Opening top exceeds wall height")

    fragments = []
    if wall_min_u < opening_min_u:
        fragments.append(WallFragment(
            "left", wall_min_u, opening_min_u, wall_min_z, wall_max_z,
        ))
    if opening_max_u < wall_max_u:
        fragments.append(WallFragment(
            "right", opening_max_u, wall_max_u, wall_min_z, wall_max_z,
        ))
    if opening.top_z < wall_max_z:
        fragments.append(WallFragment(
            "top", opening_min_u, opening_max_u, opening.top_z, wall_max_z,
        ))
    if wall_min_z < opening.bottom_z:
        fragments.append(WallFragment(
            "bottom",
            opening_min_u,
            opening_max_u,
            wall_min_z,
            opening.bottom_z,
        ))
    return fragments


def split_wall_around_openings(
    wall_min_u: float,
    wall_max_u: float,
    wall_min_z: float,
    wall_max_z: float,
    openings: list[tuple[float, Opening]],
    minimum_separator: float = 0,
) -> list[WallFragment]:
    """Deterministically reconstruct a wall around non-overlapping openings."""
    ordered = sorted(openings, key=lambda item: (item[0], item[1].bottom_z, item[1].name))
    if len(ordered) == 1:
        return split_wall_around_opening(
            wall_min_u, wall_max_u, wall_min_z, wall_max_z, ordered[0][0], ordered[0][1])
    fragments = []
    cursor = wall_min_u
    for index, (opening_min_u, opening) in enumerate(ordered):
        opening_max_u = opening_min_u + opening.width
        if opening_min_u < wall_min_u or opening_max_u > wall_max_u:
            raise ValueError("Opening extends outside wall horizontal range")
        if opening.bottom_z < wall_min_z or opening.top_z > wall_max_z:
            raise ValueError("Opening extends outside wall vertical range")
        if opening_min_u < cursor + (minimum_separator if index else 0):
            raise ValueError("Openings overlap or have insufficient separator width")
        if cursor < opening_min_u:
            fragments.append(WallFragment(
                f"separator_{index}", cursor, opening_min_u, wall_min_z, wall_max_z))
        if wall_min_z < opening.bottom_z:
            fragments.append(WallFragment(
                f"bottom_{index}", opening_min_u, opening_max_u,
                wall_min_z, opening.bottom_z))
        if opening.top_z < wall_max_z:
            fragments.append(WallFragment(
                f"top_{index}", opening_min_u, opening_max_u,
                opening.top_z, wall_max_z))
        cursor = opening_max_u
    if cursor < wall_max_u:
        fragments.append(WallFragment(
            "right", cursor, wall_max_u, wall_min_z, wall_max_z))
    return fragments
