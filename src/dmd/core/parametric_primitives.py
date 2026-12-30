"""Regular solid prism geometry; placement/grid policy belongs to the caller.

Research primitive, not registered as a public generator: derived vertices do
not satisfy M17's vertex-grid rule in general. No snapping or grid exemption.
"""
from math import cos, sin, pi, isfinite, radians
from .geometry import Plane, create_convex_prism_brush, SurfaceState


def regular_prism(center, radius, length, sides=8, axis='Z', angle=0., material='textures/common/caulk'):
    if type(sides) is not int or sides not in (6,8,12,16):
        raise ValueError('PRISM_SIDES: research range is 6, 8, 12 or 16.')
    if axis not in ('X','Y','Z'):
        raise ValueError('PRISM_AXIS')
    if len(center)!=3 or any(type(v) not in (int,float) or not isfinite(v) for v in (*center,radius,length,angle)):
        raise ValueError('PRISM_FINITE_PARAMETERS')
    if not 1 <= radius <= 4096 or not 1 <= length <= 4096 or any(abs(v)>65536 for v in center):
        raise ValueError('PRISM_DIMENSIONS: radius/length 1..4096, center within 65536.')
    # Cyclic permutations preserve handedness and all cap/side orientations.
    order = {'Z':(0,1,2),'X':(1,2,0),'Y':(2,0,1)}[axis]
    u,v,w = (center[i] for i in order)
    points = [(u+radius*cos(radians(angle)+2*pi*i/sides),v+radius*sin(radians(angle)+2*pi*i/sides)) for i in range(sides)]
    brush = create_convex_prism_brush(points,w-length/2,w+length/2,material)
    planes = []
    for plane in brush.planes:
        normal = [0.,0.,0.]
        for i, value in zip(order,(plane.a,plane.b,plane.c)):normal[i]=value
        planes.append(Plane(*normal,plane.d))
    brush.planes = planes
    surface = SurfaceState(material=material)
    surface.validate()
    brush.surfaces = [surface for _ in planes]
    return brush
