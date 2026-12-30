"""D5 evidence-backed Doom 3 research profile synthesis (not runtime integration)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


CONFIDENCE={"HIGH","MEDIUM","LOW","INSUFFICIENT","REQUIRES_REVIEW"}
STATUS={"STABLE_RESEARCH_RECOMMENDATION","CONTEXTUAL_GUIDANCE","EXPERIMENTAL","INSUFFICIENT_EVIDENCE","FUTURE_REQUIREMENT"}


def recommendation(identifier,category,value,intended_use,confidence,status,evidence,notes=""):
    record={"id":identifier,"category":category,"value":value,"intended_use":intended_use,"confidence":confidence,"status":status,
            "evidence":evidence,"authority":"DMD_RECOMMENDATION","notes":notes}
    validate_recommendation(record);return record


def validate_recommendation(record):
    if record.get("confidence") not in CONFIDENCE:raise ValueError("invalid confidence")
    if record.get("status") not in STATUS:raise ValueError("invalid status")
    if record.get("authority")!="DMD_RECOMMENDATION":raise ValueError("invalid authority")
    if not record.get("evidence"):raise ValueError("recommendation requires evidence")
    if record["status"]=="INSUFFICIENT_EVIDENCE" and record.get("value") not in (None,[],{}):raise ValueError("insufficient categories cannot recommend a value")


def validate_profile(profile):
    if profile["metadata"].get("runtime_integrated") is not False:raise ValueError("D5 research profile must not be runtime integrated")
    if profile["safety"]["stable_door_opening_presets"]!=0 or profile["safety"]["stable_step_stair_presets"]!=0:raise ValueError("prohibited stable presets")
    for item in profile["recommendations"]:validate_recommendation(item)
    if any("deck" in item["id"].lower() for item in profile["recommendations"]):raise ValueError("Doom 3 Deck semantics prohibited")


def top_values(distribution,count=5):return [item["value"] for item in distribution.get("frequencies",[])[:count]]


def run_d5(d4:Path,d41:Path,profile_path:Path,output:Path,report_path:Path):
    output.mkdir(parents=True,exist_ok=True);profile_path.parent.mkdir(parents=True,exist_ok=True);report_path.parent.mkdir(parents=True,exist_ok=True)
    room=json.loads((d4/"room_statistics.json").read_text(encoding="utf-8"));corridor=json.loads((d4/"corridor_statistics.json").read_text(encoding="utf-8"));thickness=json.loads((d4/"structural_thickness.json").read_text(encoding="utf-8"));patch=json.loads((d4/"patch_statistics.json").read_text(encoding="utf-8"));stack=json.loads((d4/"stacked_architecture_statistics.json").read_text(encoding="utf-8"));d41_summary=json.loads((d41/"d4_1_summary.json").read_text(encoding="utf-8"));readiness=json.loads((d41/"d5_readiness.json").read_text(encoding="utf-8"))
    if not d41_summary.get("ready_for_d5") or d41_summary.get("possible_d4_issues",{}).get("HIGH",0):raise RuntimeError("D4.1 does not permit D5 synthesis")
    evidence_common={"original_game":"ORIGINAL_GAME_MEASURED","external":"COMMUNITY_DOCUMENTED_PRACTICE","d4":"analysis/doom3_dimensions/d4","d4_1":"analysis/doom3_dimensions/d4_1"}
    recs=[
      recommendation("GRID_SNAP_DISCIPLINE","GRID",True,"All generated architectural primitives","HIGH","STABLE_RESEARCH_RECOMMENDATION",{**evidence_common,"finding":"F1"},"Snap discipline is supported; this does not imply one universal grid."),
      recommendation("STRUCTURAL_GRID","GRID",{"recommended":[8,16],"allowed":[64,32,16,8,4,2,1,.5,.25,.125],"warning_below":8},"World-sealing and major structural brush anchors","HIGH","STABLE_RESEARCH_RECOMMENDATION",{**evidence_common,"structural_alignment_8":.93,"structural_alignment_16":.78},"8/16 are a safe task-aware center, not engine requirements."),
      recommendation("DETAIL_GRID_GUIDANCE","GRID",None,"Detail, trim, fine and corrective authoring","MEDIUM","CONTEXTUAL_GUIDANCE",{**evidence_common,"grid_annex":"PARTIAL"},"Use the largest grid that represents intent; no numeric default is assigned."),
      recommendation("CONVEX_PHYSICAL_BRUSHES","BRUSH_CONSTRUCTION",True,"Every exported physical brush","HIGH","STABLE_RESEARCH_RECOMMENDATION",{**evidence_common,"finding":"F8"}),
      recommendation("CONTROLLED_HOLLOW_SHELL","HOLLOW","NON_OVERLAPPING_TOUCHING_CONVEX_PIECES","Generated Hollow structural shells","HIGH","STABLE_RESEARCH_RECOMMENDATION",{**evidence_common,"findings":["F9","F10"]},"Prefer clean touching boundaries over unnecessary legacy Hollow corner overlaps."),
      recommendation("OPAQUE_BRUSH_SEALING","SEALING",True,"World-boundary structural shells","HIGH","STABLE_RESEARCH_RECOMMENDATION",{**evidence_common,"findings":["F10","F12"]}),
      recommendation("MICRO_GAP_DIAGNOSTICS","SEALING",{"enabled":True,"severity_for_structural":"ERROR","fine_grid_warning":True},"Pre-export structural validation","HIGH","FUTURE_REQUIREMENT",{**evidence_common,"finding":"F10"}),
      recommendation("WALL_THICKNESS","STRUCTURAL_THICKNESS",{"preferred":8,"alternatives":[16,32]},"General structural wall shell starting values","MEDIUM","STABLE_RESEARCH_RECOMMENDATION",{**evidence_common,"measured_modes":top_values(thickness["wall"],3)},"Measured recurring values, not canonical standards."),
      recommendation("FLOOR_THICKNESS","STRUCTURAL_THICKNESS",{"preferred":8,"alternatives":[16,32]},"General structural floor shell starting values","MEDIUM","STABLE_RESEARCH_RECOMMENDATION",{**evidence_common,"measured_modes":top_values(thickness["floor"],3)}),
      recommendation("CEILING_THICKNESS","STRUCTURAL_THICKNESS",{"preferred":8,"alternatives":[16,32]},"General structural ceiling shell starting values","MEDIUM","STABLE_RESEARCH_RECOMMENDATION",{**evidence_common,"measured_modes":top_values(thickness["ceiling"],3)}),
      recommendation("PATCH_CONTROL_GRID","PATCH",{"starting_grid":[3,3],"advanced_valid":[[9,3],[5,3],[3,5],[5,7]],"hard_limit":False},"Initial curved visual patch construction","HIGH","STABLE_RESEARCH_RECOMMENDATION",{**evidence_common,"campaign_frequency":patch["control_grid_frequency"][:5]},"Editor grid, control grid and render subdivision remain separate."),
      recommendation("HYBRID_CURVED_ARCHITECTURE","PATCH",{"structural":"BRUSH_PROXY","visual":"PATCH"},"Curved architecture requiring sealing","HIGH","FUTURE_REQUIREMENT",{**evidence_common,"findings":["F12","F13"]},"Supports existing M7.7 architecture; D5 does not modify it."),
      recommendation("ROOM_CLEAR_HEIGHT_FAMILIES","ROOM",{"candidates":[160,128,192,256,144],"primary_measured_mode":160},"Initial Doom 3-style Room profile choices","MEDIUM","STABLE_RESEARCH_RECOMMENDATION",{**evidence_common,"D4_modes":top_values(room["clear_height"],5),"map_coverage":room["clear_height"]["statistics"]["map_coverage_count"]},"Confidence derives mainly from original campaign evidence; values are choices, not a universal standard."),
      recommendation("CORRIDOR_CLEAR_WIDTH_FAMILIES","CORRIDOR",{"candidates":[128,64,96,144],"primary_measured_mode":128,"excluded_questionable":[32]},"Initial Doom 3-style Corridor width choices","MEDIUM","STABLE_RESEARCH_RECOMMENDATION",{**evidence_common,"D4_modes":top_values(corridor["clear_width"],8)},"32 DU remains a special case/artifact risk."),
      recommendation("CORRIDOR_CLEAR_HEIGHT_FAMILIES","CORRIDOR",{"candidates":[192,256,160,128,168]},"Initial Doom 3-style Corridor height choices","MEDIUM","STABLE_RESEARCH_RECOMMENDATION",{**evidence_common,"D4_modes":top_values(corridor["clear_height"],8)}),
      recommendation("DOOR_CLEAR_OPENING","DOOR",None,"Stable Doom 3 DoorOpening profile","INSUFFICIENT","INSUFFICIENT_EVIDENCE",{**evidence_common,"finding":"F4"},"Measured geometry may be retained separately; do not invent standard opening dimensions."),
      recommendation("STEP_STAIR_PROFILE","VERTICAL_CONNECTOR",None,"Stable Step/Stair profile","REQUIRES_REVIEW","INSUFFICIENT_EVIDENCE",{**evidence_common,"issue":"I1"},"Canonical gameplay evidence and corrected adjacency are required."),
      recommendation("GAMEPLAY_CLEARANCE","GAMEPLAY",None,"Player collision, clearance and movement constraints","INSUFFICIENT","INSUFFICIENT_EVIDENCE",{**evidence_common,"finding":"F17"}),
      recommendation("STACKED_ARCHITECTURE_REQUIREMENTS","VERTICAL_ARCHITECTURE",{"local_stacks":True,"different_xy_footprints":True,"nested_spanning_regions":True,"large_region_contains_smaller_stacks":True,"universal_module":None,"maximum_depth":None},"Future DMD vertical architecture representation","MEDIUM","FUTURE_REQUIREMENT",{**evidence_common,"candidate_count":stack["stack_candidates"],"issue":"I2"},"Do not interpret every 8-DU gap as separation and do not assign Doom 3 Deck semantics."),
      recommendation("SVG_HOLLOW_PIPELINE","SVG_EXTRUSION",["SVG_BOUNDARY","DMD_SCALE_NORMALIZATION","DOOM3_STRUCTURAL_PROFILE","GRID_AWARE_HOLLOW","BRUSH_VALIDATION","LEAK_SAFE_MAP"],"Future SVG-to-Hollow generation","HIGH","FUTURE_REQUIREMENT",{**evidence_common,"overrides":"SVG_TO_HOLLOW"},"Anchor simple orthogonal structure to the structural profile; preserve curves without destructive point-by-point snapping.")]
    profile={"metadata":{"profile_id":"doom3_dimensions","stage":"D5","profile_kind":"EVIDENCE_BACKED_RESEARCH_PROFILE","runtime_integrated":False,"generated_from":["D1","D2","D3","D3.1","D4","D4.1"],"units":"doom_units","canonical_standard_claim":False},
             "confidence_policy":{"HIGH":"strong stable research guidance","MEDIUM":"contextual profile choice with retained variability","LOW":"experimental only","INSUFFICIENT":"no stable value","REQUIRES_REVIEW":"blocked pending corrected/canonical evidence"},
             "recommendations":recs,"category_readiness":readiness,
             "safety":{"stable_door_opening_presets":0,"stable_step_stair_presets":0,"gameplay_clearance_presets":0,"doom3_deck_semantics":0,"production_geometry_modified":False,"m7_7_modified":False,"runtime_profile_modified":False}}
    validate_profile(profile);profile_path.write_text(json.dumps(profile,indent=2),encoding="utf-8")
    evidence=[{"recommendation_id":r["id"],"category":r["category"],"confidence":r["confidence"],"status":r["status"],"authority":r["authority"],"evidence":r["evidence"]} for r in recs]
    (output/"synthesis_evidence.json").write_text(json.dumps(evidence,indent=2),encoding="utf-8")
    counts={level:sum(r["confidence"]==level for r in recs) for level in CONFIDENCE};statuses={state:sum(r["status"]==state for r in recs) for state in STATUS}
    summary={"recommendations_generated":len(recs),"confidence_counts":counts,"status_counts":statuses,"stable_door_opening_presets":0,"stable_step_stair_presets":0,"gameplay_clearance_presets":0,"doom3_deck_semantics":0,"runtime_integration":False,"production_systems_modified":False,"ready_for_profile_review":True}
    (output/"d5_summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    report=f'''# Doom 3 Dimensional Study — D5 Profile Synthesis\n\nD5 converts reviewed evidence into a research profile at `profiles/doom3_dimensions.json`. It is not loaded by the runtime and does not modify M7.7 or geometry generation.\n\n## Confidence structure\n\n- **High:** grid snapping, structural 8/16 task profile, convex brushes, opaque sealing, patch/brush separation, 3x3 patch starting convention, controlled non-overlapping Hollow shells.\n- **Medium/contextual:** Room and Corridor dimensional families, 8/16/32 thickness families, stacked-architecture representation requirements.\n- **Insufficient/review:** Door clear openings, Step/Stair presets, and gameplay clearance.\n\n## Task-aware grid\n\nStructural/world-sealing work is centered on 8/16 DU. Finer grids remain allowed but warn for structural work. Detail, trim, fine, and corrective tasks receive guidance rather than unsupported numerical defaults.\n\n## Hollow and sealing\n\nGenerated shells should use convex, opaque, snapped, non-overlapping pieces with clean touching boundaries and micro-gap diagnostics. Curved visual patches require structural brush proxies where sealing is needed.\n\n## Dimensional families\n\nRoom clear-height candidates: 160, 128, 192, 256, 144 DU. Corridor width candidates: 128, 64, 96, 144 DU; 32 DU is excluded from stable choices. Corridor height candidates: 192, 256, 160, 128, 168 DU. These retain measured variability and are not canonical standards.\n\n## Blocked categories\n\nNo stable Door opening, Step/Stair, or gameplay-clearance preset is generated. Those categories require stronger or canonical evidence.\n\n## SVG → Hollow\n\n`SVG boundary → scale normalization → structural profile → grid-aware Hollow → brush validation → leak-safe MAP`. Orthogonal anchors favor structural compatibility; curve points are not destructively snapped wholesale.\n'''
    report_path.write_text(report,encoding="utf-8");return summary


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--d4-analysis",type=Path,required=True);parser.add_argument("--d4-1-analysis",type=Path,required=True);parser.add_argument("--profile",type=Path,required=True);parser.add_argument("--output",type=Path,required=True);parser.add_argument("--report",type=Path,required=True)
    args=parser.parse_args(argv);print(json.dumps(run_d5(args.d4_analysis.resolve(),args.d4_1_analysis.resolve(),args.profile.resolve(),args.output.resolve(),args.report.resolve()),indent=2))


if __name__=="__main__":main()
