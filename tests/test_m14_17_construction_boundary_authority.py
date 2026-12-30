import copy

from dmd.core.deck import Deck
from dmd.persistence import deserialize_project,serialize_project
from dmd.project import (BoundaryResolution,ClosedBoundaryResolver,CommitScope,DMDProject,
    PhysicalCommitService,PlaneSolidService,SemanticObject)


def project():
    value=DMDProject.new("M14.17");value.add_deck(Deck("deck","Deck",1,0));return value
def semantic(object_id,kind,points,*,closed=True,z=0,height=128,thickness=8):
    return SemanticObject(object_id,object_id,kind,"deck",footprint=tuple(points),base_z=z,height=height,thickness=thickness,construction="AUTO" if kind!="SOLID" else "SOLID",properties={"geometry_closed":closed,"semantic_resolved":True,"deck_resolved":True,"extrusion_configured":True})
def room(object_id="room",kind="ROOM",z=0,height=128):return semantic(object_id,kind,((0,0),(100,0),(100,100),(0,100)),z=z,height=height)
def wall(points,z=0,height=128):return semantic("open", "SOLID",points,closed=False,z=z,height=height,thickness=8)
def resolve(open_object,*closed):return ClosedBoundaryResolver().resolve(open_object,PhysicalCommitService._runtime(open_object),closed)
def bounds(brush):return PlaneSolidService().analyze(brush).metrics.bounds


def test_room_corridor_and_closed_solid_share_normalized_solid_brush_model():
    value=project();objects=(room("room","ROOM"),room("corridor","CORRIDOR"),room("closed-solid","SOLID"));objects[1].footprint=((200,0),(300,0),(300,100),(200,100));objects[2].footprint=((400,0),(500,0),(500,100),(400,100));value.semantic_world.objects.extend(objects);proposal=PhysicalCommitService().propose(value,tuple(item.id for item in objects),CommitScope.SELECTED);assert proposal.can_commit
    physical={unit.semantic_object_id:unit.physical_object for unit in proposal.units}
    assert physical["room"].properties["construction"]==physical["corridor"].properties["construction"]=="HOLLOW"
    assert {role.split("_")[0] for role in physical["room"].properties["brush_roles"]}>={"FLOOR","CEILING","WALL"}
    assert physical["closed-solid"].properties["construction"]=="SOLID" and all(role=="SOLID" for role in physical["closed-solid"].properties["brush_roles"])
    assert all(PlaneSolidService().analyze(brush).metrics for item in physical.values() for brush in item.brushes)


def test_concave_room_and_closed_solid_remain_one_owner_with_many_safe_brushes():
    l_shape=((0,0),(240,0),(240,80),(80,80),(80,240),(0,240));value=project();room_object=semantic("l-room","ROOM",l_shape);solid_object=semantic("l-solid","SOLID",tuple((x+400,y) for x,y in l_shape));value.semantic_world.objects.extend((room_object,solid_object));proposal=PhysicalCommitService().propose(value,(room_object.id,solid_object.id),CommitScope.SELECTED);assert proposal.can_commit
    for unit in proposal.units:
        assert unit.physical_object.semantic_object_id==unit.semantic_object_id and len(unit.physical_object.brushes)>1 and all(PlaneSolidService().analyze(brush).metrics for brush in unit.physical_object.brushes)


def test_t_junction_terminates_open_wall_and_preserves_closed_source():
    closed=room();open_object=wall(((-50,50),(10,50)));before=(copy.deepcopy(closed.footprint),copy.deepcopy(open_object.footprint));result=resolve(open_object,closed)
    assert result.records[0].classification is BoundaryResolution.AUTHORITATIVE_TERMINATION and max(bounds(brush)[3] for brush in result.brushes)<=0
    assert (closed.footprint,open_object.footprint)==before and result.records[0].source_preserved


def test_crossing_splits_open_construction_on_both_sides():
    result=resolve(wall(((-50,50),(150,50))),room());assert result.records[0].classification is BoundaryResolution.OPEN_SOLID_SPLIT and len(result.brushes)==2
    spans=sorted((bounds(brush)[0],bounds(brush)[3]) for brush in result.brushes);assert spans[0][1]<=0 and spans[1][0]>=100


def test_exact_endpoint_is_preserved_without_extension_or_extra_brush():
    result=resolve(wall(((-50,50),(0,50))),room());assert result.records[0].classification is BoundaryResolution.EXACT_TERMINATION and len(result.brushes)==1 and bounds(result.brushes[0])[3]==0


def test_redundant_and_partial_wall_overlap_are_suppressed_selectively():
    redundant=resolve(wall(((0,4),(100,4))),room());assert redundant.records[0].classification is BoundaryResolution.REDUNDANT_OVERLAP and not redundant.brushes
    partial=resolve(wall(((-50,4),(50,4))),room());assert partial.records[0].classification is BoundaryResolution.OPEN_SOLID_PARTIAL_SUPPRESSION and partial.brushes and max(bounds(brush)[3] for brush in partial.brushes)<=0


def test_closed_corridor_and_closed_solid_are_authoritative_too():
    for kind in ("CORRIDOR","SOLID"):
        result=resolve(wall(((-50,50),(10,50))),room(f"closed-{kind}",kind));assert result.records[0].classification is BoundaryResolution.AUTHORITATIVE_TERMINATION


def test_diagonal_authority_preserves_diagonal_and_splits_without_orthogonalization():
    diagonal=semantic("diagonal","ROOM",((0,0),(100,100),(0,200),(-100,100)));open_object=wall(((-150,100),(150,100)));before=diagonal.footprint;result=resolve(open_object,diagonal);assert result.records[0].classification is BoundaryResolution.OPEN_SOLID_SPLIT and diagonal.footprint==before and len(result.brushes)>=2


def test_z_nonintersection_does_not_terminate_and_partial_z_only_resolves_overlap():
    separate=resolve(wall(((-50,50),(150,50)),z=256,height=64),room());assert not separate.records and len(separate.brushes)==1
    partial=resolve(wall(((-50,50),(150,50)),z=64,height=128),room(height=128));assert {record.z_interval for record in partial.records}=={(64.0,128.0)} and any(bounds(brush)[2]>=128 for brush in partial.brushes)


def test_commit_records_roles_owner_and_boundary_diagnostics_without_source_mutation():
    value=project();closed=room();open_object=wall(((-50,50),(150,50)));value.semantic_world.objects.extend((closed,open_object));before=copy.deepcopy(open_object.footprint);proposal=PhysicalCommitService().propose(value,(closed.id,open_object.id),CommitScope.SELECTED);physical=next(unit.physical_object for unit in proposal.units if unit.semantic_object_id==open_object.id)
    assert proposal.can_commit and physical.properties["semantic_owner"]==open_object.id and physical.properties["physical_geometry_type"]=="SOLID_BRUSHES" and all(role=="WALL" for role in physical.properties["brush_roles"])
    assert physical.properties["boundary_authority"]["records"][0]["classification"]=="OPEN_SOLID_SPLIT" and open_object.footprint==before


def test_normalized_metadata_round_trips_without_schema_breakage():
    value=project();closed=room();open_object=wall(((-50,50),(150,50)));value.semantic_world.objects.extend((closed,open_object));service=PhysicalCommitService();proposal=service.propose(value,(closed.id,open_object.id),CommitScope.SELECTED);service.commit(value,proposal);payload=serialize_project(value);clone=deserialize_project(payload);physical=next(item for item in clone.physical_world.objects if item.semantic_object_id==open_object.id)
    assert serialize_project(clone)==payload and physical.properties["construction_strategy"]=="SOLID" and physical.properties["boundary_authority"]["authority"]=="OPEN_CONSTRUCTION_PATH"
