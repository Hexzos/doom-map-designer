"""Neutral, canonical DMD vector primitive catalogue.

Creation authors geometry only.  Every caller assigns REFERENCE and semantics
are applied later through the Semantic tools.
"""
from enum import Enum
from math import cos,pi,sin


class PrimitiveShape(str, Enum):
    RECTANGLE = "RECTANGLE"
    TRIANGLE = "TRIANGLE"
    DIAMOND = "DIAMOND"
    L_SHAPE = "L_SHAPE"
    U_SHAPE = "U_SHAPE"
    POLYGON = "POLYGON"


PRIMITIVE_LABELS = {
    PrimitiveShape.RECTANGLE: "Rectangle",
    PrimitiveShape.TRIANGLE: "Triangle",
    PrimitiveShape.DIAMOND: "Diamond",
    PrimitiveShape.L_SHAPE: "L Shape",
    PrimitiveShape.U_SHAPE: "U Shape",
    PrimitiveShape.POLYGON: "Polygon",
}

# Width/height are idTech4/DMD units (1 u == 1 inch).  Major dimensions are
# Grid-16 aligned and corridor-like branches are at least 128 u wide.
PRIMITIVE_PRESET_SIZE = {
    PrimitiveShape.RECTANGLE: (256.0, 256.0),
    PrimitiveShape.TRIANGLE: (256.0, 256.0),
    PrimitiveShape.DIAMOND: (256.0,256.0),
    PrimitiveShape.L_SHAPE: (384.0, 384.0),
    PrimitiveShape.U_SHAPE: (512.0, 384.0),
    PrimitiveShape.POLYGON: (320.0, 320.0),
}


def regular_polygon_footprint(start,end,sides=6):
    sides=int(sides)
    if not 3<=sides<=64:raise ValueError("REGULAR_POLYGON_SIDES_OUT_OF_RANGE")
    x0,x1=sorted((float(start[0]),float(end[0])));y0,y1=sorted((float(start[1]),float(end[1])))
    if x1<=x0 or y1<=y0:raise ValueError("PRIMITIVE_REQUIRES_POSITIVE_EXTENT")
    offset=-pi/2;unit=tuple((cos(offset+2*pi*index/sides),sin(offset+2*pi*index/sides)) for index in range(sides));ux0=min(x for x,_ in unit);ux1=max(x for x,_ in unit);uy0=min(y for _,y in unit);uy1=max(y for _,y in unit)
    return tuple((x0+(x-ux0)*(x1-x0)/(ux1-ux0),y0+(y-uy0)*(y1-y0)/(uy1-uy0)) for x,y in unit)


def primitive_footprint(shape, start, end, sides=None):
    shape = PrimitiveShape(shape)
    x0, x1 = sorted((float(start[0]), float(end[0])))
    y0, y1 = sorted((float(start[1]), float(end[1])))
    if x1 <= x0 or y1 <= y0:
        raise ValueError("PRIMITIVE_REQUIRES_POSITIVE_EXTENT")
    w, h = x1-x0, y1-y0
    if shape is PrimitiveShape.RECTANGLE:
        return ((x0,y0),(x1,y0),(x1,y1),(x0,y1))
    if shape is PrimitiveShape.TRIANGLE:
        return ((x0+w/2,y0),(x1,y1),(x0,y1))
    if shape is PrimitiveShape.DIAMOND:
        return ((x0+w/2,y0),(x1,y0+h/2),(x0+w/2,y1),(x0,y0+h/2))
    if shape is PrimitiveShape.L_SHAPE:
        branch=min(w/3,h/3)
        return ((x0,y0),(x1,y0),(x1,y0+branch),(x0+branch,y0+branch),(x0+branch,y1),(x0,y1))
    if shape is PrimitiveShape.U_SHAPE:
        branch=min(w/4,h/3)
        return ((x0,y0),(x1,y0),(x1,y1),(x1-branch,y1),(x1-branch,y0+branch),(x0+branch,y0+branch),(x0+branch,y1),(x0,y1))
    if shape is PrimitiveShape.POLYGON:
        return regular_polygon_footprint((x0,y0),(x1,y1),sides or 6)
    raise ValueError(shape)
