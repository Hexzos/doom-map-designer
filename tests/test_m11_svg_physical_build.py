from pathlib import Path
import copy,hashlib,sys
import pytest
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"src"))
from dmd.core.level import Level
from dmd.core.physical_build import *
from dmd.importers.svg_production_importer import SvgProductionImporter

BETA=ROOT/"tests"/"fixtures"/"legacy"/"svg"/"dmd_beta_reference.svg"
QUICK=ROOT/"tests"/"fixtures"/"legacy"/"svg"/"dmd_svg_quickstart.svg"
REFERENCE=ROOT/"tests"/"fixtures"/"legacy"/"svg"/"dmd_svg_reference.svg"

def analyze(path=BETA,overrides=None):
    importer=SvgProductionImporter();svg=importer.analyze(path);return importer,svg,SvgPhysicalBuildPipeline(importer).analyze(svg,overrides)

def test_room_and_corridor_auto_resolve_hollow():
    _,_,plan=analyze();modes={v.resolved.semantic_type:v.resolved.construction_mode for v in plan.objects}
    assert modes[SvgSemanticType.ROOM] is ConstructionMode.HOLLOW
    assert modes[SvgSemanticType.CORRIDOR] is ConstructionMode.HOLLOW

def test_explicit_hollow_and_solid_metadata_with_provenance():
    _,_,plan=analyze();by_name={v.resolved.display_name:v for v in plan.objects}
    assert by_name["Beta Room B"].resolved.provenance is ConstructionProvenance.METADATA
    solid=by_name["Beta Structural Solid"]
    assert solid.resolved.construction_mode is ConstructionMode.SOLID
    assert solid.physical_operation=="EXISTING_SOLID_EXTRUSION" and solid.brush_count==1

def test_fill_stroke_and_stroke_width_do_not_control_construction_or_thickness():
    _,svg,plan=analyze();room=next(v for v in plan.objects if v.resolved.display_name=="Beta Room A")
    assert room.resolved.construction_mode is ConstructionMode.HOLLOW
    assert room.resolved.structural_thickness==16

def test_user_override_has_highest_construction_precedence():
    importer=SvgProductionImporter();svg=importer.analyze(BETA);key=next(i.stable_id for i in svg.interpretations if i.display_name=="Beta Room B")
    plan=SvgPhysicalBuildPipeline(importer).analyze(svg,{key:ConstructionOverride(ConstructionMode.SOLID)})
    assert plan.status is PhysicalBuildStatus.BLOCKED
    assert "PHYSICAL_CONSTRUCTION_UNSUPPORTED" in {d.code for d in plan.blocking_issues}

def test_invalid_metadata_warns_and_safely_falls_back():
    importer=SvgProductionImporter();svg=importer.analyze(QUICK)
    item=next(i for i in svg.interpretations if i.semantic_type is SvgSemanticType.ROOM);item.region.metadata["data-dmd-construction"]="liquid"
    plan=SvgPhysicalBuildPipeline(importer).analyze(svg)
    target=next(v for v in plan.objects if v.resolved.source_stable_id==item.stable_id)
    assert target.resolved.construction_mode is ConstructionMode.HOLLOW
    assert "CONSTRUCTION_INVALID_METADATA" in {d.code for d in target.diagnostics}

def test_custom_height_thickness_deck_and_extents_reused():
    _,_,plan=analyze();room=next(v for v in plan.objects if v.resolved.display_name=="Beta Room B")
    assert (room.resolved.clear_height,room.resolved.structural_thickness,room.resolved.deck_id)==(192,16,"deck_1")
    assert room.max_z-room.resolved.base_z==208

def test_analysis_and_physical_planning_do_not_mutate_level():
    level=Level("target");before=copy.deepcopy(level);importer=SvgProductionImporter();svg=importer.analyze(BETA,level);SvgPhysicalBuildPipeline(importer).analyze(svg)
    assert level==before

def test_open_paths_and_invalid_geometry_never_reach_physical_commit():
    importer=SvgProductionImporter();svg=importer.analyze(ROOT/"tests"/"fixtures"/"m10_invalid.svg");plan=SvgPhysicalBuildPipeline(importer).analyze(svg)
    assert plan.status is PhysicalBuildStatus.BLOCKED

def test_real_svg_build_plan_reuses_hollow_solid_and_m9_openings():
    _,_,plan=analyze()
    assert plan.status is PhysicalBuildStatus.VALID
    assert sum(v.physical_operation=="EXISTING_HOLLOW" for v in plan.objects)==3
    assert len(plan.opening_plans)==2 and all(v.can_commit for v in plan.opening_plans)

def test_transactional_commit_builds_complete_project_and_openings():
    importer,_,plan=analyze();level=Level("target");result=SvgPhysicalBuildPipeline(importer).commit(plan,level)
    assert (len(level.rooms),len(level.corridors),len(level.solids),len(level.opening_records))==(2,1,1,2)
    assert result.brush_count==len(result.project.generate_brushes())>0
    assert all(room.openings for room in level.rooms)

def test_duplicate_physical_import_is_rejected_without_duplication():
    importer,_,plan=analyze();level=Level("target");pipeline=SvgPhysicalBuildPipeline(importer);pipeline.commit(plan,level)
    before=(len(level.rooms),len(level.corridors),len(level.solids),len(level.opening_records),len(level.generate_brushes()))
    with pytest.raises(ValueError,match="SVG_DUPLICATE_IMPORT"):pipeline.commit(plan,level)
    assert (len(level.rooms),len(level.corridors),len(level.solids),len(level.opening_records),len(level.generate_brushes()))==before

def test_build_is_deterministic_for_same_svg_and_settings():
    def signature():
        importer,_,plan=analyze();level=Level("target");result=SvgPhysicalBuildPipeline(importer).commit(plan,level)
        return [(b.material,[(p.a,p.b,p.c,p.d) for p in b.planes]) for b in result.project.generate_brushes()]
    assert signature()==signature()

def test_reference_multideck_irregular_and_curved_inputs_plan():
    _,svg,plan=analyze(REFERENCE)
    assert {p.proposed_target_deck for p in svg.deck_plans}>={"deck_1","deck_2","deck_3"}
    assert any(i.stable_id=="curved_room" for i in svg.interpretations)
    assert any(len(i.region.footprint.vertices)>4 for i in svg.interpretations if i.region.footprint)

def test_connector_reservations_and_runtime_movers_are_not_generated():
    importer,_,plan=analyze();level=Level("target");SvgPhysicalBuildPipeline(importer).commit(plan,level)
    assert level.connector_reservations==[] and level.connector_records==[]

def test_reports_and_final_map_are_generated_only_at_m11_3():
    for name in ("dmd_m11_construction_plans.json","dmd_m11_physical_build.json","dmd_m11_beta_reference.json","dmd_m11_beta_reference.map"):
        assert (ROOT/"tests"/"fixtures"/"legacy"/"generated"/name).exists()
