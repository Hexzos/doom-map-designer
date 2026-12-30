from PySide6.QtGui import QUndoStack
import pytest

from dmd.core.deck import Deck
from dmd.gui.commands import CreateSemanticShapeCommand,SvgAuthoringPropertyCommand
from dmd.project import DMDProject,SemanticObject
from dmd.project.authoring import AuthoringReadinessService,display_kind
from dmd.project.semantic_spatial import SameTypeOverlapPolicy,SemanticSpatialResolver,SpatialRelationship
from dmd.project.extrusion_workflow import ExtrusionWorkflowService
from dmd.project.physical_commit import CommitScope,PhysicalCommitService

def project():
    value=DMDProject.new("M14.13");value.add_deck(Deck("deck:ground","Ground",1,0));return value
def shape(object_id,kind,points,z=0,height=128,closed=True):
    return SemanticObject(object_id,object_id,kind,"deck:ground",footprint=tuple(points),base_z=z,height=height,thickness=8,construction="AUTO",properties={"geometry_closed":closed,"semantic_resolved":kind!="REFERENCE","deck_resolved":True})

def test_create_is_always_reference_and_assignment_is_separate_undoable_state():
    value=project();stack=QUndoStack();create=CreateSemanticShapeCommand(value,"ROOM","deck:ground",((0,0),(64,0),(64,64),(0,64)));stack.push(create)
    assert display_kind(create.created.kind)=="REFERENCE" and create.created.properties["semantic_resolved"] is False
    stack.push(SvgAuthoringPropertyCommand(value,create.created.id,"kind","ROOM"));assert display_kind(create.created.kind)=="ROOM"
    stack.undo();assert display_kind(create.created.kind)=="REFERENCE"

@pytest.mark.parametrize("kind,allowed",(("REFERENCE",True),("SOLID",True),("ROOM",False),("CORRIDOR",False),("VOID",False)))
def test_open_single_segment_semantic_eligibility(kind,allowed):
    value=project();obj=shape("line","REFERENCE",((0,0),(128,0)),closed=False);value.semantic_world.objects.append(obj)
    if allowed:
        SvgAuthoringPropertyCommand(value,obj.id,"kind",kind).redo();assert display_kind(obj.kind)==kind
    else:
        with pytest.raises(ValueError,match=f"OPEN_{kind}_BLOCKED"):SvgAuthoringPropertyCommand(value,obj.id,"kind",kind)

def test_reference_gate_blocks_generation_readiness():
    value=project();obj=shape("ref","REFERENCE",((0,0),(64,0),(64,64),(0,64)));value.semantic_world.objects.append(obj)
    result=AuthoringReadinessService().evaluate(value,obj)
    assert not result.ready and any(d.code=="REFERENCE_REQUIRES_SEMANTIC_ASSIGNMENT" for d in result.diagnostics)
    assert ExtrusionWorkflowService().summary(value,"deck:ground").blocked_ids==("ref",)

def test_open_multisegment_solid_generates_one_continuous_offset_volume():
    value=project();obj=shape("wall","STRUCTURAL_SOLID",((0,0),(128,0),(128,128)),closed=False);obj.construction="SOLID";obj.thickness=16;value.semantic_world.objects.append(obj)
    proposal=PhysicalCommitService().propose(value,(obj.id,),CommitScope.SELECTED)
    assert proposal.can_commit and proposal.proposed_brush_count>=1
    physical=proposal.units[0].physical_object
    assert physical and physical.properties["construction"]=="SOLID" and all(role=="WALL" for role in physical.properties["brush_roles"])

def test_room_owns_overlap_and_corridor_is_trimmed_exactly_to_both_boundaries():
    value=project();a=shape("room-a","ROOM",((0,0),(100,0),(100,100),(0,100)));b=shape("room-b","ROOM",((300,0),(400,0),(400,100),(300,100)));c=shape("corridor","CORRIDOR",((50,35),(350,35),(350,65),(50,65)));value.semantic_world.objects.extend((a,b,c))
    result=SemanticSpatialResolver().resolve(value);corridor=[r for r in result.regions if r.owner_id=="corridor"]
    assert result.can_generate and len(corridor)==1 and min(x for x,_ in corridor[0].footprint)==100 and max(x for x,_ in corridor[0].footprint)==300
    assert sum(r.relationship is SpatialRelationship.AUTHORITATIVE_BOUNDARY for r in result.relationships)==2
    proposal=PhysicalCommitService().propose(value,(a.id,b.id,c.id),CommitScope.SELECTED)
    assert proposal.can_commit and len(proposal.opening_records)==2
    corridor_physical=next(unit.physical_object for unit in proposal.units if unit.semantic_object_id=="corridor")
    assert corridor_physical.properties["base_z"]==0

def test_same_type_overlap_derives_region_without_mutating_sources_and_is_deterministic():
    value=project();a=shape("a","ROOM",((0,0),(100,0),(100,100),(0,100)));b=shape("b","ROOM",((50,50),(150,50),(150,150),(50,150)));value.semantic_world.objects.extend((b,a));before=(a.footprint,b.footprint)
    first=SemanticSpatialResolver().resolve(value);second=SemanticSpatialResolver().resolve(value)
    # M15.2 preserves Room partitions and semantic identity by default.
    assert not first.derived_regions
    assert any(item.relationship is SpatialRelationship.PRESERVE_PARTITIONS for item in first.relationships)
    assert first==second and (a.footprint,b.footprint)==before

def test_union_policy_omits_derived_region_and_z_separation_prevents_resolution():
    value=project();a=shape("a","ROOM",((0,0),(100,0),(100,100),(0,100)),0,64);b=shape("b","ROOM",((50,50),(150,50),(150,150),(50,150)),128,64);value.semantic_world.objects.extend((a,b))
    result=SemanticSpatialResolver().resolve(value,policy=SameTypeOverlapPolicy.UNION)
    assert not result.derived_regions and result.relationships[0].relationship is SpatialRelationship.Z_SEPARATED
