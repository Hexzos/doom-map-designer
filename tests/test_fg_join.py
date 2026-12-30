import pytest
from tests.test_fg_fix import separated,options,prepare,build
from dmd.project.generative_spatial import ProjectSpatialGeometry


@pytest.mark.parametrize("mirror",[1,-1])
@pytest.mark.parametrize("turn",range(4))
def test_flush(mirror,turn):
    p=separated()
    r,c=p.semantic_world.objects
    def transform(x,y):
        y*=mirror
        for _ in range(turn):
            x,y=-y,x
        return x,y
    for obj in (r,c):
        obj.footprint=tuple(transform(*pt) for pt in obj.footprint)
    staged,_=prepare(p,r.id,c.id,options(r,c,16)[0],16)
    world=build(staged).physical_world
    corridor=next(o for o in world.objects if o.semantic_object_id==c.id)
    room=next(o for o in world.objects if o.semantic_object_id==r.id)
    geo=ProjectSpatialGeometry()
    vertices={(round(x,6),round(y,6)) for b in corridor.brushes for x,y,z in geo.vertices(b)}
    assert {transform(272,0),transform(288,16),transform(368,96),transform(384,112)} <= vertices
    assert not any(geo.intersects(a,b) for a in corridor.brushes for b in room.brushes)
    assert len(world.openings)==1


@pytest.mark.parametrize("direction",[-1,1])
def test_oblique_corridor_cardinal_wall(direction):
    p=separated()
    r,c=p.semantic_world.objects
    r.footprint=((0,0),(768,0),(768,768),(0,768))
    dx=320*direction
    c.footprint=((272+dx,-320),(496+dx,-320),(496,0),(272,0))
    staged,_=prepare(p,r.id,c.id,options(r,c,16)[0],16)
    world=build(staged).physical_world
    geo=ProjectSpatialGeometry()
    corridor=next(o for o in world.objects if o.semantic_object_id==c.id)
    room=next(o for o in world.objects if o.semantic_object_id==r.id)
    assert not any(geo.intersects(a,b) for a in corridor.brushes for b in room.brushes)
    assert len({round(x,5) for b in corridor.brushes for x,y,z in geo.vertices(b) if abs(y)<1e-5})==4
