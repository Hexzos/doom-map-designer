"""D4.1 external cross-validation without modifying D4 or generating recommendations."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

from dmd.tools.doom3_consolidation import grid_alignment


RELATIONSHIPS={"STRONGLY_SUPPORTS","SUPPORTS","PARTIALLY_SUPPORTS","CONTEXT_ONLY","CONTRADICTS","INSUFFICIENT_EVIDENCE"}
EFFECTS={"STRENGTHEN","UNCHANGED","WEAKEN"}
SEVERITIES={"LOW","MEDIUM","HIGH"}
D5_STATES={"SAFE_TO_INFORM_D5","USE_WITH_CAUTION","INSUFFICIENT_FOR_D5","REQUIRES_REVIEW"}


def source(identifier,title,url,source_type,reliability,topic,finding,consensus="SINGLE_SOURCE",author="",date=""):
    return {"source_id":identifier,"source_title":title,"source_url":url,"source_type":source_type,"author":author,
            "publication_or_archive_date":date or None,"retrieval_date":"2026-08-19","relevant_topic":topic,
            "paraphrased_finding":finding,"reliability":reliability,"consensus_strength":consensus}


SOURCES=[
 source("S1","DarkRadiant User Guide","https://www.darkradiant.net/userguide/","EDITOR_DOCUMENTATION","HIGH","grid, brushes, patches, CSG, sealing","Grid scales span 0.125–256; level primitives should remain snapped. Brushes are convex solids; patches are one-sided and cannot seal. Create Room avoids Hollow corner overlaps.","BROADLY_DOCUMENTED","DarkRadiant project"),
 source("S2","DOOMEdit","https://iddevnet.dhewm3.org/doom3/editor.html","PRIMARY_ID","HIGH","rooms, sealing, CSG","Doom 3 rooms require a sealed six-brush shell; the SDK mirror describes manual construction and CSG subtraction as an alternative.","MULTIPLE_SOURCES","id Software SDK documentation"),
 source("S3","DOOMEdit Keys","https://iddevnet.dhewm3.org/doom3/editor_keys.html","PRIMARY_ID","HIGH","grid availability","DoomEdit exposes sub-unit grid commands, including 0.25 DU, proving availability but not normal structural suitability.","MULTIPLE_SOURCES","id Software SDK documentation"),
 source("S4","Patch Mesh Tutorial 1: Curved Hallway","https://www.moddb.com/games/doom-iii/tutorials/patch-mesh-tutorial-1-curved-hallway","TUTORIAL","MEDIUM","curved corridors, patches, grid, texture scale","A historical Doom 3 tutorial builds a curved hall from four 3x3 patches on grid 16 and uses a 128-DU wall with a 128-pixel texture as a convenient workflow.","SINGLE_SOURCE","bb_matt (archived by LithTechGuru)"),
 source("S5","Simple Room Tutorial","https://www.moddb.com/games/doom-iii/tutorials/simple-room-tutorial","TUTORIAL","MEDIUM","rooms, fine grid","A Doom 3 beginner room tutorial demonstrates construction on grid 4, showing that tutorial task and technique can use a finer grid than structural examples.","SINGLE_SOURCE","bailey / Doom3Resource.net archive"),
 source("S6","Performance: Essential Must-Knows","https://wiki.thedarkmod.com/index.php/Performance%3A_Essential_Must-Knows","ESTABLISHED_COMMUNITY_DOCUMENTATION","MEDIUM","leaks, off-grid risk","The Dark Mod documentation warns that a tiny unsnapped gap can leak and that not every material seals.","MULTIPLE_SOURCES","The Dark Mod community"),
 source("S7","Patches","https://wiki.thedarkmod.com/index.php/Patches","ESTABLISHED_COMMUNITY_DOCUMENTATION","MEDIUM","patch role","The Dark Mod patch documentation describes patches as visual curved surfaces that do not seal the void.","MULTIPLE_SOURCES","The Dark Mod community"),
 source("S8","City Street Visportal Tutorial","https://wiki.thedarkmod.com/index.php?title=City_Street_Visportal_Tutorial","TUTORIAL","MEDIUM","task-specific grid","A TDM construction tutorial reports grid 16 for most work and grid 8 for door frames, illustrating task-driven grid changes rather than one universal value.","SINGLE_SOURCE","The Dark Mod community"),
 source("S9","Leaking maps","https://wiki.thedarkmod.com/index.php?title=Leaking_maps","ESTABLISHED_COMMUNITY_DOCUMENTATION","MEDIUM","leak diagnostics","Leak troubleshooting uses compiler evidence and pointfiles and notes that entity origins can complicate diagnosis.","MULTIPLE_SOURCES","The Dark Mod community"),
 source("S10","Doom 3 GPL Player.cpp","https://github.com/id-Software/DOOM-3/blob/master/neo/game/Player.cpp","PRIMARY_ID","HIGH","player gameplay evidence","The original GPL source is authoritative for Doom 3 player behavior, but this D4.1 pass did not establish a complete collision/clearance dimensional record from the file.","SINGLE_SOURCE","id Software"),
 source("S11","Doom 3 CVars","https://iddevnet.dhewm3.org/doom3/cvars.html","PRIMARY_ID","HIGH","movement clearance","The SDK documents player movement variables such as pm_stepsize and standing view/height controls, but the indexed page does not supply enough validated values for a clearance profile.","MULTIPLE_SOURCES","id Software SDK documentation"),
 source("S12","Caulk","https://wiki.thedarkmod.com/index.php?title=Caulk","ESTABLISHED_COMMUNITY_DOCUMENTATION","MEDIUM","sealing materials","TDM documentation describes opaque worldspawn brushes and caulk-related sealing/partition workflows; applicability is idTech4 geometry practice, not Doom 3 gameplay scale.","MULTIPLE_SOURCES","The Dark Mod community")]


def finding(identifier,category,d4,external,sources,quality,consensus,relationship,effect,status,notes="",issue=False):
    record={"finding_id":identifier,"category":category,"D4_measurement":d4,"D4_evidence_strength":quality,
            "external_finding":external,"external_source_ids":sources,"source_quality":quality,"consensus_strength":consensus,
            "relationship":relationship,"confidence_effect":effect,"possible_D4_issue":issue,"notes":notes,"d5_status":status}
    validate_finding(record);return record


def validate_finding(record):
    if record.get("relationship") not in RELATIONSHIPS:raise ValueError("invalid relationship")
    if record.get("confidence_effect") not in EFFECTS:raise ValueError("invalid confidence effect")
    if record.get("d5_status") not in D5_STATES:raise ValueError("invalid D5 status")
    if not record.get("external_source_ids"):raise ValueError("external source provenance required")


def validate_issue(record):
    if record.get("severity") not in SEVERITIES:raise ValueError("invalid issue severity")
    for field in ("category","D4_finding","external_evidence","reason_for_concern","recommended_review"):
        if not record.get(field):raise ValueError(f"missing issue field {field}")


def semantic_extra_grids(d2):
    def read(name):
        with (d2/name).open(newline="",encoding="utf-8") as handle:return list(csv.DictReader(handle))
    raw=read("raw_brush_measurements.csv");lookup={f"{r['relative_source_path']}|e{r['entity_id']}|p{r['primitive_id']}":r for r in raw}
    classified=read("semantic_brush_classification.csv");groups=defaultdict(list)
    for item in classified:
        if item["semantic_type"]=="SEALING_BRUSH" and item["source_measurement_id"] in lookup:groups["SEALING"].append(lookup[item["source_measurement_id"]])
    spatial=json.loads((d2/"spatial_connectivity.json").read_text(encoding="utf-8"))
    for item in spatial["elevation_candidates"]["steps"]:
        raw_item=lookup.get(item["source_measurement_ids"])
        if raw_item:groups["STEP"].append(raw_item)
    for item in read("door_candidates.csv"):
        for identity in item["source_measurement_ids"].split(";"):
            if identity in lookup:groups["DOOR"].append(lookup[identity])
    return {name:grid_alignment(records) for name,records in groups.items()}


def run_d41(d4:Path,d2:Path,output:Path,report_path:Path):
    output.mkdir(parents=True,exist_ok=True);report_path.parent.mkdir(parents=True,exist_ok=True)
    summary=json.loads((d4/"d4_summary.json").read_text(encoding="utf-8"));grid=json.loads((d4/"grid_conventions.json").read_text(encoding="utf-8"));patch=json.loads((d4/"patch_statistics.json").read_text(encoding="utf-8"))
    room=json.loads((d4/"room_statistics.json").read_text(encoding="utf-8"));corridor=json.loads((d4/"corridor_statistics.json").read_text(encoding="utf-8"));door=json.loads((d4/"door_statistics.json").read_text(encoding="utf-8"));thickness=json.loads((d4/"structural_thickness.json").read_text(encoding="utf-8"))
    findings=[
      finding("F1","GRID", "Structural coordinates: ~93% aligned at 8 DU and ~78% at 16 DU", "Editor documentation requires snapped primitives; examples use 16, 8, and 4 depending on task.",["S1","S4","S5","S8"],"HIGH","MULTIPLE_SOURCES","STRONGLY_SUPPORTS","STRENGTHEN","SAFE_TO_INFORM_D5","Supports task-dependent grids, not a mandatory grid."),
      finding("F2","ROOMS", "Room height modes 160/128/192/256/144", "Explicit external dimensional evidence is sparse; a curved-hall tutorial uses 128-DU walls and room tools derive thickness from current grid.",["S1","S4","S5"],"MEDIUM","MULTIPLE_SOURCES","CONTEXT_ONLY","UNCHANGED","SAFE_TO_INFORM_D5"),
      finding("F3","CORRIDORS", "Width mode 128; height modes 192/256/160/128", "Curved-hall workflow uses brush-to-3x3 patches, grid 16, and a 128-DU wall but does not establish universal corridor clearance.",["S4"],"MEDIUM","SINGLE_SOURCE","PARTIALLY_SUPPORTS","UNCHANGED","SAFE_TO_INFORM_D5"),
      finding("F4","DOORS", "263 geometry samples, 33 resolved openings", "Task-specific documentation uses grid 8 for frames, but no broad Doom 3 clear-opening standard was established.",["S8","S11"],"MEDIUM","MULTIPLE_SOURCES","CONTEXT_ONLY","UNCHANGED","INSUFFICIENT_FOR_D5"),
      finding("F5","STEPS_STAIRS", "Rise candidates include 8/16/24/32 plus suspect large increments", "Brushes commonly create steps, but reliable Doom 3 rise/run conventions were not found in the selected sources.",["S1","S11"],"MEDIUM","MULTIPLE_SOURCES","INSUFFICIENT_EVIDENCE","WEAKEN","REQUIRES_REVIEW","Large D4 increments may reflect candidate grouping." ,True),
      finding("F6","STRUCTURAL_THICKNESS", "Wall/floor/ceiling modes strongly include 8/16/32", "Create Room/Hollow wall thickness follows current grid, and structural examples use grids 8/16; this explains recurrence but does not prove thickness standards.",["S1","S8"],"HIGH","MULTIPLE_SOURCES","SUPPORTS","STRENGTHEN","SAFE_TO_INFORM_D5"),
      finding("F7","BRUSH_CONSTRUCTION", "D2 separates structural world brushes from detail/trim", "DarkRadiant defines convex brushes for coarse walls/floors/ceilings and suggests func_static for fine detail.",["S1"],"HIGH","BROADLY_DOCUMENTED","STRONGLY_SUPPORTS","STRENGTHEN","SAFE_TO_INFORM_D5"),
      finding("F8","CONVEXITY", "DMD/D4 assumes convex physical brushes", "Editor documentation explicitly states every brush must be convex and L/U forms need multiple brushes.",["S1"],"HIGH","BROADLY_DOCUMENTED","STRONGLY_SUPPORTS","STRENGTHEN","SAFE_TO_INFORM_D5"),
      finding("F9","CSG_HOLLOW", "DMD favors controlled shell pieces", "DarkRadiant describes Hollow as legacy/inferior to Create Room because walls overlap and complex input increases complexity; DoomEdit documents manual six-brush rooms and subtraction.",["S1","S2"],"HIGH","MULTIPLE_SOURCES","STRONGLY_SUPPORTS","STRENGTHEN","SAFE_TO_INFORM_D5"),
      finding("F10","LEAKS_SEALING", "D4 separates structural/sealing geometry", "Multiple docs require opaque brush shells, grid discipline, and warn tiny gaps or external entity origins can leak.",["S1","S2","S6","S9","S12"],"HIGH","BROADLY_DOCUMENTED","STRONGLY_SUPPORTS","STRENGTHEN","SAFE_TO_INFORM_D5"),
      finding("F11","PATCHES", "3x3 overwhelmingly dominant; 9x3 next", "A Doom 3 curved-hall tutorial uses four default 3x3 patches; documentation separates control grids from render subdivision.",["S1","S4","S7"],"HIGH","MULTIPLE_SOURCES","STRONGLY_SUPPORTS","STRENGTHEN","SAFE_TO_INFORM_D5"),
      finding("F12","PATCH_SEALING", "D4 keeps patches separate from structural thickness", "Editor and community documentation explicitly state patches are one-sided visual surfaces and cannot seal the void without brushes.",["S1","S7"],"HIGH","BROADLY_DOCUMENTED","STRONGLY_SUPPORTS","STRENGTHEN","SAFE_TO_INFORM_D5"),
      finding("F13","CURVED_ARCHITECTURE", "Patch populations are large and separate", "Historical Doom 3 practice constructs curved floors, walls, and ceilings from aligned patches, with a structural hull still required at map boundaries.",["S1","S4"],"HIGH","MULTIPLE_SOURCES","SUPPORTS","STRENGTHEN","SAFE_TO_INFORM_D5"),
      finding("F14","VERTICAL_ARCHITECTURE", "Recurring local Z planes and clear heights", "Editors support arbitrary overlapping/stacked primitives and multi-axis views, but sources do not define a universal vertical module.",["S1","S2"],"MEDIUM","MULTIPLE_SOURCES","CONTEXT_ONLY","UNCHANGED","SAFE_TO_INFORM_D5"),
      finding("F15","STACKED_ARCHITECTURE", "293 candidates across 23/28 maps; depth up to 6", "idTech4 additive solid construction permits independent spaces at different Z; external sources offer conceptual support but no comparable population statistic.",["S1","S2"],"MEDIUM","MULTIPLE_SOURCES","CONTEXT_ONLY","UNCHANGED","USE_WITH_CAUTION"),
      finding("F16","UNITS_TEXTURES", "D4 dimensions are Doom units", "Documentation treats units as editor/game units; one tutorial pairs a 128-DU wall with a 128-pixel texture for convenience, not a universal conversion.",["S1","S4"],"MEDIUM","MULTIPLE_SOURCES","CONTEXT_ONLY","UNCHANGED","USE_WITH_CAUTION"),
      finding("F17","GAMEPLAY_CLEARANCE", "Door openings and Step/Stair evidence are weak", "Original source/CVar docs identify the authoritative systems, but this pass did not validate complete collision, step, and clearance values.",["S10","S11"],"HIGH","MULTIPLE_SOURCES","INSUFFICIENT_EVIDENCE","UNCHANGED","INSUFFICIENT_FOR_D5")]
    issues=[
      {"issue_id":"I1","category":"STEPS_STAIRS","D4_finding":"Large inferred stair-rise increments coexist with 8/16/24/32 modes","external_evidence":"Sources confirm brush-based steps and movement CVars but not those large dimensional increments","reason_for_concern":"D2 local grouping may join unrelated elevations","severity":"MEDIUM","recommended_review":"Before using stair dimensions in D5, retain only adjacency-validated sequences; do not change D4 raw output."},
      {"issue_id":"I2","category":"STACKED_ARCHITECTURE","D4_finding":"8 DU is the dominant gap between stacked candidate volumes","external_evidence":"8 DU is also a dominant structural thickness and documented structural grid scale","reason_for_concern":"Some adjacent layer gaps may describe a separating slab rather than an independent vertical-spacing convention","severity":"MEDIUM","recommended_review":"Treat stack presence as supported but vertical-gap modes as USE_WITH_CAUTION in D5."},
      {"issue_id":"I3","category":"ROOM_CORRIDOR_DIMENSIONS","D4_finding":"Bounding-box semantic volumes produce clear dimensions","external_evidence":"Community sources describe construction workflows but do not validate the inferred interior bounds","reason_for_concern":"External evidence cannot independently verify all semantic clearance calculations","severity":"LOW","recommended_review":"Preserve D4 uncertainty and map coverage; avoid universalizing modes."}]
    for issue in issues:validate_issue(issue)
    extras=semantic_extra_grids(d2);base=grid["campaign_semantic_filter"]
    tasks=[
      ("MACRO_LAYOUT","32–256 available; D4 rooms include large footprints","Coarse grids and 1024-unit editor blocks support blockout context","PARTIALLY_SUPPORTED","LOW","USE_WITH_CAUTION"),
      ("STRUCTURAL_BLOCK","STRUCTURAL: 93% at 8, 78% at 16","Snapped brushes; examples use 8/16 for structural work","STRONGLY_SUPPORTED","LOW","SAFE_TO_INFORM_D5"),
      ("WORLD_SEALING","SEALING alignment measured separately","Opaque snapped brush shells; small gaps increase leak risk","SUPPORTED","HIGH","SAFE_TO_INFORM_D5"),
      ("ROOM_CORRIDOR","Room/corridor modes favor multiples of 8/16","Tutorials demonstrate grids 4 and 16 depending on construction","PARTIALLY_SUPPORTED","MEDIUM","USE_WITH_CAUTION"),
      ("DOOR_OPENING","DOOR brush alignment measured separately","One TDM tutorial uses grid 8 for frames","PARTIALLY_SUPPORTED","MEDIUM","USE_WITH_CAUTION"),
      ("STAIRS_STEPS","STEP alignment measured; semantics remain weak","Grid/brush practice applies, but explicit rise/run consensus absent","NOT_DEMONSTRATED","HIGH","REQUIRES_REVIEW"),
      ("SIMPLE_DETAIL","DETAIL alignment remains high at small grids","Documentation favors func_static for fine detail; no universal grid","PARTIALLY_SUPPORTED","MEDIUM","USE_WITH_CAUTION"),
      ("TRIM","TRIM alignment measured separately","Task-specific fine-grid practice is plausible but sparsely explicit","PARTIALLY_SUPPORTED","MEDIUM","USE_WITH_CAUTION"),
      ("FINE_DETAIL","1–4 DU alignment available in measured detail/trim","Grid 4 room example and sub-unit editor availability provide context","PARTIALLY_SUPPORTED","MEDIUM","USE_WITH_CAUTION"),
      ("PATCH_MANIPULATION","Patch control-point coordinates unavailable; 3x3 control grids dominate","Grid snap applies to patch points; control grid differs from editor grid/subdivision","SUPPORTED","HIGH","SAFE_TO_INFORM_D5"),
      ("VERTEX_CORRECTION","No operation-history evidence in maps","Docs require snapped primitives; sub-unit grids exist for precision","CONTEXT_ONLY","HIGH","USE_WITH_CAUTION")]
    matrix=[]
    for task,measured,practice,agreement,risk,status in tasks:matrix.append({"task":task,"measured_doom3_grid_behavior":measured,"community_practice":practice,"agreement":agreement,"risk":risk,"d5_implication":status})
    grid_study={"measured_alignment":{"STRUCTURAL":base["STRUCTURAL"],"DETAIL":base["DETAIL"],"TRIM":base["TRIM"],**extras,"PATCH_CONTROL_POINTS":{"status":"INSUFFICIENT_EVIDENCE"}},
                "editor_grid_range_documented":[256,128,64,32,16,8,4,2,1,.5,.25,.125],"task_matrix":matrix,
                "coarse_to_fine_hypothesis":"PARTIAL","grid_up_principle":"CONTEXT_ONLY; not broadly established by selected sources",
                "world_sealing_grid_safety":"SUPPORTED","source_ids":["S1","S3","S4","S5","S6","S8"],"dmd_grid_presets_generated":0,"dmd_grid_behavior_implemented":False}
    relationship_counts=Counter(item["relationship"] for item in findings);effect_counts=Counter(item["confidence_effect"] for item in findings);severity_counts=Counter(item["severity"] for item in issues)
    readiness={state:[item["category"] for item in findings if item["d5_status"]==state] for state in sorted(D5_STATES)}
    readiness.update(ready_for_d5=severity_counts["HIGH"]==0,policy="No HIGH-severity contradiction undermines a major D4 conclusion.")
    outputs={"community_sources.json":SOURCES,"community_findings.json":findings,"cross_validation_matrix.json":findings,"possible_d4_issues.json":issues,"d5_readiness.json":readiness,"grid_authoring_matrix.json":grid_study}
    for name,data in outputs.items():(output/name).write_text(json.dumps(data,indent=2),encoding="utf-8")
    d41={"external_sources_analyzed":len(SOURCES),"source_types":dict(Counter(item["source_type"] for item in SOURCES)),"d4_findings_cross_validated":len(findings),
         "relationship_counts":dict(relationship_counts),"confidence_effect_counts":dict(effect_counts),"possible_d4_issues":dict(severity_counts),"ready_for_d5":readiness["ready_for_d5"],
         "original_d4_modified":False,"dmd_recommendations_generated":0,"dmd_deck_semantics_generated":0,"doom3_maps_modified":False,"dmd_systems_modified":False}
    (output/"d4_1_summary.json").write_text(json.dumps(d41,indent=2),encoding="utf-8")
    rows="\n".join(f"| {x['category']} | {x['D4_measurement']} | {x['external_finding']} | {x['relationship']} | {x['confidence_effect']} | {x['d5_status']} |" for x in findings)
    task_rows="\n".join(f"| {x['task']} | {x['measured_doom3_grid_behavior']} | {x['community_practice']} | {x['agreement']} | {x['risk']} | {x['d5_implication']} |" for x in matrix)
    report=f'''# DOOM 3 DIMENSIONAL STUDY — D4.1\n## ORIGINAL GAME vs COMMUNITY CROSS-VALIDATION\n\nD4 remains the primary empirical baseline. This stage compares it with {len(SOURCES)} external sources and generates no DMD recommendations. The Dark Mod evidence is classified as idTech4 geometry practice, not Doom 3 gameplay scale.\n\n## Summary matrix\n\n| D4 finding | Original game evidence | Community evidence | Relationship | Confidence effect | D5 status |\n|---|---|---|---|---|---|\n{rows}\n\n## GRID\n\nOriginal structural geometry is about 93% aligned at 8 DU and 78% at 16 DU. External material consistently requires grid-snapped primitives but demonstrates different grids by task: 16 for a curved corridor, 8 for door-frame work, and 4 in a simple-room tutorial. This strengthens grid discipline while contradicting any single universal grid interpretation.\n\n## ROOMS / CORRIDORS / DOORS\n\nExternal sources support brush-shell construction and provide isolated 128-DU/tutorial examples, but they do not independently establish population-wide Room, Corridor, or clear-opening dimensions. D4 Room/Corridor measurements remain primary. Door openings remain insufficient for D5.\n\n## STEPS / STAIRS\n\nNo selected source establishes a robust Doom 3 rise/run convention. D4's large inferred rise increments remain a medium-severity review issue; 8/16/24/32 observations are not presets.\n\n## STRUCTURAL / CSG\n\nEditor documentation strongly supports convex physical brushes, separate fine-detail entities, opaque brush sealing, and controlled room shells. DarkRadiant describes legacy Hollow as inferior to Create Room because its corner brushes overlap and complex shapes increase fragmentation.\n\n## PATCHES / CURVES\n\nThe measured dominance of 3x3 patches is strongly supported by the historical curved-hall tutorial. Control grids, editor grids, and render subdivisions remain distinct concepts. Curved visual patches require structural brush sealing at map boundaries.\n\n## LEAKS / SEALING\n\nMultiple sources support snapped opaque brush shells and warn that tiny gaps and misplaced entity origins can cause leaks. This strengthens D4's brush/patch and structural/detail separation.\n\n## VERTICAL / STACKED ARCHITECTURE\n\nExternal practice is conceptually compatible with multiple local spaces at different Z, but supplies no comparable stack-population statistics. Stack prevalence remains usable with caution; the dominant 8-DU vertical gap may also encode slab thickness. No Deck semantics are attributed to Doom 3.\n\n## GAMEPLAY CLEARANCE\n\nThe original GPL source and SDK CVar documentation are the correct authorities, but this pass did not establish a complete validated collision/step/door-clearance dataset. Gameplay clearance remains insufficient for D5.\n\n## ANNEX — GRID SCALE BY AUTHORING TASK\n\n| Task | Measured Doom 3 grid behavior | Community practice | Agreement | Risk | D5 implication |\n|---|---|---|---|---|---|\n{task_rows}\n\nThe coarse-to-fine task hierarchy is partially supported. The strongest evidence is for grid snapping and structural safety, not fixed per-task numerical presets.\n\nGRID TASK HYPOTHESIS SUPPORTED: PARTIAL\n\nDMD grid presets generated: 0\n\nDMD grid behavior implemented: NO\n\n## Possible D4 issues\n\n- MEDIUM: Stair grouping may join unrelated elevations.\n- MEDIUM: 8-DU stack gaps may partly reflect separating slabs.\n- LOW: External sources do not independently validate every inferred interior bound.\n\nOriginal D4 modified: NO. DMD recommendations: 0. DMD Deck semantics: 0.\n'''
    report_path.write_text(report,encoding="utf-8")
    return d41


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--d4-analysis",type=Path,required=True);parser.add_argument("--d2-analysis",type=Path,required=True);parser.add_argument("--output",type=Path,required=True);parser.add_argument("--report",type=Path,required=True)
    args=parser.parse_args(argv);print(json.dumps(run_d41(args.d4_analysis.resolve(),args.d2_analysis.resolve(),args.output.resolve(),args.report.resolve()),indent=2))


if __name__=="__main__":main()
