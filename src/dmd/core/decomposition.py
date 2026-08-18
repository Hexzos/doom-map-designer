from dataclasses import dataclass
from math import hypot

from dmd.core.footprint import EPSILON, Footprint2D, UnsupportedGeometryError, Vertex


@dataclass(frozen=True)
class DecompositionSettings:
    grid_size: float = 16
    sliver_area_ratio: float = 0.01
    max_aspect_ratio: float = 20
    minimum_piece_width: float = 4


@dataclass(frozen=True)
class DecompositionQuality:
    piece_count: int
    smallest_piece_area: float
    area_ratio: float
    minimum_piece_width: float
    minimum_edge_length: float
    diagonal_seam_count: int
    non_grid_seam_count: int
    sliver_count: int

    @property
    def score(self) -> tuple[float, ...]:
        return (
            self.piece_count,
            self.sliver_count,
            self.diagonal_seam_count,
            self.non_grid_seam_count,
            self.area_ratio,
        )


def triangulate_polygon(footprint: Footprint2D) -> list[Footprint2D]:
    """Return the deterministic initial ear-clipping decomposition."""
    footprint.validate()
    if not footprint.closed:
        raise UnsupportedGeometryError("Convex decomposition requires a closed footprint")
    if footprint.is_convex:
        return [footprint]

    vertices = footprint.normalized_vertices()
    remaining = list(range(len(vertices)))
    triangles: list[Footprint2D] = []

    def cross(a: Vertex, b: Vertex, c: Vertex) -> float:
        return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)

    def inside_triangle(point: Vertex, a: Vertex, b: Vertex, c: Vertex) -> bool:
        values = (cross(a, b, point), cross(b, c, point), cross(c, a, point))
        return all(value >= -EPSILON for value in values)

    guard = 0
    while len(remaining) > 3:
        ear_found = False
        for position, current in enumerate(remaining):
            previous = remaining[position - 1]
            following = remaining[(position + 1) % len(remaining)]
            a, b, c = vertices[previous], vertices[current], vertices[following]
            if cross(a, b, c) <= EPSILON:
                continue
            if any(
                inside_triangle(vertices[index], a, b, c)
                for index in remaining
                if index not in (previous, current, following)
            ):
                continue
            triangles.append(Footprint2D(vertices=[
                Vertex(f"p{len(triangles)}_0", a.x, a.y),
                Vertex(f"p{len(triangles)}_1", b.x, b.y),
                Vertex(f"p{len(triangles)}_2", c.x, c.y),
            ]))
            del remaining[position]
            ear_found = True
            break
        guard += 1
        if not ear_found or guard > len(vertices) * len(vertices):
            raise UnsupportedGeometryError("Convex decomposition failed")

    final = [vertices[index] for index in remaining]
    triangles.append(Footprint2D(vertices=[
        Vertex("final_0", final[0].x, final[0].y),
        Vertex("final_1", final[1].x, final[1].y),
        Vertex("final_2", final[2].x, final[2].y),
    ]))
    if abs(sum(part.area for part in triangles) - footprint.area) > max(1e-6, footprint.area * 1e-8):
        raise UnsupportedGeometryError("Convex decomposition did not preserve footprint area")
    return triangles


def _point_key(vertex: Vertex) -> tuple[float, float]:
    return (round(vertex.x, 9), round(vertex.y, 9))


def _edge_key(a: Vertex, b: Vertex):
    return tuple(sorted((_point_key(a), _point_key(b))))


def _shared_edges(first: Footprint2D, second: Footprint2D):
    first_edges = {_edge_key(edge.start_vertex, edge.end_vertex) for edge in first.edges}
    second_edges = {_edge_key(edge.start_vertex, edge.end_vertex) for edge in second.edges}
    return first_edges & second_edges


def _convex_hull(vertices: list[Vertex]) -> list[tuple[float, float]]:
    points = sorted({_point_key(vertex) for vertex in vertices})
    if len(points) < 3:
        return []

    def cross(origin, a, b):
        return (a[0] - origin[0]) * (b[1] - origin[1]) - \
            (a[1] - origin[1]) * (b[0] - origin[0])

    lower = []
    for point in points:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], point) <= EPSILON:
            lower.pop()
        lower.append(point)
    upper = []
    for point in reversed(points):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], point) <= EPSILON:
            upper.pop()
        upper.append(point)
    return lower[:-1] + upper[:-1]


def try_merge_convex_parts(
    first: Footprint2D,
    second: Footprint2D,
) -> Footprint2D | None:
    """Merge adjacent parts only when their exact union is convex."""
    shared = _shared_edges(first, second)
    if not shared:
        return None
    if all(a == b for a, b in shared):
        return None
    hull = _convex_hull([*first.ordered_vertices, *second.ordered_vertices])
    if len(hull) < 3:
        return None
    candidate = Footprint2D(vertices=[
        Vertex(f"m{index}", x, y) for index, (x, y) in enumerate(hull)
    ])
    combined_area = first.area + second.area
    if abs(candidate.area - combined_area) > max(1e-6, combined_area * 1e-8):
        return None
    return candidate if candidate.is_convex else None


def evaluate_decomposition_quality(
    parts: list[Footprint2D],
    parent_area: float,
    settings: DecompositionSettings | None = None,
) -> DecompositionQuality:
    settings = settings or DecompositionSettings()
    areas = [part.area for part in parts]
    widths = [min(part.bounds.width, part.bounds.depth) for part in parts]
    edge_lengths = [edge.length for part in parts for edge in part.edges]
    edge_counts: dict[tuple, int] = {}
    for part in parts:
        for edge in part.edges:
            key = _edge_key(edge.start_vertex, edge.end_vertex)
            edge_counts[key] = edge_counts.get(key, 0) + 1
    seams = [edge for edge, count in edge_counts.items() if count == 2]
    diagonal = sum(
        1 for (a, b) in seams
        if abs(a[0] - b[0]) > EPSILON and abs(a[1] - b[1]) > EPSILON
    )
    non_grid = sum(
        1 for seam in seams
        if any(
            abs(coordinate / settings.grid_size - round(coordinate / settings.grid_size)) > EPSILON
            for point in seam for coordinate in point
        )
    )
    slivers = 0
    for part, area, width in zip(parts, areas, widths):
        bounds = part.bounds
        longer = max(bounds.width, bounds.depth)
        aspect = longer / width if width > EPSILON else float("inf")
        short_edge = min(edge.length for edge in part.edges) < settings.minimum_piece_width
        signals = sum((
            area / parent_area < settings.sliver_area_ratio,
            aspect > settings.max_aspect_ratio,
            width < settings.minimum_piece_width,
            short_edge,
        ))
        if signals >= 2:
            slivers += 1
    smallest = min(areas, default=0)
    ratio = max(areas) / smallest if smallest > EPSILON else float("inf")
    return DecompositionQuality(
        piece_count=len(parts),
        smallest_piece_area=smallest,
        area_ratio=ratio,
        minimum_piece_width=min(widths, default=0),
        minimum_edge_length=min(edge_lengths, default=0),
        diagonal_seam_count=diagonal,
        non_grid_seam_count=non_grid,
        sliver_count=slivers,
    )


def optimize_convex_parts(
    parts: list[Footprint2D],
    parent_area: float,
    settings: DecompositionSettings | None = None,
) -> list[Footprint2D]:
    """Repeatedly apply the best deterministic valid convex merge."""
    settings = settings or DecompositionSettings()
    optimized = list(parts)
    while True:
        candidates = []
        for first_index in range(len(optimized)):
            for second_index in range(first_index + 1, len(optimized)):
                merged = try_merge_convex_parts(
                    optimized[first_index], optimized[second_index],
                )
                if merged is None:
                    continue
                proposal = [
                    part for index, part in enumerate(optimized)
                    if index not in (first_index, second_index)
                ] + [merged]
                quality = evaluate_decomposition_quality(proposal, parent_area, settings)
                candidates.append((quality.score, first_index, second_index, proposal))
        if not candidates:
            break
        _, _, _, optimized = min(candidates, key=lambda candidate: candidate[:3])

    total_area = sum(part.area for part in optimized)
    if abs(total_area - parent_area) > max(1e-6, parent_area * 1e-8):
        raise UnsupportedGeometryError("Optimized decomposition did not preserve area")
    return optimized


def decompose_to_convex(
    footprint: Footprint2D,
    settings: DecompositionSettings | None = None,
) -> list[Footprint2D]:
    """Return editability-oriented convex regions for a simple polygon."""
    initial = triangulate_polygon(footprint)
    if len(initial) == 1:
        return initial
    return optimize_convex_parts(initial, footprint.area, settings)
