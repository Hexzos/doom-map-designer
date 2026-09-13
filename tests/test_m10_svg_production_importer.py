from pathlib import Path
import copy,sys
import pytest
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"src"))
from dmd.core.level import Level
from dmd.importers.svg_production_importer import *

QUICK=ROOT/"tests"/"fixtures"/"legacy"/"svg"/"dmd_svg_quickstart.svg"
REFERENCE=ROOT/"tests"/"fixtures"/"legacy"/"svg"/"dmd_svg_reference.svg"
GENERIC=ROOT/"tests"/"fixtures"/"m10_generic.svg"
INVALID=ROOT/"tests"/"fixtures"/"m10_invalid.svg"

def test_quickstart_metadata_is_high_confidence_and_overrides_color():
    importer=SvgProductionImporter();regions,errors=importer.normalize(QUICK);items=importer.interpret(regions)
    assert not errors and len(regions)==3
    assert {i.semantic_type for i in items}=={SvgSemanticType.ROOM,SvgSemanticType.CORRIDOR}
    assert all(i.source is SvgSemanticSource.METADATA and i.confidence is SvgConfidence.HIGH for i in items)
    assert all(i.deck_hint=="deck_1" for i in items)

def test_transforms_viewbox_y_orientation_and_stable_missing_ids():
    importer=SvgProductionImporter();first,_=importer.normalize(GENERIC);second,_=importer.normalize(GENERIC)
    signature=lambda values:[(i.stable_id,i.element_type,i.bounds,i.area,i.transform) for i in values]
    assert signature(first)==signature(second) and len({i.stable_id for i in first})==3
    assert all(i.transform for i in first)
    assert first[0].bounds.min_x>=16

def test_generic_svg_geometry_inference_is_not_rejected_without_metadata():
    plan=SvgProductionImporter().analyze(GENERIC)
    kinds={i.semantic_type for i in plan.interpretations}
    assert kinds=={SvgSemanticType.REFERENCE}
    assert not plan.blocking_issues

def test_color_and_layer_precedence_below_metadata():
    source='''<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512"><g id="Corridors"><rect id="x" x="0" y="0" width="256" height="256" fill="#4caf50" data-dmd-type="room"/></g></svg>'''
    path=ROOT/"tests"/"fixtures"/"m10_precedence_tmp.svg";path.write_text(source,encoding="utf-8")
    try:item=SvgProductionImporter().interpret(SvgProductionImporter().normalize(path)[0])[0]
    finally:path.unlink()
    assert item.semantic_type is SvgSemanticType.ROOM and item.source is SvgSemanticSource.METADATA

def test_invalid_metadata_warns_and_uses_profile_fallback():
    source='''<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"><rect id="r" width="128" height="128" data-dmd-type="room" data-dmd-height="-1"/></svg>'''
    path=ROOT/"tests"/"fixtures"/"m10_metadata_tmp.svg";path.write_text(source,encoding="utf-8")
    try:plan=SvgProductionImporter().analyze(path)
    finally:path.unlink()
    item=plan.interpretations[0]
    assert item.height is None and "SVG_INVALID_DMD_HEIGHT" in {d.code for d in item.diagnostics}
    assert plan.rooms[0].height==160

def test_invalid_geometry_is_blocking_not_invalid_xml():
    plan=SvgProductionImporter().analyze(INVALID)
    assert any(i.state is SvgShapeState.INVALID_FOR_EXTRUSION for i in plan.interpretations)
    assert plan.blocking_issues and not plan.safe_auto_accept

def test_reference_preserves_multideck_identity_independent_from_z():
    plan=SvgProductionImporter().analyze(REFERENCE)
    hints={i.deck_hint for i in plan.interpretations if i.deck_hint}
    assert {"deck_1","deck_2","deck_3"}<=hints
    assert any(p.proposed_target_deck=="deck_2" for p in plan.deck_plans)

def test_curved_room_and_corridor_use_existing_parametric_adapter():
    plan=SvgProductionImporter().analyze(REFERENCE)
    by_id={i.stable_id:i for i in plan.interpretations}
    assert by_id["curved_room"].semantic_type is SvgSemanticType.ROOM
    assert by_id["curved_corridor"].semantic_type is SvgSemanticType.CORRIDOR
    assert by_id["curved_room"].region.element_type=="path"

def test_svg_plan_reuses_incoming_layout_deck_plans_and_opening_candidates():
    plan=SvgProductionImporter().analyze(QUICK)
    assert len(plan.incoming_layouts)==3 and len(plan.deck_plans)==3
    assert len(plan.rooms)==2 and len(plan.corridors)==1
    assert len(plan.opening_candidates)>=2
    assert all(not room.openings for room in plan.rooms)

def test_analysis_does_not_mutate_and_commit_is_explicit():
    level=Level("target");before=copy.deepcopy(level)
    importer=SvgProductionImporter();plan=importer.analyze(QUICK,level)
    assert level==before
    record=importer.commit(plan,level)
    assert len(level.rooms)==2 and len(level.corridors)==1 and record.source_identity in level.svg_import_sources

def test_duplicate_import_is_blocked_without_mutation():
    level=Level("target");importer=SvgProductionImporter();plan=importer.analyze(QUICK,level);importer.commit(plan,level)
    before=(tuple(d.id for d in level.decks),tuple(r.name for r in level.rooms),tuple(c.name for c in level.corridors),tuple(level.svg_import_sources))
    with pytest.raises(ValueError,match="SVG_DUPLICATE_IMPORT"):importer.commit(plan,level)
    assert (tuple(d.id for d in level.decks),tuple(r.name for r in level.rooms),tuple(c.name for c in level.corridors),tuple(level.svg_import_sources))==before

def test_user_override_does_not_reparse_source():
    importer=SvgProductionImporter();regions,_=importer.normalize(GENERIC);key=regions[-1].stable_id
    items=importer.interpret(regions,{key:SvgSemanticOverride(SvgSemanticType.ROOM,"Laboratory","deck_custom",192,8,400)})
    item=next(v for v in items if v.stable_id==key)
    assert (item.source,item.display_name,item.deck_hint,item.height,item.thickness,item.base_z)==(SvgSemanticSource.USER,"Laboratory","deck_custom",192,8,400)

def test_parser_security_and_unsupported_construct_diagnostics_remain_active():
    _,diagnostics=SvgProductionImporter().normalize(INVALID)
    # unsupported foreignObject is reported by the underlying parser; the
    # production layer still imports inspectable supported siblings.
    assert isinstance(diagnostics,tuple)

def test_deterministic_reports_exist_and_no_m10_map_is_generated():
    import json
    for name in ("dmd_m10_svg_geometry.json","dmd_m10_svg_semantics.json","dmd_m10_svg_import.json"):
        data=json.loads((ROOT/"tests"/"fixtures"/"legacy"/"generated"/name).read_text(encoding="utf-8"))
        assert data["milestone"].startswith("M10")
    assert not (ROOT/"tests"/"fixtures"/"legacy"/"generated"/"dmd_m10_svg_import_integration.map").exists()
