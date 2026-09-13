"""Controlled vector geometry adapters for semantic authoring footprints."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from math import atan2, degrees, hypot, isfinite
import json

from dmd.core.footprint import Footprint2D, Point2D
from dmd.project.authoring import AREA_TYPES, display_kind
from dmd.project.model import SemanticObject


@dataclass(frozen=True)
class GeometryDiagnostic:
    code: str
    message: str


@dataclass(frozen=True)
class GeometryMetrics:
    bounds: tuple[float, float, float, float]
    width: float
    height: float
    area: float
    edge_lengths: tuple[float, ...]
    angles: tuple[float, ...]


@dataclass(frozen=True)
class GeometryValidationResult:
    valid: bool
    diagnostics: tuple[GeometryDiagnostic, ...]
    metrics: GeometryMetrics | None
    brush_safe: str = "NOT_EVALUATED"


class EditableGeometryService:
    def validate(self, obj: SemanticObject) -> GeometryValidationResult:
        points = tuple(obj.footprint)
        diagnostics: list[GeometryDiagnostic] = []
        if any(not all(isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value) for value in point) for point in points):
            diagnostics.append(GeometryDiagnostic("NON_FINITE_COORDINATE", "Every coordinate must be finite."))
            return GeometryValidationResult(False, tuple(diagnostics), None)
        closed = bool(obj.properties.get("geometry_closed", display_kind(obj.kind) in AREA_TYPES))
        minimum = 3 if closed else 2
        if len(points) < minimum:
            diagnostics.append(GeometryDiagnostic("MINIMUM_VERTEX_COUNT", f"Geometry requires at least {minimum} vertices."))
            return GeometryValidationResult(False, tuple(diagnostics), _metrics(points, closed))
        try:
            footprint = Footprint2D(points=[Point2D(x, y) for x, y in points], closed=closed, validate_on_init=False)
            if closed and footprint._has_self_intersections():
                diagnostics.append(GeometryDiagnostic("SELF_INTERSECTION", "Footprint contains self-intersecting Edges"))
            footprint.validate()
        except ValueError as exc:
            message = str(exc)
            if "zero-length" in message: code = "ZERO_LENGTH_EDGE"
            elif "self-intersecting" in message: code = "SELF_INTERSECTION"
            elif "area" in message: code = "ZERO_AREA"
            elif "at least" in message: code = "MINIMUM_VERTEX_COUNT"
            else: code = "INVALID_GEOMETRY"
            if not any(item.code==code for item in diagnostics):diagnostics.append(GeometryDiagnostic(code, message))
        return GeometryValidationResult(not diagnostics, tuple(diagnostics), _metrics(points, closed))

    @staticmethod
    def bounds(points):
        if not points: raise ValueError("Geometry has no vertices")
        xs=[point[0] for point in points];ys=[point[1] for point in points]
        return min(xs),min(ys),max(xs),max(ys)

    def resized(self, points, width, height):
        _positive_finite(width,"width");_positive_finite(height,"height");x1,y1,x2,y2=self.bounds(points)
        if x2==x1 or y2==y1:raise ValueError("Cannot resize zero-size geometry")
        return tuple((x1+(x-x1)*width/(x2-x1),y1+(y-y1)*height/(y2-y1)) for x,y in points)

    def positioned(self, points, x, y):
        _finite(x,"x");_finite(y,"y");x1,y1,_,_=self.bounds(points)
        return tuple((px+x-x1,py+y-y1) for px,py in points)


def geometry_identity(points) -> str:
    payload=json.dumps([[x,y] for x,y in points],separators=(",",":"),allow_nan=False)
    return "sha256:"+sha256(payload.encode("utf-8")).hexdigest()


def edited_properties(obj: SemanticObject, operation: str, **extra) -> dict:
    properties=dict(obj.properties)
    if "source_geometry_identity" not in properties:
        properties["source_geometry_identity"]=geometry_identity(obj.footprint)
    properties["geometry_modified_in_dmd"]=True
    revision=int(properties.get("authoring_revision",properties.get("geometry_revision",0)))+1
    properties["geometry_revision"]=revision
    properties["authoring_revision"]=revision
    properties["authoring_last_operation"]=operation
    properties["geometry_last_operation"]=operation
    properties["brush_safe"]="NOT_EVALUATED"
    properties.update(extra)
    return properties


def dmd_created_properties(operation="CREATE") -> dict:
    return {"geometry_origin":"AUTHORED","authoring_source":"PROJECT_NATIVE","geometry_modified_in_dmd":False,"geometry_revision":1,"authoring_revision":1,
            "geometry_last_operation":operation,"brush_safe":"NOT_EVALUATED",
            "semantic_source":"USER","confidence":"Not provided","semantic_resolved":True,"deck_resolved":True}


def object_authoring_locked(obj: SemanticObject) -> bool:
    return bool(obj.properties.get("authoring_locked",False))


def _metrics(points, closed):
    if not points:return None
    xs=[point[0] for point in points];ys=[point[1] for point in points];pairs=list(zip(points,points[1:]+points[:1])) if closed else list(zip(points,points[1:]));lengths=tuple(hypot(b[0]-a[0],b[1]-a[1]) for a,b in pairs);angles=[]
    for previous,current,following in zip(points[-1:]+points[:-1],points,points[1:]+points[:1]):
        first=atan2(previous[1]-current[1],previous[0]-current[0]);second=atan2(following[1]-current[1],following[0]-current[0]);angles.append((degrees(second-first)+360)%360)
    area=abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(points,points[1:]+points[:1]))/2) if closed else 0
    return GeometryMetrics((min(xs),min(ys),max(xs),max(ys)),max(xs)-min(xs),max(ys)-min(ys),area,lengths,tuple(angles))


def _finite(value,label):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value):raise ValueError(f"{label} must be finite")


def _positive_finite(value,label):
    _finite(value,label)
    if value<=0:raise ValueError(f"{label} must be greater than zero")
