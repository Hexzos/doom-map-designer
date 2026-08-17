from dataclasses import dataclass


@dataclass(frozen=True)
class Point2D:
    x: float
    y: float


@dataclass(frozen=True)
class Edge2D:
    start: Point2D
    end: Point2D


@dataclass
class Footprint2D:
    """A sequence of points describing open or closed XY geometry."""

    points: list[Point2D]
    closed: bool = True

    @property
    def edges(self) -> list[Edge2D]:
        if len(self.points) < 2:
            return []

        edges = [
            Edge2D(start, end)
            for start, end in zip(self.points, self.points[1:])
        ]
        if self.closed:
            edges.append(Edge2D(self.points[-1], self.points[0]))
        return edges
