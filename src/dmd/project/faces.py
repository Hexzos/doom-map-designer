"""Revision-bound face selections and rigid, flush copies."""
from dataclasses import dataclass, replace
from math import isfinite
from dmd.core.generative.contracts import GeneratedCandidate
from dmd.project.xyz import (EPSILON, Selection, extract, solid, vertices, grid_check,
                             validate_destination, revision)


def normal(plane):
    return plane.a, plane.b, plane.c


def cardinal(n):
    if sorted(map(abs,n)) != [0,0,1]:
        raise ValueError("Choose a flat face aligned with a world axis.")
    return next(i for i,x in enumerate(n) if x)


def distance(plane, point):
    return plane.d + sum(a*b for a,b in zip(normal(plane),point,strict=True))


def polygon(selection, index):
    piece = selection.pieces[0]
    plane = piece.planes[index]
    return tuple(v for v in vertices((piece,)) if abs(distance(plane,v)) <= EPSILON)


@dataclass(frozen=True)
class Face:
    selection: Selection
    index: int

    @property
    def plane(self):
        return self.selection.pieces[0].planes[self.index]

    @property
    def center(self):
        points = polygon(self.selection,self.index)
        if len(points)<3:
            raise ValueError("Face has no usable area.")
        return tuple(sum(axis)/len(points) for axis in zip(*points))

    @property
    def surface(self):
        return self.selection.pieces[0].surfaces[self.index]


def resolve(project, component):
    if not component or component.component_type != 'FACE':
        raise ValueError("Click a single visible face in Perspective.")
    snap = extract(project,[component.brush_id])
    if (len(snap.keys)!=1 or snap.keys[0][0]!=component.physical_object_id or
            not 0 <= component.topology_index < len(snap.pieces[0].planes)):
        raise ValueError("Face changed. Select it again.")
    return Face(snap,component.topology_index)


def displaced(current, face, offset):
    if current != face.selection or len(current.pieces)!=1:
        raise ValueError("Face changed. Select it again.")
    cardinal(normal(face.plane))
    if not isfinite(offset) or not offset:
        raise ValueError("Enter a non-zero distance along the normal.")
    old = current.pieces[0]
    brush = solid.moved_face(old.to_brush(),face.index,offset)
    piece = GeneratedCandidate.from_brush(old.id,(),brush)
    result = replace(current,pieces=(piece,),vertices=vertices((piece,)))
    def topology(s):
        return sorted(tuple(i for i,p in enumerate(s.pieces[0].planes)
                            if abs(distance(p,v))<=EPSILON) for v in s.vertices)
    if topology(current)!=topology(result):
        raise ValueError("This move changes face connections. Reduce the offset.")
    return result


def anchored(project, source, support, axis, degrees, offset, grid, reservations=None):
    """Align the two face centroids. Offset is along the two remaining world axes."""
    target = support.selection
    origin = source.selection
    if target.version != revision(project):
        raise ValueError("Destination changed. Select the support again.")
    if target.source.read()['reference']:
        raise ValueError("Open a regular project to choose a destination.")
    if not origin.source.read()['reference']:
        if origin.document != project.identity.id:
            raise ValueError("Choose a source in this document.")
        obj = next((o for o in project.physical_world.objects if o.id==origin.keys[0][0]),None)
        if (not obj or obj.semantic_object_id or obj.import_session_id or
                obj.properties.get('provenance')!='MANUAL_PHYSICAL' or
                any(obj.properties.get(k) for k in ('generation','physical_locked','structural_replacement',
                                                    'internal_edit_locked','physical_manual_divergence','anchor_origin'))):
            raise ValueError("Choose an independent unlocked manual brush as source.")
    if origin.document == project.identity.id and origin.version != target.version:
        raise ValueError("Source changed. Choose the source face again.")
    if origin.keys[0][:2] == target.keys[0][:2] and origin.document==target.document:
        raise ValueError("Choose another brush for support.")
    n = normal(support.plane)
    fixed = cardinal(n)
    cardinal(normal(source.plane))
    if len(offset)!=2 or not all(map(isfinite,offset)):
        raise ValueError("Enter two finite offsets along the support.")
    shifts = iter(offset)
    delta = tuple(support.center[i]-source.center[i]+(0 if i==fixed else next(shifts))
                  for i in range(3))
    proposal = origin.transform(source.center,delta,axis,degrees)
    plane = proposal.pieces[0].planes[source.index]
    if normal(plane) != tuple(-x for x in n):
        raise ValueError("Faces must point in opposite directions. Choose a rotation or another face.")
    contact = polygon(proposal,source.index)
    if len(contact)<3 or any(abs(distance(support.plane,v))>EPSILON or
            any(distance(p,v)>EPSILON for p in target.pieces[0].planes) for v in contact):
        raise ValueError("The source face must fit completely on the support. Adjust offsets.")
    status,shift = grid_check(proposal.vertices,grid)
    if status!='GRID_ALIGNED':
        if status=='TRANSLATION_COMPATIBLE':
            raise ValueError(f"Off grid. XYZ shift {shift} would align vertices. Keep flush contact.")
        raise ValueError("Cannot align all vertices on this grid by moving the copy.")
    validate_destination(project,proposal,grid,reservations)
    return proposal,delta
