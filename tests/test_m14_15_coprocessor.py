import copy,json
from dmd.core.deck import Deck
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.project import (BrushCandidate,BrushCoprocessor,CapabilityMatrix,CapabilityType,ComplexityClass,CoprocessorContext,CoprocessorMode,CoprocessorScheduler,CoprocessorStatus,DMDProject,FidelityAnalyzer,GeometryComplexityAnalyzer,GeometryRiskAnalyzer,LongWallAnalyzer,PhysicalCommitService,PrimaryStrategyReport,ProposalMerger,RectilinearDecomposer,RectilinearRepairBuilder,SafeResidualResolver,SemanticObject,Strategy,TriangleSafetyAnalyzer,TriangleStatus,dmd_created_properties)

RECT=((0,0),(256,0),(256,256),(0,256));L=((0,0),(256,0),(256,96),(96,96),(96,256),(0,256));U=((0,0),(256,0),(256,256),(176,256),(176,80),(80,80),(80,256),(0,256))
def context(region,points,properties=None,valid=True,brushes=6,provenance="AUTHORED"):
    complexity=GeometryComplexityAnalyzer().analyze(points);return CoprocessorContext(region,"ROOM",tuple(points),0,160,16,16,16,provenance,complexity,PrimaryStrategyReport(valid,brushes,("FLOOR","CEILING","WALLS"),() if valid else ("JOINT_2_3",),(),() if valid else ()),properties or {})

def test_complexity_uses_topology_not_only_area():
    analyzer=GeometryComplexityAnalyzer();simple=analyzer.analyze(RECT);complex_value=analyzer.analyze(U)
    assert simple.classification is ComplexityClass.SIMPLE and complex_value.concave_vertices==2 and complex_value.classification in {ComplexityClass.MODERATE,ComplexityClass.COMPLEX}

def test_risk_preserves_authored_diagonal_and_only_flags_explicit_cleanup_bevel():
    points=((0,0),(128,0),(160,32),(128,128),(0,128));authored=GeometryRiskAnalyzer().analyze(points,"AUTHORED");cleanup=GeometryRiskAnalyzer().analyze(points,"CLEANUP_CANDIDATE")
    assert any(item.category.value in {"BEVEL","DIAGONAL"} for item in authored) and not any(item.cleanup_candidate for item in authored) and any(item.cleanup_candidate for item in cleanup)

def test_triangle_safety_keeps_valid_triangle_and_rejects_sliver():
    analyzer=TriangleSafetyAnalyzer();assert analyzer.analyze(((0,0),(256,0),(128,192))).status is TriangleStatus.SAFE
    assert analyzer.analyze(((0,0),(256,0),(.001,.00001))).status in {TriangleStatus.REPAIRABLE,TriangleStatus.UNSAFE}

def test_rectilinear_decomposition_exactly_covers_l_and_u_without_y_mirror():
    service=RectilinearDecomposer()
    for points in (L,U):
        parts=service.decompose(points);assert parts and abs(sum(abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(part,part[1:]+part[:1]))/2) for part in parts)-abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(points,points[1:]+points[:1]))/2))<1e-6
        assert min(y for part in parts for _,y in part)==min(y for _,y in points) and max(y for part in parts for _,y in part)==max(y for _,y in points)

def test_fidelity_exact_candidate_reports_zero_loss():
    value=FidelityAnalyzer().analyze(L,L);assert value.area_ratio==1 and value.symmetric_difference==0 and value.max_boundary_deviation==0 and value.modified_vertices==0

def test_curve_without_metadata_requests_capability_instead_of_guessing():
    result=BrushCoprocessor().process(context("curve",RECT,{"curve_segments":8}),CoprocessorMode.REPAIR)
    assert result.status is CoprocessorStatus.NEEDS_HELP and result.capability_requests[0].type is CapabilityType.NEED_CURVE_METADATA and result.strategy_selected is Strategy.DMD_NATIVE

def test_audit_never_replaces_valid_native_strategy():
    result=BrushCoprocessor().process(context("simple",RECT),CoprocessorMode.AUDIT);assert result.strategy_selected is Strategy.DMD_NATIVE and result.fidelity.area_ratio==1 and result.preserved_components

def test_scheduler_serial_parallel_are_deterministic_and_ordered():
    contexts=(context("z",U),context("a",RECT),context("m",L));scheduler=CoprocessorScheduler();serial=scheduler.run(contexts,workers=1);parallel=scheduler.run(contexts,workers=3)
    def stable(result):value=result.as_dict();value.pop("processing_time");return value
    assert [item.region_id for item in serial]==["a","m","z"] and [stable(item) for item in serial]==[stable(item) for item in parallel]

def test_capability_matrix_collects_success_and_gaps():
    results=(BrushCoprocessor().process(context("simple",RECT)),BrushCoprocessor().process(context("curve",RECT,{"curve_segments":4})));matrix=CapabilityMatrix.summarize(results)
    assert matrix["techniques"]["RectilinearDecomposer"]["attempts"]==2 and matrix["capability_requests"]["NEED_CURVE_METADATA"]==1

def test_physical_proposal_persists_audit_without_mutating_authoring_geometry():
    project=DMDProject.new("M14.15");project.add_deck(Deck("deck_1","Deck 1",1,0));props=dmd_created_properties();props.update({"semantic_resolved":True,"geometry_closed":True,"extrusion_configured":True});obj=SemanticObject("semantic:m14-15","L Room","ROOM","deck_1",footprint=L,base_z=0,height=160,thickness=16,construction="HOLLOW",properties=props);project.semantic_world.objects.append(obj);before=copy.deepcopy(obj.footprint);proposal=PhysicalCommitService().propose(project,(obj.id,));audit=proposal.units[0].physical_object.properties["m14_15_coprocessor"]
    assert proposal.can_commit and audit["mode"]=="AUDIT" and audit["selected_strategy"]=="DMD_NATIVE" and audit["source_geometry_mutated"] is False and obj.footprint==before

def test_rectilinear_repair_builds_shared_floor_ceiling_decomposition_and_segmented_walls():
    brushes,roles=RectilinearRepairBuilder().build(L,32,192,16,"HOLLOW","textures/common/caulk");floors=[brush for brush,role in zip(brushes,roles) if role=="FLOOR"];ceilings=[brush for brush,role in zip(brushes,roles) if role=="CEILING"]
    assert len(floors)==len(ceilings)==len(RectilinearDecomposer().decompose(L)) and len([role for role in roles if role.startswith("WALL_")])==len(L)

def test_repair_mode_uses_exact_rectilinear_fallback_after_native_failure(monkeypatch):
    project=DMDProject.new("Repair");project.add_deck(Deck("deck_1","Deck 1",1,0));project.extensions["m14_15_coprocessor_mode"]="REPAIR";props=dmd_created_properties();props.update({"semantic_resolved":True,"geometry_closed":True,"extrusion_configured":True});obj=SemanticObject("semantic:repair","L Room","ROOM","deck_1",footprint=L,base_z=0,height=160,thickness=16,construction="HOLLOW",properties=props);project.semantic_world.objects.append(obj);service=PhysicalCommitService();monkeypatch.setattr(service,"_generate",lambda value:(_ for _ in ()).throw(ValueError("PRIMARY_TEST_FAILURE")));unit=service._propose_unit(project,obj,False)
    assert unit.physical_object and unit.physical_object.properties["generator"]=="M14.15_COPROCESSOR_REPAIR" and unit.physical_object.properties["m14_15_coprocessor"]["source_geometry_mutated"] is False

def test_repair_mode_handles_real_narrow_rectilinear_native_failure():
    narrow=((0,0),(320,0),(320,160),(32,160),(32,320),(0,320));project=DMDProject.new("Repair EV");project.add_deck(Deck("deck_1","Deck 1",1,0));project.extensions.update({"semantic_spatial_resolved_runtime":True,"m14_15_coprocessor_mode":"REPAIR"});props=dmd_created_properties();props.update({"semantic_resolved":True,"geometry_closed":True,"extrusion_configured":True});obj=SemanticObject("semantic:repair-ev","Narrow L","ROOM","deck_1",footprint=narrow,base_z=0,height=192,thickness=16,construction="HOLLOW",properties=props);project.semantic_world.objects.append(obj);proposal=PhysicalCommitService().propose(project,(obj.id,));physical=proposal.units[0].physical_object
    assert proposal.can_commit and physical.properties["generator"]=="M14.15_COPROCESSOR_REPAIR" and "zero-length edge" in physical.properties["m14_15_coprocessor"]["native_failure"]

def test_concave_export_places_flood_entity_inside_largest_convex_region(tmp_path):
    project=DMDProject.new("Concave Entity");project.add_deck(Deck("deck_1","Deck 1",1,0));project.extensions["semantic_spatial_resolved_runtime"]=True;props=dmd_created_properties();props.update({"semantic_resolved":True,"geometry_closed":True,"extrusion_configured":True});obj=SemanticObject("semantic:entity","L Room","ROOM","deck_1",footprint=L,base_z=0,height=160,thickness=16,construction="HOLLOW",properties=props);project.semantic_world.objects.append(obj);service=PhysicalCommitService();proposal=service.propose(project,(obj.id,));service.commit(project,proposal);path=Doom3MapExporter().export_project(project.as_map_project(),tmp_path/"concave.map",include_light=False);content=path.read_text()
    assert '"origin" "152 48 1"' in content

def test_long_wall_budget_uses_explicit_engine_feedback_not_prototype_span():
    analyzer=LongWallAnalyzer();unsplit=analyzer.analyze(RECT,estimated_brushes=4);split=analyzer.analyze(RECT,estimated_brushes=4,max_edge_span=100)
    assert unsplit.segment_span is None and unsplit.recommended_segments==4 and split.recommended_segments==12

def test_residual_resolver_never_uses_unsafe_fan_triangulation():
    accepted,requests=SafeResidualResolver().resolve((((0,0),(128,0),(64,64)),((0,0),(256,0),(.001,.00001))),"region")
    assert len(accepted)==1 and requests and requests[0].type is CapabilityType.NEED_SAFE_TRIANGULATION

def test_proposal_merge_is_exact_deterministic_and_preserves_owner():
    candidate=BrushCandidate(RECT,0,16,"FLOOR","semantic:room","region","AUTHORED","FLOOR",Strategy.COPROCESSOR_FALLBACK)
    merged=ProposalMerger.merge((candidate,candidate));assert merged==(candidate,) and merged[0].semantic_owner=="semantic:room"
