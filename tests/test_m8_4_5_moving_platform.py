from pathlib import Path
import math
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.lift import LiftPlatform
from dmd.core.moving_platform import MovingPlatform, MovingPlatformConnector, MovingPlatformError, SweptVolume
from dmd.core.vertical_connector import ConnectorAnchor, ConnectorStop, VerticalConnector, VerticalConnectorType


def make_platform(points=((0, 0, 0), (0, 0, 192)), *, order=None, preview="p0", decks=None, platform=None):
    order = order or range(len(points)); decks = decks or ["main"] * len(points)
    stops = tuple(ConnectorStop(f"p{i}", ConnectorAnchor(*points[i], decks[i])) for i in order)
    connector = VerticalConnector("moving", "Moving", VerticalConnectorType.MOVING_PLATFORM, stops)
    return MovingPlatformConnector(connector, platform or MovingPlatform(96, 64, 8), preview)


@pytest.mark.parametrize("field,value,code", [
    ("width", 0, "PLATFORM_INVALID_WIDTH"), ("width", -1, "PLATFORM_INVALID_WIDTH"),
    ("depth", math.nan, "PLATFORM_INVALID_DEPTH"), ("depth", math.inf, "PLATFORM_INVALID_DEPTH"),
    ("thickness", 0, "PLATFORM_INVALID_THICKNESS"), ("thickness", -1, "PLATFORM_INVALID_THICKNESS"),
])
def test_invalid_dimensions(field, value, code):
    args = {"width": 96, "depth": 64, "thickness": 8}; args[field] = value
    with pytest.raises(MovingPlatformError, match=code): MovingPlatform(**args)


@pytest.mark.parametrize("count", [2, 3, 5])
def test_n_positions_without_maximum(count):
    item = make_platform(tuple((0, 0, index * 64) for index in range(count)))
    assert len(item.positions) == count and len(item.segments) == count - 1


def test_duplicate_position_rejected():
    with pytest.raises(MovingPlatformError, match="PLATFORM_DUPLICATE_POSITION"):
        make_platform(((0, 0, 0), (0, 0, 0)))


def test_vertical_travel_vector_distance_and_swept_volume():
    item = make_platform()
    assert item.travel_vector == (0, 0, 192)
    assert item.travel_distance == 192
    assert item.vertical_delta == 192 and item.horizontal_distance == 0
    assert item.vertical_travel
    assert item.swept_volume == SweptVolume(-48, 48, -32, 32, -8, 192)


def test_downward_authoring_direction_is_preserved():
    item = make_platform(((0, 0, 192), (0, 0, 0)))
    assert item.travel_vector == (0, 0, -192)
    assert item.vertical_delta == -192 and item.travel_distance == 192


def test_non_monotonic_path_order_is_never_z_sorted():
    item = make_platform(((0, 0, 0), (0, 0, 256), (0, 0, 128)))
    assert [p.anchor.z for p in item.positions] == [0, 256, 128]
    assert item.travel_vectors == ((0, 0, 256), (0, 0, -128))


def test_same_and_cross_deck_without_deck_stack():
    assert len(make_platform(decks=["main", "main"]).positions) == 2
    assert len(make_platform(decks=["main", "upper"]).positions) == 2


def test_preview_top_bottom_and_only_preview_geometry_moves():
    low, high = make_platform(preview="p0"), make_platform(preview="p1")
    assert (low.platform_top_z, low.platform_bottom_z) == (0, -8)
    assert (high.platform_top_z, high.platform_bottom_z) == (192, 184)
    assert low.connector == high.connector and low.swept_volume == high.swept_volume
    assert low.generate_brushes() != high.generate_brushes()


def test_invalid_preview_position():
    with pytest.raises(MovingPlatformError, match="PLATFORM_INVALID_PREVIEW_POSITION"):
        make_platform(preview="missing")


def test_general_xyz_metadata_and_swept_bounds_are_ready():
    item = make_platform(((0, 0, 0), (128, 64, 192)))
    assert item.travel_vector == (128, 64, 192)
    assert item.horizontal_distance == pytest.approx(math.hypot(128, 64))
    assert not item.vertical_travel
    assert item.swept_volume == SweptVolume(-48, 176, -32, 96, -8, 192)


def test_preview_exports_one_convex_brush_not_swept_volume():
    item = make_platform()
    brushes = item.generate_brushes()
    assert len(brushes) == 1 and len(brushes[0].planes) == 6


def test_moving_platform_is_semantically_distinct_from_lift_platform():
    item = make_platform()
    assert not isinstance(item.platform, LiftPlatform)
    assert not hasattr(item, "shaft") and not hasattr(item, "clearance")


def test_grid_analysis_and_fine_precision_warning():
    aligned = make_platform(platform=MovingPlatform(96, 64, 16))
    fine = make_platform(platform=MovingPlatform(95, 63, 4))
    assert aligned.aligned_to_16 and aligned.aligned_to_8
    assert not fine.aligned_to_8 and "PLATFORM_FINE_PRECISION" in fine.warnings
