from dataclasses import dataclass
from math import isclose

from dmd.objects.connector import Connector


@dataclass
class Connection:
    """Exclusive logical relationship between two compatible Connectors."""

    connector_a: Connector
    connector_b: Connector

    def __post_init__(self) -> None:
        if self.connector_a is self.connector_b:
            raise ValueError("A Connector cannot connect to itself")
        if self.connector_a.is_connected or self.connector_b.is_connected:
            raise ValueError("Connector is already connected")
        if not self._positions_match():
            raise ValueError("Connector positions do not match")
        if not (
            isclose(self.connector_a.width, self.connector_b.width)
            and isclose(self.connector_a.height, self.connector_b.height)
        ):
            raise ValueError("Connector dimensions are incompatible")
        normals = (self.connector_a.normal, self.connector_b.normal)
        if not (
            isclose(normals[0].x, -normals[1].x)
            and isclose(normals[0].y, -normals[1].y)
            and isclose(normals[0].z, -normals[1].z)
        ):
            raise ValueError("Connector normals must face opposite directions")

        self.connector_a.connection = self
        self.connector_b.connection = self

    def _positions_match(self) -> bool:
        a = self.connector_a.position
        b = self.connector_b.position
        return isclose(a.x, b.x) and isclose(a.y, b.y) and isclose(a.z, b.z)
