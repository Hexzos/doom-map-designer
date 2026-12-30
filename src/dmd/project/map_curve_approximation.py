"""Derive grid-safe planar bevels from curved authoring geometry.

The semantic object's footprint remains authoritative and is never mutated.
This service is used only at the semantic -> physical boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot,isfinite

from dmd.core.footprint import Footprint2D, Point2D, snap_value


@dataclass(frozen=True)
class MapCurveApproximation:
    footprint: tuple[tuple[float, float], ...]
    grid_size: float
    source_vertex_count: int
    derived_vertex_count: int
    method: str = "GRID_COMPATIBLE_BEVEL_CHAIN"

    def as_metadata(self) -> dict:
        return {
            "method": self.method,
            "grid_size": self.grid_size,
            "source_vertex_count": self.source_vertex_count,
            "derived_vertex_count": self.derived_vertex_count,
            "source_geometry_mutated": False,
        }


class MapCurveApproximationService:
    """Convert a segmented SVG radius into a conservative MAP bevel chain."""

    @staticmethod
    def has_curve(obj) -> bool:
        properties = obj.properties
        return bool(
            properties.get("curve_representation")
            or properties.get("corner_radius_segments")
            or properties.get("curve_segments")
            or properties.get("radius")
        )

    def derive(self, obj) -> MapCurveApproximation:
        source = tuple((float(x), float(y)) for x, y in obj.footprint)
        if not self.has_curve(obj):
            return MapCurveApproximation(source, 0.0, len(source), len(source), "LINEAR_SOURCE")
        grid = float(obj.properties.get("corner_radius_grid_size", 16.0))
        if not isfinite(grid) or grid <= 0:
            raise ValueError("CURVE_APPROXIMATION_GRID_INVALID")
        source_geometry=Footprint2D(points=[Point2D(x,y) for x,y in source])
        # Radius authoring deliberately keeps a smooth, high-resolution SVG
        # contour.  Emitting every tiny arc edge as an independent thick wall
        # creates overlapping boxes after grid quantization.  Collapse each
        # contiguous arc run to its tangent endpoints first: the physical
        # result is the conservative single-bevel pattern used by idTech4
        # brush construction, while the authored SVG remains untouched.
        physical_source=self._collapse_curve_runs(source,grid)
        snapped = [(snap_value(x, grid), snap_value(y, grid)) for x, y in physical_source]
        points = self._remove_duplicate_and_collinear(snapped)
        # Quantizing a convex arc can create an inward staircase. Its middle
        # corner is a rounding artifact, not authored concavity. Preserve the
        # convex invariant only when the authoritative source itself is convex.
        if source_geometry.is_convex:
            points=self._convex_hull(points,clockwise=source_geometry.signed_area<0)
        if len(points) < 3:
            raise ValueError("CURVE_APPROXIMATION_COLLAPSED")
        try:
            Footprint2D(points=[Point2D(x, y) for x, y in points])
        except ValueError as exc:
            raise ValueError(f"CURVE_APPROXIMATION_UNSAFE:{exc}") from exc
        return MapCurveApproximation(tuple(points), grid, len(source), len(points))

    @staticmethod
    def _collapse_curve_runs(points,grid):
        points=list(points);count=len(points)
        if count<4:return points
        threshold=max(1e-7,float(grid)/2)
        short=[hypot(points[(i+1)%count][0]-points[i][0],points[(i+1)%count][1]-points[i][1])<=threshold for i in range(count)]
        if sum(short)<2 or all(short):return points
        # Rotate to a vertex following a normal authored edge so a curve run
        # cannot wrap around the iteration boundary.
        start=next((i for i in range(count) if not short[i-1]),0);ordered=[points[(start+i)%count] for i in range(count)];ordered_short=[short[(start+i)%count] for i in range(count)];result=[ordered[0]];index=0
        while index<count-1:
            if ordered_short[index]:
                end=index
                while end<count-1 and ordered_short[end]:end+=1
                # A single short authored edge is not evidence of an arc.
                if end-index>=2:result.append(ordered[end])
                else:result.extend(ordered[index+1:end+1])
                index=end
            else:index+=1;result.append(ordered[index])
        return result

    @staticmethod
    def _convex_hull(points,clockwise=False):
        unique=sorted(set(points))
        if len(unique)<3:return unique
        def cross(origin,a,b):return (a[0]-origin[0])*(b[1]-origin[1])-(a[1]-origin[1])*(b[0]-origin[0])
        lower=[]
        for point in unique:
            while len(lower)>=2 and cross(lower[-2],lower[-1],point)<=0:lower.pop()
            lower.append(point)
        upper=[]
        for point in reversed(unique):
            while len(upper)>=2 and cross(upper[-2],upper[-1],point)<=0:upper.pop()
            upper.append(point)
        hull=lower[:-1]+upper[:-1]
        return list(reversed(hull)) if clockwise else hull

    @staticmethod
    def _remove_duplicate_and_collinear(points, epsilon=1e-7):
        result = []
        for point in points:
            point = (float(point[0]), float(point[1]))
            if not result or abs(point[0] - result[-1][0]) > epsilon or abs(point[1] - result[-1][1]) > epsilon:
                result.append(point)
        if len(result) > 1 and abs(result[0][0] - result[-1][0]) <= epsilon and abs(result[0][1] - result[-1][1]) <= epsilon:
            result.pop()
        changed = True
        while changed and len(result) >= 3:
            changed = False
            for index in range(len(result)):
                a, b, c = result[index - 1], result[index], result[(index + 1) % len(result)]
                cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
                if abs(cross) <= epsilon:
                    del result[index]
                    changed = True
                    break
        return result
