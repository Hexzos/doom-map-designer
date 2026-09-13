import pytest
from dmd.core.connector_validation import brush_bounds
from dmd.core.deck import Deck
from dmd.project import CommitScope,DMDProject,PhysicalCommitService,SemanticObject,SemanticSpatialResolver,SharedBoundaryPolicy,SpatialRelationship

def room(identifier,points,z=0,height=160):
    return SemanticObject(identifier,identifier,"ROOM","deck",footprint=tuple(points),base_z=z,height=height,thickness=16,construction="HOLLOW",properties={"geometry_closed":True,"semantic_resolved":True,"deck_resolved":True,"extrusion_configured":True})
def project(*objects,policy=SharedBoundaryPolicy.AUTO_OPTIMIZED):
    value=DMDProject.new("Room partitions");value.add_deck(Deck("deck","Ground",1,0));value.semantic_world.objects.extend(objects);value.extensions["shared_boundary_policy"]=policy.value;return value
def physical(value):
    proposal=PhysicalCommitService().propose(value,scope=CommitScope.ALL);assert proposal.can_commit;return proposal
def wall_layers(proposal,x,y,z=64):
    result=[]
    for unit in proposal.units:
        if not unit.physical_object:continue
        for brush in unit.physical_object.brushes:
            bounds=brush_bounds(brush)
            if bounds.max_x-bounds.min_x<=32 and bounds.min_x-1e-7<=x<=bounds.max_x+1e-7 and bounds.min_y-1e-7<=y<=bounds.max_y+1e-7 and bounds.min_z<z<bounds.max_z:result.append((unit.semantic_object_id,bounds))
    return result

def test_full_shared_room_wall_has_one_canonical_layer_and_no_opening():
    value=project(room("a",((0,0),(100,0),(100,100),(0,100))),room("b",((100,0),(200,0),(200,100),(100,100))));resolution=SemanticSpatialResolver().resolve(value);proposal=physical(value)
    assert len(value.semantic_world.objects)==2 and any(item.relationship is SpatialRelationship.PRESERVE_PARTITIONS for item in resolution.relationships) and not proposal.opening_records
    assert len(wall_layers(proposal,100,50))==1

def test_partial_shared_interval_only_deduplicates_overlap():
    value=project(room("a",((0,0),(200,0),(200,100),(0,100))),room("b",((200,25),(300,25),(300,75),(200,75))));proposal=physical(value)
    assert len(wall_layers(proposal,200,50))==1 and len(wall_layers(proposal,200,10))==1 and len(wall_layers(proposal,200,90))==1

def test_reversed_winding_produces_same_single_partition_layer():
    value=project(room("a",((0,0),(100,0),(100,100),(0,100))),room("b",tuple(reversed(((100,0),(200,0),(200,100),(100,100))))));assert len(wall_layers(physical(value),100,50))==1

def test_vertical_mismatch_does_not_remove_required_wall_geometry():
    value=project(room("a",((0,0),(100,0),(100,100),(0,100)),0,160),room("b",((100,0),(200,0),(200,100),(100,100)),32,128));assert len(wall_layers(physical(value),100,50,64))==2

def test_preserve_double_wall_keeps_intentional_two_layers():
    value=project(room("a",((0,0),(100,0),(100,100),(0,100))),room("b",((100,0),(200,0),(200,100),(100,100))),policy=SharedBoundaryPolicy.PRESERVE_DOUBLE_WALL);assert len(wall_layers(physical(value),100,50))==2
