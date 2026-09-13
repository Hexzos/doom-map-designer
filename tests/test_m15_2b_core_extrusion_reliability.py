import copy
import pytest
from dmd.core.deck import Deck
from dmd.project import ConfigureExtrusionCommand,DMDProject,ExtrusionReadinessState,ExtrusionWorkflowService,PhysicalCommitService,ProposalStaleError,SemanticObject

def shape(identifier,kind,points,closed=True):
    return SemanticObject(identifier,identifier,kind,"deck",footprint=tuple(points),height=160,thickness=16,construction="AUTO",properties={"geometry_closed":closed,"semantic_resolved":True,"deck_resolved":True})
def project(*objects):
    value=DMDProject.new("M15.2B");value.add_deck(Deck("deck","Ground",0,0));value.semantic_world.objects.extend(objects);workflow=ExtrusionWorkflowService();ConfigureExtrusionCommand(value,workflow.express_changes(value,"deck","STANDARD")).redo();return value,workflow

@pytest.mark.parametrize("obj",(
    shape("room","ROOM",((0,0),(256,0),(256,192),(0,192))),
    shape("rectangle","SOLID",((0,0),(128,0),(128,96),(0,96))),
    shape("triangle","SOLID",((0,0),(128,0),(64,96))),
    shape("pentagon","SOLID",((0,0),(96,0),(144,48),(96,112),(0,96))),
    shape("open_wall","SOLID",((0,0),(192,0)),False),
))
def test_simple_geometry_preview_and_generate_share_exact_proposal(obj):
    value,workflow=project(obj);proposal=workflow.proposal(value,"deck");before=copy.deepcopy(value.physical_world)
    assert proposal.can_commit and proposal.project_id==value.identity.id and proposal.deck_id=="deck" and proposal.configuration_hash and proposal.proposed_brush_count>0 and value.physical_world==before
    result=PhysicalCommitService().commit(value,proposal);assert result.brush_count==proposal.proposed_brush_count and len(value.physical_world.objects)==1

def test_proposal_freshness_blocks_changed_source_without_partial_commit():
    value,workflow=project(shape("room","ROOM",((0,0),(256,0),(256,192),(0,192))));proposal=workflow.proposal(value,"deck");value.semantic_world.get("room").height=192;before=copy.deepcopy(value.physical_world)
    with pytest.raises(ProposalStaleError,match="PREVIEW_STALE"):PhysicalCommitService().commit(value,proposal)
    assert value.physical_world==before

def test_proposal_freshness_includes_new_object_on_same_deck():
    value,workflow=project(shape("room","ROOM",((0,0),(256,0),(256,192),(0,192))));proposal=workflow.proposal(value,"deck")
    value.semantic_world.objects.append(shape("late","SOLID",((320,0),(384,0),(384,64),(320,64))))
    with pytest.raises(ProposalStaleError,match="PREVIEW_STALE"):PhysicalCommitService().commit(value,proposal)

def test_readiness_reports_object_level_reasons_and_stale_deck():
    value,workflow=project(shape("room","ROOM",((0,0),(128,0),(128,128),(0,128))));result=workflow.readiness_validator.validate(value,"missing")
    assert result.state is ExtrusionReadinessState.BLOCKED and any("Stale Deck reference" in item for item in result.blockers)
    value.semantic_world.get("room").properties["extrusion_configured"]=False;result=workflow.readiness_validator.validate(value,"deck");assert result.objects[0].reason=="NO_EXTRUSION_CONFIGURATION"

def test_ten_independent_simple_regions_generate_transactionally():
    objects=[shape(f"solid:{index}","SOLID",((index*160,0),(index*160+96,0),(index*160+96,96),(index*160,96))) for index in range(10)];value,workflow=project(*objects);proposal=workflow.proposal(value,"deck");assert proposal.can_commit and len(proposal.units)==10 and proposal.proposed_brush_count==10;PhysicalCommitService().commit(value,proposal);assert len(value.physical_world.objects)==10
