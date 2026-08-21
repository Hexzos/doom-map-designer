"""D5.1 review and Door authoring consolidation without production integration."""

from __future__ import annotations

import argparse
from copy import deepcopy
from collections import Counter
import json
from math import isfinite
from pathlib import Path

from dmd.tools.doom3_profile_synthesis import validate_profile


CHANGE_TYPES={"CONFIRMED","REFINED","UPGRADED","DOWNGRADED","RECLASSIFIED","REMOVED","NEW_D5_1_RECOMMENDATION"}
DIMENSION_CLASSES={"AUTHORING_RECOMMENDATION","ENGINE_REQUIREMENT","GAMEPLAY_REQUIREMENT","MEASURED_CONVENTION","EXPERIMENTAL_GUIDANCE","FUTURE_DMD_REQUIREMENT"}


def door_preset(identifier,width,height,intended,confidence,status="EXPERIMENTAL"):
    item={"id":identifier,"clear_width":width,"clear_height":height,"authority":"DMD_RECOMMENDATION","confidence":confidence,
          "profile_status":status,"intended_use":intended,"dimension_class":"AUTHORING_RECOMMENDATION","gameplay_minimum":False,
          "provenance":{"D4":"measured Door geometry/opening families 64/96/128","D4_1":"clear-opening standards insufficient; authoring context only","D5_1":"explicit conservative override"}}
    validate_door_preset(item);return item


def validate_door_preset(item):
    if item.get("dimension_class")!="AUTHORING_RECOMMENDATION" or item.get("gameplay_minimum") is not False:raise ValueError("Door preset cannot be a gameplay limit")
    if item.get("authority")!="DMD_RECOMMENDATION":raise ValueError("invalid Door authority")
    for field in ("clear_width","clear_height"):
        value=item.get(field)
        if isinstance(value,(int,float)) and (not isfinite(value) or value<=0):raise ValueError("Door dimensions must be positive and finite")
        if isinstance(value,dict) and (value.get("minimum",0)<=0 or value.get("recommended_start",0)<=0):raise ValueError("Door range must be positive")


def validate_reviewed_profile(profile):
    validate_profile(profile)
    if profile["metadata"]["profile_version"]!="1.1.0" or profile["metadata"]["schema_version"]!="1.0.0":raise ValueError("invalid profile/schema version")
    if profile["metadata"]["production_integration"] is not False:raise ValueError("production integration prohibited")
    for item in profile["recommendations"]:
        if item.get("dimension_class") not in DIMENSION_CLASSES:raise ValueError("missing dimension class")
    for item in profile["door_authoring_profile"]["presets"]:validate_door_preset(item)
    if profile["door_authoring_profile"]["gameplay_clearance_status"]!="INSUFFICIENT_EVIDENCE":raise ValueError("gameplay clearance must remain insufficient")
    if profile["hollow_profile"]["production_integration"] is not False:raise ValueError("Hollow profile must remain non-production")


def change(identifier,old,new,kind,reason,old_conf,new_conf,d4,d41,external=None):
    if kind not in CHANGE_TYPES:raise ValueError("invalid change type")
    return {"recommendation_id":identifier,"D5_value":old,"D5_1_value":new,"change_type":kind,"reason":reason,"D4_evidence":d4,"D4_1_evidence":d41,
            "external_authoring_evidence":external,"old_confidence":old_conf,"new_confidence":new_conf}


def run_d51(d5_profile:Path,d4:Path,d41:Path,output:Path,reviewed_profile_path:Path,report_path:Path):
    output.mkdir(parents=True,exist_ok=True);reviewed_profile_path.parent.mkdir(parents=True,exist_ok=True);report_path.parent.mkdir(parents=True,exist_ok=True)
    original=json.loads(d5_profile.read_text(encoding="utf-8"));profile=deepcopy(original)
    corridor=json.loads((d4/"corridor_statistics.json").read_text(encoding="utf-8"));grid=json.loads((d4/"grid_conventions.json").read_text(encoding="utf-8"));issues=json.loads((d41/"possible_d4_issues.json").read_text(encoding="utf-8"))
    by_id={item["id"]:item for item in profile["recommendations"]};changes=[]
    dimension_class={
      "GRID_SNAP_DISCIPLINE":"AUTHORING_RECOMMENDATION","STRUCTURAL_GRID":"AUTHORING_RECOMMENDATION","DETAIL_GRID_GUIDANCE":"EXPERIMENTAL_GUIDANCE",
      "CONVEX_PHYSICAL_BRUSHES":"ENGINE_REQUIREMENT","CONTROLLED_HOLLOW_SHELL":"AUTHORING_RECOMMENDATION","OPAQUE_BRUSH_SEALING":"ENGINE_REQUIREMENT",
      "MICRO_GAP_DIAGNOSTICS":"FUTURE_DMD_REQUIREMENT","WALL_THICKNESS":"AUTHORING_RECOMMENDATION","FLOOR_THICKNESS":"AUTHORING_RECOMMENDATION","CEILING_THICKNESS":"AUTHORING_RECOMMENDATION",
      "PATCH_CONTROL_GRID":"AUTHORING_RECOMMENDATION","HYBRID_CURVED_ARCHITECTURE":"FUTURE_DMD_REQUIREMENT","ROOM_CLEAR_HEIGHT_FAMILIES":"AUTHORING_RECOMMENDATION",
      "CORRIDOR_CLEAR_WIDTH_FAMILIES":"AUTHORING_RECOMMENDATION","CORRIDOR_CLEAR_HEIGHT_FAMILIES":"AUTHORING_RECOMMENDATION","DOOR_CLEAR_OPENING":"MEASURED_CONVENTION",
      "STEP_STAIR_PROFILE":"EXPERIMENTAL_GUIDANCE","GAMEPLAY_CLEARANCE":"GAMEPLAY_REQUIREMENT","STACKED_ARCHITECTURE_REQUIREMENTS":"FUTURE_DMD_REQUIREMENT","SVG_HOLLOW_PIPELINE":"FUTURE_DMD_REQUIREMENT"}
    for item in profile["recommendations"]:item["dimension_class"]=dimension_class[item["id"]]
    refinements={
      "STRUCTURAL_GRID":({"recommended_grid":{"general_resolution":8,"coarse_modular":16},"allowed_grid":[64,32,16,8,4,2,1,.5,.25,.125],"diagnostic_states":["NORMAL","FINE","VERY_FINE","MICRO_GEOMETRY_RISK","OFF_GRID_REVIEW"],"warning_policy":"context-sensitive; no invented fixed thresholds"},"REFINED","8 is general structural resolution; 16 is coarser modular resolution. Neither is an engine requirement.","HIGH"),
      "CONTROLLED_HOLLOW_SHELL":("CLEAN_TOUCHING_CONVEX_LOW_FRAGMENTATION_SHELL","REFINED","Clarifies predictable non-overlapping corner policy and low fragmentation.","HIGH"),
      "MICRO_GAP_DIAGNOSTICS":({"required":True,"states":["NORMAL","FINE","VERY_FINE","MICRO_GEOMETRY_RISK","OFF_GRID_REVIEW"],"thresholds":"UNRESOLVED_PROFILE_POLICY"},"REFINED","Removes unsupported production severity/threshold behavior.","HIGH"),
      "WALL_THICKNESS":({"recommended_range":[8,16,32],"default":None},"DOWNGRADED","Recurrence supports a family but not a universal preferred 8-DU wall.","MEDIUM"),
      "FLOOR_THICKNESS":({"recommended_range":[8,16,32],"default":None},"DOWNGRADED","Grid and floor thickness remain independent.","MEDIUM"),
      "CEILING_THICKNESS":({"recommended_range":[8,16,32],"default":None},"DOWNGRADED","Grid and ceiling thickness remain independent.","MEDIUM"),
      "PATCH_CONTROL_GRID":({"default_start":[3,3],"advanced_valid":[[9,3],[5,3],[3,5],[5,7]],"universal_requirement":False,"render_subdivision_separate":True,"editor_grid_separate":True},"REFINED","Makes default/start distinct from a universal requirement.","HIGH"),
      "ROOM_CLEAR_HEIGHT_FAMILIES":({"authoring_presets":[160,128,192,256,144],"canonical_requirement":False},"REFINED","Explicitly reclassifies measured families as DMD authoring presets.","MEDIUM"),
      "CORRIDOR_CLEAR_WIDTH_FAMILIES":({"measured_width_modes":[128,64,96,144],"questionable_special_case":[32],"use_cooccurrence_profiles":True},"REFINED","Prevents arbitrary Cartesian combinations.","MEDIUM"),
      "CORRIDOR_CLEAR_HEIGHT_FAMILIES":({"measured_height_modes":[192,256,160,128,168],"use_cooccurrence_profiles":True},"REFINED","Requires measured width-height pairs.","MEDIUM"),
      "DOOR_CLEAR_OPENING":(None,"RECLASSIFIED","Stable gameplay/opening preset remains blocked; separate authoring presets are introduced.","INSUFFICIENT"),
      "STACKED_ARCHITECTURE_REQUIREMENTS":({"different_xy_footprints":True,"nested_spanning_regions":True,"local_stacks":True,"observed_8_du_gap_interpretation":"SLAB_OR_GAP_AMBIGUOUS","maximum_depth_limit":None,"doom3_deck_semantics":False},"REFINED","Preserves 8-DU slab caveat and removes any limit interpretation.","MEDIUM"),
      "SVG_HOLLOW_PIPELINE":(["SVG_BOUNDARY","SCALE_NORMALIZATION","BOUNDARY_INTERPRETATION","ADAPTIVE_GRID_AWARE_SHELL","CONVEX_DECOMPOSITION","STRUCTURAL_VALIDATION","LEAK_SAFE_MAP"],"REFINED","Strengthens adaptive orthogonal/curved contract without production behavior.","HIGH")}
    confirmed={"GRID_SNAP_DISCIPLINE","DETAIL_GRID_GUIDANCE","CONVEX_PHYSICAL_BRUSHES","OPAQUE_BRUSH_SEALING","HYBRID_CURVED_ARCHITECTURE","STEP_STAIR_PROFILE","GAMEPLAY_CLEARANCE"}
    for item in profile["recommendations"]:
        old=deepcopy(item["value"]);old_conf=item["confidence"]
        if item["id"] in refinements:
            new,kind,reason,new_conf=refinements[item["id"]];item["value"]=new;item["confidence"]=new_conf
        else:kind="CONFIRMED";reason="D5 classification remains consistent with D4.1 and input overrides.";new_conf=old_conf
        changes.append(change(item["id"],old,item["value"],kind,reason,old_conf,new_conf,item["evidence"].get("d4"),item["evidence"].get("d4_1")))
    pairs=corridor["width_height_relationship"]
    profile["corridor_authoring_profiles"]=[{"clear_width":item["clear_width"],"clear_height":item["clear_height"],"frequency":item["frequency"],"map_count":item["map_count"],"authority":"ORIGINAL_GAME_MEASURED"} for item in pairs if item["clear_width"]>32][:10]
    doors=[door_preset("COMPACT",64,96,"technical / narrow / compact human-scale opening","MEDIUM"),door_preset("STANDARD",96,128,"general-purpose DMD Doom 3 authoring baseline","MEDIUM","AUTHORING_BASELINE"),door_preset("WIDE",128,128,"comfortable circulation / wider industrial opening","MEDIUM"),door_preset("LARGE",{"minimum":128,"recommended_start":128},{"minimum":160,"recommended_start":160},"large industrial architectural opening","LOW","EXPERIMENTAL_RANGE")]
    door_profile={"profile_status":"EXPERIMENTAL_AUTHORING_PROFILE","authority":"DMD_RECOMMENDATION","presets":doors,
      "clear_opening_semantics":{"distinct_from":["DoorLeaf","DoorFrame","DoorTrack","DoorModel","DoorMover"],"fields":["clear_width","clear_height","wall_depth","frame_reservation","threshold","header"]},
      "architectural_reservation":{"status":"FUTURE_DMD_REQUIREMENT","universal_dimension":None},"grid_relationship":{"opening":"STRUCTURAL_GRID_PREFERRED","frame":"STRUCTURAL_OR_DETAIL","model_alignment":"FINE_WHEN_NEEDED","engine_limit":False},
      "svg_relationship":{"status":"FUTURE_DMD_REQUIREMENT","semantic_line_means":"opening position on host boundary","line_thickness_is_height":False,"host_required":True},
      "z_resolution":{"status":"FUTURE_DMD_REQUIREMENT","bottom":"host_floor_z + threshold_offset","top":"door_bottom_z + clear_height"},
      "hollow_relationship":{"status":"FUTURE_DMD_REQUIREMENT","method":"topology-aware shell generation","blind_csg_subtraction":False},
      "visportal_relationship":{"status":"FUTURE_DMD_REQUIREMENT","optional_assistance":True,"automatic_creation":False},
      "gameplay_clearance_status":"INSUFFICIENT_EVIDENCE","gameplay_minimum_claimed":False,"future_study":"DOOM_3_COLLISION_AAS_CLEARANCE_STUDY",
      "provenance":{"D4":"64/96/128 measured Door-related families; only 33 openings resolved","D4_1":"broad clear-opening standards insufficient","D5_1":"explicit authoring-profile override"}}
    profile["door_authoring_profile"]=door_profile
    for door in doors:changes.append(change(f"DOOR_{door['id']}",None,{"clear_width":door["clear_width"],"clear_height":door["clear_height"]},"NEW_D5_1_RECOMMENDATION","Conservative authoring preset; never gameplay clearance.",None,door["confidence"],"door_statistics.json","F4",door["provenance"]))
    profile["hollow_profile"]={"profile_status":"REVIEWED_NON_PRODUCTION","production_integration":False,"physical_brush_convexity":"REQUIRED","concave_source_policy":"CONVEX_DECOMPOSITION",
      "wall_thickness_independent":True,"floor_thickness_independent":True,"ceiling_thickness_independent":True,"editor_grid_independent":True,"svg_tolerance_independent":True,"curve_resolution_independent":True,"patch_subdivision_independent":True,
      "corner_policy":"CLEAN_TOUCHING_BOUNDARIES; MINIMIZE_UNNECESSARY_OVERLAP","sealing_policy":"OPAQUE_STRUCTURAL_BRUSH_SHELL","snap_policy":"ADAPTIVE_FUTURE_REQUIREMENT",
      "orthogonal_policy":"strong structural-grid compatibility","curved_policy":"grid-aware anchors; preserve evaluated curve precision","patch_relationship":"STRUCTURAL_BRUSH_PROXY + VISUAL_PATCH","micro_gap_diagnostics":"FUTURE_DMD_REQUIREMENT"}
    profile["grid_profile"]={"profile_status":"REVIEWED_NON_PRODUCTION","structural_alignment":{"8_du":grid["campaign_semantic_filter"]["STRUCTURAL"]["x"]["8"]["percentage"],"16_du":grid["campaign_semantic_filter"]["STRUCTURAL"]["x"]["16"]["percentage"]},
      "structural":{"recommended_grid":{"general_resolution":8,"coarse_modular":16},"allowed_grid":[64,32,16,8,4,2,1,.5,.25,.125]},"universal_grid":False,"grid_equals_thickness":False,"task_hierarchy":"FLEXIBLE_AUTHORING_CATEGORIES","warning_states":["NORMAL","FINE","VERY_FINE","MICRO_GEOMETRY_RISK","OFF_GRID_REVIEW"]}
    profile["future_requirements"]={"svg_hollow":"adaptive grid-aware topology-safe shell generation","door_semantics":"host-boundary opening intent distinct from leaf/frame/model","door_z_resolution":"derive from host floor and semantic height","visportal_assistance":"optional; never automatic by D5.1",
      "vertical_architecture":"different footprints, local/nested/spanning stacks; no observed-depth limit","native_project":"SVG source → future .dmd editable project → .map interchange",
      "decorator_families":["UAC_INDUSTRIAL","MARS_EXTERIOR","ANCIENT_MARTIAN","HELL","ORGANIC","CAVERN","PIPES","PANELS","PLATFORMS","STAIRS","ROCKS","ARCHITECTURAL_MODULES"],
      "destroyed_decoration":["FAKE_HOLES","BROKEN_PANELS","BROKEN_PIPES","BROKEN_ROCKS","DAMAGED_TRIMS","DEBRIS","DAMAGED_INDUSTRIAL","DAMAGED_MARTIAN","DAMAGED_HELL_ORGANIC"],
      "damage_safety":{"VISUAL_DAMAGE":"sealing intact by default","STRUCTURAL_DAMAGE":"requires navigation/sealing validation"},"irregular_surfaces":["MARS_TERRAIN","HELL_TERRAIN","CAVERNS","ANCIENT_MARTIAN","UNEVEN_FLOORS","BOSS_ARENAS","SKY_SEALING_SHELLS"]}
    profile["metadata"].update(profile_version="1.1.0",schema_version="1.0.0",review_stage="D5.1",production_integration=False,historical_profile=str(d5_profile))
    profile["safety"].update(production_doors_implemented=False,visportals_implemented=False,current_svg_extrusion_modified=False,map_format_modified=False,deck_system_implemented=False,gui_implemented=False,dmd_project_format_implemented=False,decorator_implemented=False)
    validate_reviewed_profile(profile);reviewed_profile_path.write_text(json.dumps(profile,indent=2),encoding="utf-8");(output/"reviewed_profile.json").write_text(json.dumps(profile,indent=2),encoding="utf-8")
    (output/"profile_changes.json").write_text(json.dumps(changes,indent=2),encoding="utf-8");(output/"door_authoring_profile.json").write_text(json.dumps(door_profile,indent=2),encoding="utf-8");(output/"hollow_profile_review.json").write_text(json.dumps(profile["hollow_profile"],indent=2),encoding="utf-8");(output/"grid_profile_review.json").write_text(json.dumps(profile["grid_profile"],indent=2),encoding="utf-8")
    unresolved=[{"category":"DOOR_GAMEPLAY_CLEARANCE","status":"INSUFFICIENT_EVIDENCE"},{"category":"STEP_STAIR","status":"REQUIRES_REVIEW","issue":"I1"},{"category":"STACK_8_DU_GAP","status":"USE_WITH_CAUTION","issue":"I2"},{"category":"GRID_WARNING_THRESHOLDS","status":"UNRESOLVED_PROFILE_POLICY"}]
    research=[{"study":"DOOM_3_COLLISION_AAS_CLEARANCE_STUDY","required":True,"sources":["GPL player physics","collision bounds","monster bounds","AAS settings","step logic","door interaction","SDK"]},{"study":"STEP_STAIR_CANONICAL_AND_ADJACENCY_STUDY","required":True}]
    (output/"unresolved_evidence.json").write_text(json.dumps(unresolved,indent=2),encoding="utf-8");(output/"future_research.json").write_text(json.dumps(research,indent=2),encoding="utf-8")
    counts=Counter(item["change_type"] for item in changes);summary={"d5_profile_reviewed":True,"d4_1_integrated":True,"profile_version":"1.1.0","schema_version":"1.0.0","recommendations_reviewed":20,"change_counts":dict(counts),"new_d5_1_recommendations":4,"door_authoring_profile_generated":True,"hollow_profile_consolidated":True,"grid_profile_consolidated":True,"ready_for_later_production_profile_integration":True,"remaining_blockers":["Door gameplay clearance","Step/Stair canonical dimensions","production implementation is a separate milestone"],"production_systems_modified":False}
    (output/"d5_1_summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    report=f'''# Doom 3 Dimensional Profile — D5.1 Review\n\nProfile 1.1.0, schema 1.0.0. The schema version is introduced because D5 had no explicit version fields; D5.1 adds dimension classes, Door authoring semantics, reviewed Hollow/Grid sections, and future-requirement fields. The historical D5 profile remains unchanged.\n\n## D5 audit\n\nAll 20 D5 recommendations were reviewed: {dict(counts)}. Thickness values were downgraded from a preferred default to independent 8/16/32 recommended ranges. Corridor profiles now preserve measured width-height co-occurrence.\n\n## Grid\n\n8 DU is the general structural authoring resolution; 16 DU is a coarser modular resolution. Both are recommendations, not engine requirements. Allowed precision remains broader, warning states are semantic, and unsupported numeric thresholds are not invented. Grid is independent from thickness.\n\n## Hollow\n\nFuture shells require convex pieces, clean touching boundaries, minimized overlap/fragmentation, opaque brush sealing, adaptive snapping, and independent wall/floor/ceiling thickness. Orthogonal geometry favors strong grid compatibility; curved evaluated points retain necessary precision. No production code changed.\n\n## Rooms and Corridors\n\nRoom values remain DMD authoring presets derived primarily from original-game distributions. Corridor choices use measured co-occurring width-height pairs and exclude 32 DU from stable baseline use.\n\n## Door authoring profile\n\n| Profile | Clear width | Clear height | Authority | Confidence | Intended use | Gameplay minimum? |\n|---|---:|---:|---|---|---|---|\n| COMPACT | 64 | 96 | DMD_RECOMMENDATION | MEDIUM/EXPERIMENTAL | technical or compact opening | NO |\n| STANDARD | 96 | 128 | DMD_RECOMMENDATION | MEDIUM | general authoring baseline | NO |\n| WIDE | 128 | 128 | DMD_RECOMMENDATION | MEDIUM/EXPERIMENTAL | wider industrial circulation | NO |\n| LARGE | 128+ | 160+ | DMD_RECOMMENDATION | LOW/EXPERIMENTAL RANGE | large industrial architecture | NO |\n\nDoorOpening remains distinct from DoorLeaf, DoorFrame, DoorTrack, DoorModel, and DoorMover. Architectural reservation has no universal dimension. SVG lines locate host-boundary intent; Z derives from the host floor and semantic height. Topology-aware shell generation is preferred to blind CSG subtraction. Visportal assistance is optional future work. Gameplay clearance remains insufficient.\n\n## Steps, patches, and vertical architecture\n\nStep/Stair presets remain blocked. Patch 3x3 is a default starting control grid, never a universal limit or sealing surface. Stacked architecture remains contextual; an 8-DU relationship may be slab thickness, and observed depth is not a Deck limit.\n\n## Future systems\n\nThe profile records requirements for SVG/Hollow, Door semantics and Z, optional visportals, vertical architecture, decorators, damaged decoration, and terrain. None are implemented here.\n'''
    report_path.write_text(report,encoding="utf-8");return summary


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--d5-profile",type=Path,required=True);parser.add_argument("--d4-analysis",type=Path,required=True);parser.add_argument("--d4-1-analysis",type=Path,required=True);parser.add_argument("--output",type=Path,required=True);parser.add_argument("--reviewed-profile",type=Path,required=True);parser.add_argument("--report",type=Path,required=True)
    args=parser.parse_args(argv);print(json.dumps(run_d51(args.d5_profile.resolve(),args.d4_analysis.resolve(),args.d4_1_analysis.resolve(),args.output.resolve(),args.reviewed_profile.resolve(),args.report.resolve()),indent=2))


if __name__=="__main__":main()
