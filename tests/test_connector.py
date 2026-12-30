from pathlib import Path
import sys

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))


from dmd.core.connection import Connection
from dmd.core.level import Level
from dmd.objects.connector import Connector, Point3D, Vector3D
from dmd.objects.corridor import Corridor, connect_rooms_with_corridor
from dmd.objects.opening import WallSide
from dmd.objects.room import Room


def make_connector(
    connector_id: str,
    position: Point3D = Point3D(0, 0, 96),
    normal: Vector3D = Vector3D(1, 0, 0),
    width: float = 192,
    height: float = 192,
) -> Connector:
    return Connector(connector_id, object(), position, normal, width, height)


def test_connector_exposes_interface_data():
    connector = make_connector("test")

    assert connector.position == Point3D(0, 0, 96)
    assert connector.normal == Vector3D(1, 0, 0)
    assert connector.width == 192
    assert connector.height == 192
    assert connector.is_connected is False


@pytest.mark.parametrize("orientation", ["x", "y"])
def test_corridor_has_persistent_start_and_end_connectors(orientation: str):
    corridor = Corridor("corridor", 0, 0, 16, 192, 512, 192, orientation=orientation)

    assert corridor.start_connector is corridor.start_connector
    assert corridor.end_connector is corridor.end_connector
    assert corridor.start_connector.endpoint_role == "start"
    assert corridor.end_connector.endpoint_role == "end"
    assert corridor.start_connector.width == corridor.width
    assert corridor.end_connector.height == corridor.height


def test_x_room_connection_positions_normals_and_dimensions():
    room_a = Room("room_a", 0, 0, 16, 512, 512, 256)
    room_b = Room("room_b", 1120, 0, 16, 512, 512, 256)
    level = Level("M2.4")

    corridor = connect_rooms_with_corridor(
        "a_b", room_a, room_b, 192, 192, "x", level=level,
    )
    level.add_room(room_a)
    level.add_corridor(corridor)
    level.add_room(room_b)
    connector_a = room_a.connectors[0]
    connector_b = room_b.connectors[0]

    assert connector_a.position == corridor.start_connector.position
    assert corridor.end_connector.position == connector_b.position
    assert connector_a.normal == Vector3D(1, 0, 0)
    assert corridor.start_connector.normal == Vector3D(-1, 0, 0)
    assert corridor.end_connector.normal == Vector3D(1, 0, 0)
    assert connector_b.normal == Vector3D(-1, 0, 0)
    assert connector_a.width == corridor.width == connector_b.width
    assert connector_a.height == corridor.height == connector_b.height
    assert room_a.openings[WallSide.EAST][0].width == connector_a.width
    assert room_b.openings[WallSide.WEST][0].height == connector_b.height
    assert len(level.connections) == 2
    assert len(level.rooms) == 2
    assert len(level.corridors) == 1
    assert all(connector.is_connected for connector in (
        connector_a,
        corridor.start_connector,
        corridor.end_connector,
        connector_b,
    ))


def test_y_room_connection_uses_opposing_normals():
    room_a = Room("room_a", 0, 0, 16, 512, 512, 256)
    room_b = Room("room_b", 0, 1024, 16, 512, 512, 256)

    corridor = connect_rooms_with_corridor("a_b", room_a, room_b, 192, 192, "y")

    assert room_a.connectors[0].normal == Vector3D(0, 1, 0)
    assert corridor.start_connector.normal == Vector3D(0, -1, 0)
    assert corridor.end_connector.normal == Vector3D(0, 1, 0)
    assert room_b.connectors[0].normal == Vector3D(0, -1, 0)


def test_connection_rejects_self_connection():
    connector = make_connector("same")
    with pytest.raises(ValueError, match="itself"):
        Connection(connector, connector)


def test_connection_rejects_misaligned_positions():
    a = make_connector("a")
    b = make_connector("b", Point3D(16, 0, 96), Vector3D(-1, 0, 0))
    with pytest.raises(ValueError, match="positions"):
        Connection(a, b)


def test_connection_rejects_same_facing_normals():
    a = make_connector("a")
    b = make_connector("b")
    with pytest.raises(ValueError, match="opposite"):
        Connection(a, b)


def test_connection_rejects_incompatible_dimensions():
    a = make_connector("a")
    b = make_connector("b", normal=Vector3D(-1, 0, 0), width=128)
    with pytest.raises(ValueError, match="dimensions"):
        Connection(a, b)


def test_connector_rejects_invalid_dimensions():
    with pytest.raises(ValueError, match="dimensions"):
        make_connector("invalid", width=0)
