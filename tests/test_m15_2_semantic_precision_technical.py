from math import isclose
from PySide6.QtGui import QUndoStack

from dmd.core.deck import Deck
from dmd.core.footprint import Footprint2D,Point2D
from dmd.core.opening_planning import OpeningIntent,OpeningIntentMode,OpeningPlanner,OpeningType
from dmd.gui.alignment import AlignmentService
from dmd.gui.commands import CreateAutoLightSetCommand,CreatePhysicalProposalCommand,TransformTechnicalEntityCommand
from dmd.gui.viewports.first_person_noclip import FreeCameraState,project_point,projection_focal
from dmd.objects.corridor import Corridor
from dmd.persistence import deserialize_project,serialize_project
from dmd.project import AutoLightSetService,BoundaryDisposition,BoundaryConnectionService,CommitScope,DMDProject,PhysicalCommitService,PhysicalEditingService,SemanticObject,SharedBoundaryPolicy,SpatialRelationship,TechnicalEntityService,VisportalValidator
from dmd.project.semantic_spatial import SemanticSpatialResolver

def project():
    value=DMDProject.new("M15.2");value.add_deck(Deck("deck","Ground",0,0));return value
def shape(identifier,kind,points,source=False,height=128,thickness=16):
    return SemanticObject(identifier,identifier,kind,"deck",source_id="svg" if source else None,footprint=tuple(points),height=height,thickness=thickness,construction="HOLLOW",properties={"geometry_closed":True,"semantic_resolved":True,"deck_resolved":True})

def test_room_corridor_authority_and_origin_independence():
    value=project();room=shape("room","ROOM",((0,0),(100,0),(100,100),(0,100)),True);corridor=shape("corridor","CORRIDOR",((100,35),(300,35),(300,65),(100,65)),False);value.semantic_world.objects.extend((room,corridor));result=SemanticSpatialResolver().resolve(value)
    assert result.relationships[0].relationship is SpatialRelationship.AUTHORITATIVE_BOUNDARY
    dispositions={item.owner_id:item.disposition for item in result.boundary_intervals};assert dispositions=={"room":BoundaryDisposition.GENERATE_WALL,"corridor":BoundaryDisposition.SUPPRESS_SHARED_BOUNDARY}
    assert {item.provenance for item in result.boundary_intervals}=={"IMPORTED_SVG","MANUAL_DMD"}

def test_room_overlap_preserves_partitions_and_corridor_overlap_merges():
    value=project();value.semantic_world.objects.extend((shape("a","ROOM",((0,0),(100,0),(100,40),(0,40))),shape("b","ROOM",((30,-30),(70,-30),(70,70),(30,70)))));assert SemanticSpatialResolver().resolve(value).relationships[0].relationship is SpatialRelationship.PRESERVE_PARTITIONS
    value.semantic_world.objects[:]=[shape("a","CORRIDOR",((0,0),(100,0),(100,40),(0,40))),shape("b","CORRIDOR",((30,-30),(70,-30),(70,70),(30,70)))];assert SemanticSpatialResolver().resolve(value).relationships[0].relationship is SpatialRelationship.MERGED_REGION

def test_exact_duplicate_corridor_auto_suppresses_only_physical_duplicate():
    value=project();points=((0,0),(128,0),(128,32),(0,32));value.semantic_world.objects.extend((shape("a","CORRIDOR",points),shape("b","CORRIDOR",points)));result=SemanticSpatialResolver().resolve(value)
    assert len(value.semantic_world.objects)==2 and len(result.regions)==1 and result.relationships[0].relationship is SpatialRelationship.EXACT_OVERLAP
    value.extensions["shared_boundary_policy"]=SharedBoundaryPolicy.PRESERVE_DOUBLE_WALL.value;assert len(SemanticSpatialResolver().resolve(value).regions)==2

def test_simple_corridor_uses_flat_native_caps_without_diagonal_residuals():
    corridor=Corridor.from_footprint("free",Footprint2D(points=[Point2D(*p) for p in ((0,0),(320,0),(320,48),(0,48))]),0,128,16,16,16)
    shell=corridor.generate_shell();assert len(shell.wall_brushes)==4
    assert all(sum(abs(value)>1e-7 for value in (plane.a,plane.b,plane.c))==1 for brush in shell.generate_brushes() for plane in brush.planes)

def test_passage_starts_at_playable_floor_and_preserves_lintel():
    from dmd.objects.room import Room
    room=Room.from_footprint("room",Footprint2D(points=[Point2D(*p) for p in ((0,0),(100,0),(100,100),(0,100))]),0,128,16,16,16);corridor=Corridor.from_footprint("corridor",Footprint2D(points=[Point2D(*p) for p in ((100,35),(300,35),(300,65),(100,65))]),0,128,16,16,16);level=type("Level",(),{"rooms":[room],"corridors":[corridor],"solids":[],"openings":[]})()
    planner=OpeningPlanner(level,corner_clearance=0);candidate=planner.discover(OpeningIntent("auto",OpeningIntentMode.AUTO))[0];plan=planner.plan(OpeningIntent("p",OpeningIntentMode.EXPLICIT,OpeningType.PASSAGE,width=30),candidate)
    assert plan.can_commit and plan.cut_volume.bounds.min_z==0 and plan.cut_volume.bounds.max_z<=112

def test_rectilinear_fov_is_aspect_derived_and_lines_remain_lines():
    camera=FreeCameraState(position=(0,0,0),yaw=0,pitch=0);assert isclose(projection_focal(1080,75),projection_focal(1080,75));assert projection_focal(1080,75)!=projection_focal(768,75)
    points=[project_point((x,100,0),camera,1920,1080) for x in (-10,0,10)];assert isclose(points[1][0],(points[0][0]+points[2][0])/2)

def test_smart_alignment_centers_different_width_objects_and_toggle():
    moving=shape("small","ROOM",((0,0),(128,0),(128,64),(0,64)));target=shape("large","ROOM",((300,0),(556,0),(556,64),(300,64)));service=AlignmentService(200);result=service.resolve_snap((moving,),(target,),(360,0));assert result and any(item.kind=="CENTER_X" for item in result.guides);assert service.resolve_snap((moving,),(target,),(360,0),enabled=False) is None

def test_light_move_radius_independent_undo_and_round_trip():
    value=project();entity=TechnicalEntityService().point_light(value,(1,2,3),(100,110,120));value.physical_world.extensions.setdefault("org.doom-map-designer.technical-entities-v1",[]).append(entity);stack=QUndoStack();stack.push(TransformTechnicalEntityCommand(value,entity["id"],(10,20,30)));assert entity["origin"]==[10,20,30] and entity["light_radius"]==[100,110,120];stack.undo();assert entity["origin"]==[1,2,3];loaded=deserialize_project(serialize_project(value));assert loaded.physical_world.extensions["org.doom-map-designer.technical-entities-v1"][0]["origin"]==[1,2,3]

def test_auto_light_set_preview_coverage_commit_and_editability():
    value=project();room=shape("room","ROOM",((0,0),(800,0),(800,160),(0,160)),height=256);value.semantic_world.objects.append(room);proposal=AutoLightSetService().propose(room);assert proposal.can_commit and 1<len(proposal.candidates)<10 and all(item.radius[2]>=abs(item.origin[2]-16) for item in proposal.candidates)
    stack=QUndoStack();command=CreateAutoLightSetCommand(value,proposal);stack.push(command);assert len(command.entities)==len(proposal.candidates);first=command.entities[0];stack.push(TransformTechnicalEntityCommand(value,first["id"],(first["origin"][0]+16,*first["origin"][1:])));assert next(item for item in value.physical_world.extensions["org.doom-map-designer.technical-entities-v1"] if item["id"]==first["id"])["origin"][0]==first["origin"][0]+16

def test_visportal_creation_preserves_existing_brush_model_count():
    from dmd.project.physical_editing import create_manual_block
    value=project();value.physical_world.objects.append(create_manual_block("base",(0,0,0,64,64,64),"base"));before=len(PhysicalEditingService().refs(value));proposal=VisportalValidator().create((80,0,0,88,64,96),8);command=CreatePhysicalProposalCommand(value,proposal,"Visportal");command.redo();after=len(PhysicalEditingService().refs(value));assert before==1 and after==2 and any(obj.id=="base" for obj in value.physical_world.objects)

def _physical_bounds(proposal):
    from dmd.core.connector_validation import brush_bounds
    return [(unit.semantic_object_id,brush_bounds(brush)) for unit in proposal.units if unit.physical_object for brush in unit.physical_object.brushes]

def test_room_corridor_resolves_before_hollow_and_passage_is_physically_clear():
    value=project();room=shape("room","ROOM",((0,0),(256,0),(256,256),(0,256)),height=256);corridor=shape("corridor","CORRIDOR",((64,-256),(192,-256),(192,0),(64,0)),height=256);value.semantic_world.objects.extend((room,corridor));BoundaryConnectionService().refresh_project(value);proposal=PhysicalCommitService().propose(value,scope=CommitScope.ALL)
    assert proposal.can_commit and len(proposal.opening_records)==1 and proposal.opening_records[0]["width"]==128
    passage=type("Box",(),{"min_x":65,"max_x":191,"min_y":0,"max_y":16,"min_z":1,"max_z":127})()
    obstructing=[(owner,bounds) for owner,bounds in _physical_bounds(proposal) if bounds.overlaps(passage)]
    assert not obstructing

def test_corridor_cross_union_has_no_internal_center_wall_before_hollow():
    value=project();horizontal=shape("horizontal","CORRIDOR",((0,160),(400,160),(400,240),(0,240)),height=192);vertical=shape("vertical","CORRIDOR",((160,0),(240,0),(240,400),(160,400)),height=192);value.semantic_world.objects.extend((horizontal,vertical));proposal=PhysicalCommitService().propose(value,scope=CommitScope.ALL)
    assert proposal.can_commit
    center=type("Box",(),{"min_x":176,"max_x":224,"min_y":176,"max_y":224,"min_z":1,"max_z":160})()
    assert not [(owner,bounds) for owner,bounds in _physical_bounds(proposal) if bounds.overlaps(center)]

def test_corridor_union_preserve_double_wall_policy_and_room_partitions_regressions():
    value=project();points=((0,0),(192,0),(192,64),(0,64));value.semantic_world.objects.extend((shape("a","CORRIDOR",points),shape("b","CORRIDOR",points)));value.extensions["shared_boundary_policy"]=SharedBoundaryPolicy.PRESERVE_DOUBLE_WALL.value;proposal=PhysicalCommitService().propose(value,scope=CommitScope.ALL)
    assert proposal.can_commit and len([unit for unit in proposal.units if unit.physical_object])==2 and proposal.proposed_brush_count==12
    value=project();value.semantic_world.objects.extend((shape("a","ROOM",((0,64),(256,64),(256,128),(0,128))),shape("b","ROOM",((96,0),(160,0),(160,192),(96,192)))));proposal=PhysicalCommitService().propose(value,scope=CommitScope.ALL)
    assert proposal.can_commit and len([unit for unit in proposal.units if unit.physical_object])==2

def test_arbitrary_angle_corridor_overlap_uses_resolved_exterior_boundaries():
    value=project();value.semantic_world.objects.extend((shape("a","CORRIDOR",((0,80),(320,80),(320,144),(0,144))),shape("b","CORRIDOR",((120,-20),(176,-48),(280,160),(224,188)))));proposal=PhysicalCommitService().propose(value,scope=CommitScope.ALL)
    assert proposal.can_commit and proposal.proposed_brush_count>0
    assert all(unit.physical_object.properties.get("resolved_construction",{}).get("pipeline") for unit in proposal.units if unit.physical_object)
