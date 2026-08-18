from dataclasses import dataclass, field
from math import hypot, isfinite

from dmd.core.geometry import Bounds2D

EPSILON = 1e-9


class UnsupportedGeometryError(ValueError):
    pass


@dataclass(frozen=True)
class Point2D:
    x: float
    y: float


@dataclass(frozen=True)
class Edge2D:
    start: Point2D
    end: Point2D


@dataclass
class Vertex:
    id: str
    x: float
    y: float

    def __post_init__(self) -> None:
        self._validate(self.x, self.y)

    @staticmethod
    def _validate(x: float, y: float) -> None:
        if not isfinite(x) or not isfinite(y):
            raise ValueError("Vertex coordinates must be finite")

    def move_to(self, x: float, y: float) -> None:
        self._validate(x, y)
        self.x, self.y = x, y


@dataclass
class Edge:
    id: str
    start_vertex_id: str
    end_vertex_id: str
    _vertices: dict[str, Vertex] = field(default_factory=dict, repr=False, compare=False)

    def _lookup(self, vertex_id: str) -> Vertex:
        try:
            return self._vertices[vertex_id]
        except KeyError as exc:
            raise ValueError(f"Edge references unknown Vertex: {vertex_id}") from exc

    @property
    def start_vertex(self) -> Vertex:
        return self._lookup(self.start_vertex_id)

    @property
    def end_vertex(self) -> Vertex:
        return self._lookup(self.end_vertex_id)

    @property
    def length(self) -> float:
        return hypot(
            self.end_vertex.x - self.start_vertex.x,
            self.end_vertex.y - self.start_vertex.y,
        )

    @property
    def direction(self) -> tuple[float, float]:
        length = self.length
        if length <= EPSILON:
            raise ValueError("Edge length must be greater than zero")
        return (
            (self.end_vertex.x - self.start_vertex.x) / length,
            (self.end_vertex.y - self.start_vertex.y) / length,
        )


class Footprint2D:
    """Editable, addressable Vertex/Edge topology in the XY plane."""

    def __init__(
        self,
        vertices: list[Vertex] | None = None,
        edges: list[Edge] | None = None,
        closed: bool = True,
        points: list[Point2D] | None = None,
        validate_on_init: bool = True,
    ) -> None:
        if vertices is None:
            vertices = [
                Vertex(f"v{index}", point.x, point.y)
                for index, point in enumerate(points or [])
            ]
        self.vertices = list(vertices)
        self.closed = closed
        self.edges = list(edges) if edges is not None else self._build_edges()
        self._bind_edges()
        if validate_on_init:
            self.validate()

    @property
    def points(self) -> list[Vertex]:
        return self.ordered_vertices

    def _build_edges(self) -> list[Edge]:
        count = len(self.vertices) if self.closed else max(0, len(self.vertices) - 1)
        return [
            Edge(
                f"e{index}",
                self.vertices[index].id,
                self.vertices[(index + 1) % len(self.vertices)].id,
            )
            for index in range(count)
        ] if self.vertices else []

    def _bind_edges(self) -> None:
        vertex_map = {vertex.id: vertex for vertex in self.vertices}
        if len(vertex_map) != len(self.vertices):
            raise ValueError("Vertex IDs must be unique")
        if len({edge.id for edge in self.edges}) != len(self.edges):
            raise ValueError("Edge IDs must be unique")
        for edge in self.edges:
            edge._vertices = vertex_map

    @property
    def ordered_vertices(self) -> list[Vertex]:
        return [edge.start_vertex for edge in self.edges] if self.edges else list(self.vertices)

    @property
    def bounds(self) -> Bounds2D:
        vertices = self.ordered_vertices
        return Bounds2D(
            min(vertex.x for vertex in vertices), max(vertex.x for vertex in vertices),
            min(vertex.y for vertex in vertices), max(vertex.y for vertex in vertices),
        )

    @property
    def center(self) -> Point2D:
        return Point2D(self.bounds.center_x, self.bounds.center_y)

    @property
    def signed_area(self) -> float:
        vertices = self.ordered_vertices
        return sum(
            a.x * b.y - b.x * a.y
            for a, b in zip(vertices, vertices[1:] + vertices[:1])
        ) / 2

    @property
    def area(self) -> float:
        return abs(self.signed_area)

    @property
    def winding(self) -> str:
        return "counter-clockwise" if self.signed_area > 0 else "clockwise"

    @property
    def is_convex(self) -> bool:
        vertices = self.ordered_vertices
        signs = []
        for index in range(len(vertices)):
            a, b, c = vertices[index - 1], vertices[index], vertices[(index + 1) % len(vertices)]
            cross = (b.x - a.x) * (c.y - b.y) - (b.y - a.y) * (c.x - b.x)
            if abs(cross) > EPSILON:
                signs.append(cross > 0)
        return bool(signs) and all(sign == signs[0] for sign in signs)

    def normalized_vertices(self) -> list[Vertex]:
        vertices = self.ordered_vertices
        return vertices if self.signed_area > 0 else list(reversed(vertices))

    def get_vertex(self, vertex_id: str) -> Vertex:
        for vertex in self.vertices:
            if vertex.id == vertex_id:
                return vertex
        raise ValueError(f"Unknown Vertex ID: {vertex_id}")

    def get_edge(self, edge_id: str) -> Edge:
        for edge in self.edges:
            if edge.id == edge_id:
                return edge
        raise ValueError(f"Unknown Edge ID: {edge_id}")

    def move_vertex(self, vertex_id: str, x: float, y: float) -> None:
        vertex = self.get_vertex(vertex_id)
        old = (vertex.x, vertex.y)
        vertex.move_to(x, y)
        try:
            self.validate()
        except ValueError:
            vertex.move_to(*old)
            raise

    def move_edge(self, edge_id: str, dx: float, dy: float) -> None:
        edge = self.get_edge(edge_id)
        old_start = (edge.start_vertex.x, edge.start_vertex.y)
        old_end = (edge.end_vertex.x, edge.end_vertex.y)
        edge.start_vertex.move_to(old_start[0] + dx, old_start[1] + dy)
        edge.end_vertex.move_to(old_end[0] + dx, old_end[1] + dy)
        try:
            self.validate()
        except ValueError:
            edge.start_vertex.move_to(*old_start)
            edge.end_vertex.move_to(*old_end)
            raise

    def split_edge(
        self,
        edge_id: str,
        vertex_id: str,
        x: float | None = None,
        y: float | None = None,
    ) -> Vertex:
        index = next((i for i, edge in enumerate(self.edges) if edge.id == edge_id), None)
        if index is None:
            raise ValueError(f"Unknown Edge ID: {edge_id}")
        if any(vertex.id == vertex_id for vertex in self.vertices):
            raise ValueError(f"Duplicate Vertex ID: {vertex_id}")
        edge = self.edges[index]
        x = (edge.start_vertex.x + edge.end_vertex.x) / 2 if x is None else x
        y = (edge.start_vertex.y + edge.end_vertex.y) / 2 if y is None else y
        vertex = Vertex(vertex_id, x, y)
        self.vertices.append(vertex)
        self.edges[index:index + 1] = [
            Edge(f"{edge.id}a", edge.start_vertex_id, vertex.id),
            Edge(f"{edge.id}b", vertex.id, edge.end_vertex_id),
        ]
        self._bind_edges()
        self.validate()
        return vertex

    def remove_vertex(self, vertex_id: str) -> None:
        if self.closed and len(self.vertices) <= 3:
            raise ValueError("Closed Footprint2D requires at least 3 Vertices")
        ordered = self.ordered_vertices
        index = next((i for i, vertex in enumerate(ordered) if vertex.id == vertex_id), None)
        if index is None:
            raise ValueError(f"Unknown Vertex ID: {vertex_id}")
        del ordered[index]
        self.vertices = ordered
        self.edges = self._build_edges()
        self._bind_edges()
        self.validate()

    def validate(self) -> None:
        minimum = 3 if self.closed else 2
        if len(self.vertices) < minimum:
            raise ValueError(f"Footprint2D requires at least {minimum} Vertices")
        self._bind_edges()
        expected = len(self.vertices) if self.closed else len(self.vertices) - 1
        if len(self.edges) != expected:
            raise ValueError("Footprint Edge count does not match its topology")
        for index, edge in enumerate(self.edges):
            edge.start_vertex
            edge.end_vertex
            if edge.length <= EPSILON:
                raise ValueError("Footprint contains a zero-length Edge")
            if index < len(self.edges) - 1:
                if edge.end_vertex_id != self.edges[index + 1].start_vertex_id:
                    raise ValueError("Footprint has broken Edge connectivity")
        if self.closed and self.edges[-1].end_vertex_id != self.edges[0].start_vertex_id:
            raise ValueError("Footprint topology is not closed")
        if self.closed and abs(self.signed_area) <= EPSILON:
            raise ValueError("Footprint area must be greater than zero")
        if self.closed and self._has_self_intersections():
            raise ValueError("Footprint contains self-intersecting Edges")

    def _has_self_intersections(self) -> bool:
        def cross(a: Vertex, b: Vertex, c: Vertex) -> float:
            return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)

        for i, first in enumerate(self.edges):
            for j, second in enumerate(self.edges[i + 1:], i + 1):
                if j == i + 1 or (i == 0 and j == len(self.edges) - 1):
                    continue
                a, b = first.start_vertex, first.end_vertex
                c, d = second.start_vertex, second.end_vertex
                if cross(a, b, c) * cross(a, b, d) < 0 and cross(c, d, a) * cross(c, d, b) < 0:
                    return True
        return False


def is_grid_aligned(value: float, grid_size: float = 16, tolerance: float = EPSILON) -> bool:
    return abs(value / grid_size - round(value / grid_size)) <= tolerance


def snap_value(value: float, grid_size: float = 16) -> float:
    return round(value / grid_size) * grid_size


def snap_vertex(vertex: Vertex, grid_size: float = 16) -> None:
    vertex.move_to(snap_value(vertex.x, grid_size), snap_value(vertex.y, grid_size))


def create_circle_footprint(
    center_x: float,
    center_y: float,
    radius: float,
    segments: int = 16,
    snap_to_grid: bool = False,
    grid_size: float = 16,
    max_segments: int = 64,
) -> Footprint2D:
    """Approximate a circle with straight editable Edges."""
    vertices = []
    for index, point in enumerate(circle_approximation_points(
        center_x, center_y, radius, radius, segments, max_segments,
    )):
        x, y = point.x, point.y
        if snap_to_grid:
            x, y = snap_value(x, grid_size), snap_value(y, grid_size)
        vertices.append(Vertex(f"v{index}", x, y))
    return Footprint2D(vertices=vertices)


def circle_approximation_points(
    center_x: float,
    center_y: float,
    radius_x: float,
    radius_y: float,
    segments: int = 16,
    max_segments: int = 64,
) -> list[Point2D]:
    """Shared bounded circle/ellipse approximation without topology creation."""
    from math import cos, pi, sin

    if radius_x <= 0 or radius_y <= 0:
        raise ValueError("Circle and ellipse radius values must be greater than zero")
    if segments < 3:
        raise ValueError("Circle approximation requires at least 3 segments")
    if segments > max_segments:
        raise ValueError("Circle segment count exceeds the configured limit")
    return [
        Point2D(
            center_x + radius_x * cos(2 * pi * index / segments),
            center_y + radius_y * sin(2 * pi * index / segments),
        )
        for index in range(segments)
    ]
