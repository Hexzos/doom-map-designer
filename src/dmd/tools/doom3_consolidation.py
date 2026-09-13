"""D4 consolidated campaign semantic dimensional statistics; never presets."""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
import json
from math import isfinite
from pathlib import Path
from statistics import mean, median


AUTHORITY="MEASURED"


def read_csv(path):
    with path.open(newline="",encoding="utf-8") as handle: return list(csv.DictReader(handle))


def number(value):
    try:
        result=float(value); return result if isfinite(result) else None
    except (TypeError,ValueError): return None


def percentile(values,p):
    if not values:return None
    ordered=sorted(values); index=(len(ordered)-1)*p; low=int(index); high=min(low+1,len(ordered)-1); fraction=index-low
    return ordered[low]*(1-fraction)+ordered[high]*fraction


def norm(value):
    rounded=round(value)
    return rounded if abs(value-rounded)<=.01 else round(value,3)


def distribution(records,field,*,top=20):
    pairs=[(number(item.get(field)),item.get("map",item.get("map_name",""))) for item in records]
    pairs=[(value,map_name) for value,map_name in pairs if value is not None]
    values=[value for value,_ in pairs]; counts=Counter(norm(value) for value in values); maps=defaultdict(set)
    for value,map_name in pairs: maps[norm(value)].add(map_name)
    frequencies=[]
    for value,count in counts.most_common(top):
        map_count=len(maps[value]); coverage=map_count/28
        prevalence=count/len(values) if values else 0
        label="COMMON" if prevalence>=.1 and map_count>=8 else "MULTI_MAP" if map_count>=3 else "MAP_SPECIFIC" if count>=3 else "RARE"
        frequencies.append({"value":value,"frequency":count,"map_count":map_count,"map_coverage":coverage,"pattern_scope":label})
    if not values:return {"count":0,"statistics":{},"frequencies":[],"outliers":[],"status":"INSUFFICIENT_EVIDENCE"}
    q1,q3=percentile(values,.25),percentile(values,.75); iqr=q3-q1; lower,upper=q1-1.5*iqr,q3+1.5*iqr
    outliers=[{"value":norm(value),"map":map_name,"severity":"EXTREME" if value<q1-3*iqr or value>q3+3*iqr else "RARE"} for value,map_name in pairs if value<lower or value>upper][:100]
    stats={"count":len(values),"minimum":min(values),"maximum":max(values),"mean":mean(values),"median":median(values),
           "p10":percentile(values,.1),"p25":q1,"p50":percentile(values,.5),"p75":q3,"p90":percentile(values,.9),
           "map_coverage_count":len({m for _,m in pairs if m})}
    return {"count":len(values),"statistics":stats,"frequencies":frequencies,"outliers":outliers,"status":"MEASURED"}


def clusters(records,field):
    dist=distribution(records,field,top=8); total=max(dist["count"],1)
    return [{"cluster":f"CLUSTER_{chr(65+i)}","center":item["value"],"support":item["frequency"],
             "population_fraction":item["frequency"]/total,"map_count":item["map_count"]} for i,item in enumerate(dist["frequencies"][:5])]


def reliability(name,population,attested=True):
    weak=name in {"door_opening","step","stair","platform"}
    strength="LOW" if population<40 or weak else "MEDIUM" if population<200 else "HIGH"
    label="LOW RELIABILITY" if strength=="LOW" else "USABLE WITH CAUTION" if strength=="MEDIUM" else "HIGH RELIABILITY"
    return {"human_sample_size":120 if attested else 0,"confirmation_rate":None,"rejection_rate":None,"reclassification_rate":None,"uncertainty_rate":None,
            "aggregate_human_sanity_check":"OK" if attested else "NOT_AVAILABLE","per_candidate_results_available":False,
            "reliability":label,"evidence_strength":strength,"population_size":population,
            "note":"Aggregate D3.1 approval; no per-candidate rates were inferred."}


def pairs(records,a,b,top=15):
    counts=Counter(); maps=defaultdict(set)
    for item in records:
        va,vb=number(item.get(a)),number(item.get(b))
        if va is None or vb is None:continue
        key=(norm(va),norm(vb)); counts[key]+=1; maps[key].add(item.get("map",""))
    return [{a:key[0],b:key[1],"frequency":count,"map_count":len(maps[key])} for key,count in counts.most_common(top)]


def grid_alignment(records):
    result={axis:{} for axis in "xyz"}
    for axis in "xyz":
        values=[]
        for item in records:
            for side in ("min","max"):
                value=number(item.get(f"bounds_{side}_{axis}"))
                if value is not None:values.append(value)
        for grid in (1,2,4,8,16,32,64):
            aligned=sum(abs(value/grid-round(value/grid))<=.01/grid for value in values)
            result[axis][str(grid)]={"aligned":aligned,"total":len(values),"percentage":aligned/len(values)*100 if values else 0}
    return result


def write(path,data): path.write_text(json.dumps(data,indent=2),encoding="utf-8")


def run_d4(d2:Path,d3:Path,d31:Path,output:Path,report_path:Path):
    attestation=json.loads((d31/"results"/"human_review_attestation.json").read_text(encoding="utf-8"))
    if attestation.get("review_outcome")!="OK" or attestation.get("critical_systematic_failures_observed") is not False:
        raise RuntimeError("D3.1 gate is not approved")
    output.mkdir(parents=True,exist_ok=True); report_path.parent.mkdir(parents=True,exist_ok=True)
    rooms_all=read_csv(d2/"room_candidates.csv"); rooms=[r for r in rooms_all if r["semantic_type"]=="ROOM_VOLUME"]
    corridors=read_csv(d2/"corridor_candidates.csv"); doors=read_csv(d2/"door_candidates.csv")
    floors=read_csv(d2/"floor_candidates.csv"); ceilings=read_csv(d2/"ceiling_candidates.csv"); walls=read_csv(d2/"wall_candidates.csv")
    classifications=read_csv(d2/"semantic_brush_classification.csv"); raw=read_csv(d2/"raw_brush_measurements.csv")
    raw_lookup={f"{r['relative_source_path']}|e{r['entity_id']}|p{r['primitive_id']}":r for r in raw}
    spatial=json.loads((d2/"spatial_connectivity.json").read_text(encoding="utf-8")); elevation=spatial["elevation_candidates"]
    steps,stairs,platforms=elevation["steps"],elevation["stairs"],elevation["platforms"]
    room_stats={"population":"campaign ROOM_VOLUME candidates","reliability":reliability("room",len(rooms)),
        "clear_height":distribution(rooms,"clear_height"),"footprint_width":distribution([{**r,"value":number(r["max_x"])-number(r["min_x"])} for r in rooms],"value"),
        "footprint_depth":distribution([{**r,"value":number(r["max_y"])-number(r["min_y"])} for r in rooms],"value"),"area":distribution(rooms,"estimated_area"),
        "aspect_ratio":distribution([{**r,"value":number(r["length"])/max(number(r["clear_width"]),1)} for r in rooms],"value"),
        "height_clusters":clusters(rooms,"clear_height"),"height_area_cooccurrence":pairs(rooms,"clear_height","estimated_area")}
    corridor_stats={"reliability":reliability("corridor",len(corridors)),"clear_width":distribution(corridors,"clear_width"),
        "clear_height":distribution(corridors,"clear_height"),"length":distribution(corridors,"length"),
        "width_height_relationship":pairs(corridors,"clear_width","clear_height"),
        "low_width_safety":{"values_at_or_below_32":sum(number(r.get("clear_width"))<=32.01 for r in corridors),"interpretation":"special cases or classifier artifacts remain possible; do not treat as baseline"}}
    resolved=[r for r in doors if number(r.get("opening_width")) is not None]
    door_stats={"door_geometry":{"samples":sum(number(r.get("width")) is not None for r in doors),"width":distribution(doors,"width"),"height":distribution(doors,"height"),"thickness":distribution(doors,"depth"),"reliability":reliability("door_geometry",len(doors))},
        "clear_opening":{"samples":len(resolved),"width":distribution(resolved,"opening_width"),"height":distribution(resolved,"opening_height"),"reliability":reliability("door_opening",len(resolved)),"limitation":"Only geometrically resolved openings; insufficient for strong campaign-wide conclusions."}}
    rise_records=[{"map":s["map"],"rise":v} for s in stairs for v in s.get("rise_increments",[])]
    stair_stats={"candidate_count":len(stairs),"reliability":reliability("stair",len(stairs)),"step_count":distribution(stairs,"step_count"),
        "rise":distribution(rise_records,"rise"),"total_rise":distribution([{**s,"value":number(s["top_z"])-number(s["bottom_z"])} for s in stairs],"value"),
        "run":{"status":"INSUFFICIENT_EVIDENCE","reason":"D2 stair grouping does not preserve step run/depth or direction."},"total_horizontal_span":{"status":"INSUFFICIENT_EVIDENCE"},"slope":{"status":"INSUFFICIENT_EVIDENCE"}}
    step_stats={"candidate_count":len(steps),"reliability":reliability("step",len(steps)),"brush_thickness":distribution(steps,"thickness"),
        "rise":{"status":"INSUFFICIENT_EVIDENCE","reason":"isolated candidate thickness is not asserted as navigable rise"},"run":{"status":"INSUFFICIENT_EVIDENCE"}}
    platform_stats={"candidate_count":len(platforms),"reliability":reliability("platform",len(platforms)),"elevation":distribution(platforms,"top_z"),"thickness":distribution(platforms,"thickness"),
        "footprint_width":distribution([{**p,"value":number(p["max_x"])-number(p["min_x"])} for p in platforms],"value"),"footprint_depth":distribution([{**p,"value":number(p["max_y"])-number(p["min_y"])} for p in platforms],"value")}
    floor_thickness_records=[]
    for item in floors:
        raw_item=raw_lookup.get(item["source_measurement_ids"])
        if raw_item:floor_thickness_records.append({"map":item["map"],"thickness":raw_item["size_z"]})
    ceiling_thickness_records=[]
    for item in ceilings:
        raw_item=raw_lookup.get(item["source_measurement_ids"])
        if raw_item:ceiling_thickness_records.append({"map":item["map"],"thickness":raw_item["size_z"]})
    thickness={"wall":distribution(walls,"thickness"),"floor":distribution(floor_thickness_records,"thickness"),"ceiling":distribution(ceiling_thickness_records,"thickness"),"trim_excluded":True,"authority":AUTHORITY}
    class_by_id={r["source_measurement_id"]:r["semantic_type"] for r in classifications}
    raw_classes=defaultdict(list)
    for item in raw:
        identity=f"{item['relative_source_path']}|e{item['entity_id']}|p{item['primitive_id']}"; kind=class_by_id.get(identity)
        if kind:raw_classes[kind].append(item)
    raw_grid=json.loads((d2/"grid_statistics.json").read_text(encoding="utf-8"))
    grids={"campaign_semantic_filter":{"STRUCTURAL":grid_alignment(raw_classes["STRUCTURAL_BRUSH"]),"DETAIL":grid_alignment(raw_classes["DETAIL_BRUSH"]),"TRIM":grid_alignment(raw_classes["TRIM_BRUSH"])},
           "raw_reference":raw_grid,"patch_control_points":{"status":"INSUFFICIENT_EVIDENCE","reason":"D1 patch output preserves bounds/grid dimensions, not every control-point coordinate."},"recommended_grid":None}
    vertical_planes=read_csv(d2/"vertical_plane_candidates.csv")
    vertical={"floor_z":distribution(floors,"z_plane"),"ceiling_z":distribution(ceilings,"z_plane"),"local_plane_z":distribution(vertical_planes,"z"),
              "room_clear_height":room_stats["clear_height"],"corridor_clear_height":corridor_stats["clear_height"],"platform_elevation":platform_stats["elevation"],
              "stair_rise":stair_stats["rise"],"deck_semantics_generated":0}
    stack=json.loads((d3/"stacked_architecture_summary.json").read_text(encoding="utf-8")); stack["reliability"]=reliability("stacked_architecture",stack["stack_candidates"]); stack["d3_1_aggregate_validation"]="OK"; stack["deck_semantics_generated"]=0
    patch_raw=read_csv(d2/"raw_patch_measurements.csv"); manifest=json.loads((d2/"dataset_manifest.json").read_text(encoding="utf-8")); campaign={r["relative_path"] for r in manifest if r["map_classification"]=="CAMPAIGN"}
    patch_campaign=[r for r in patch_raw if r["relative_source_path"] in campaign]; grid_counts=Counter((int(r["grid_width"]),int(r["grid_height"])) for r in patch_campaign); grid_maps=defaultdict(set); density=Counter()
    for r in patch_campaign:grid_maps[(int(r["grid_width"]),int(r["grid_height"]))].add(r["relative_source_path"]);density[r["relative_source_path"]]+=1
    patch_stats={"patches_analyzed":len(patch_campaign),"control_grid_frequency":[{"width":k[0],"height":k[1],"frequency":v,"map_count":len(grid_maps[k])} for k,v in grid_counts.most_common()],
                 "per_map_density":[{"map":m,"patches":c} for m,c in density.most_common()],"recommended_defaults":[]}
    relationships={"room_height_vs_area":room_stats["height_area_cooccurrence"],"corridor_width_vs_height":corridor_stats["width_height_relationship"],
                   "door_opening_vs_corridor_width":{"status":"INSUFFICIENT_EVIDENCE","reason":"D2 lacks validated direct association"},
                   "step_rise_vs_stair_run":{"status":"INSUFFICIENT_EVIDENCE"},"vertical_separation_vs_clear_height":{"separations":stack["common_vertical_separations"],"clear_heights":stack["common_clear_heights"]},
                   "multiples":{"note":"Observed frequencies include powers of two and intentional intermediate multiples; no preference inferred.","values":[8,16,32,64,96,128,144,160,168,192,256]},
                   "map_family_comparison":{"status":"INSUFFICIENT_EVIDENCE","reason":"campaign architecture-family tags remain UNKNOWN"}}
    outputs={"room_statistics.json":room_stats,"corridor_statistics.json":corridor_stats,"door_statistics.json":door_stats,"stair_statistics.json":stair_stats,
             "step_statistics.json":step_stats,"platform_statistics.json":platform_stats,"structural_thickness.json":thickness,"grid_conventions.json":grids,
             "vertical_statistics.json":vertical,"stacked_architecture_statistics.json":stack,"patch_statistics.json":patch_stats,"dimensional_relationships.json":relationships}
    for name,data in outputs.items():write(output/name,data)
    evidence=[]
    for semantic,field,dist,strength in (("ROOM","clear_height",room_stats["clear_height"],room_stats["reliability"]["evidence_strength"]),("CORRIDOR","clear_width",corridor_stats["clear_width"],corridor_stats["reliability"]["evidence_strength"]),("CORRIDOR","clear_height",corridor_stats["clear_height"],corridor_stats["reliability"]["evidence_strength"]),("DOOR_OPENING","width",door_stats["clear_opening"]["width"],"LOW"),("WALL","thickness",thickness["wall"],"HIGH")):
        for item in dist.get("frequencies",[]):evidence.append({"semantic_type":semantic,"measurement":field,**item,"confidence":strength,"human_validation_support":"AGGREGATE_D3_1_OK","distribution_percentile":None,"cluster":None,"notes":"measured distribution, not preset","authority":AUTHORITY})
    write(output/"consolidated_evidence.json",evidence)
    suitable=["Room clear-height distributions","Corridor width/height distributions","structural wall/floor/ceiling thickness","semantic grid alignment","stacked-architecture prevalence and depth","campaign patch grid frequencies"]
    insufficient=["Door clear-opening campaign conventions","Step run and isolated rise","Stair run/span/slope","map-family comparison","patch control-point alignment"]
    summary={"campaign_maps_analyzed":28,"rooms":len(rooms),"corridors":len(corridors),"door_geometry_samples":door_stats["door_geometry"]["samples"],"opening_samples":len(resolved),
             "steps":len(steps),"stairs":len(stairs),"platforms":len(platforms),"stacked_architecture":{k:stack[k] for k in ("campaign_maps_with_stacking","stack_candidates","depth_distribution","maximum_observed_local_stack_depth","irregular_footprint_stacks","large_horizontal_structures_spanning_smaller_regions","vertical_connections_detected","confidence")},
             "d3_1_gate":"APPROVED_AGGREGATE","evidence_suitable_for_dmd_profile":suitable,"insufficient_evidence":insufficient,"recommended_records":0,"dmd_deck_semantics":0,"ready_for_d5":True,
             "warning":"D4 consolidates MEASURED evidence only; D5 must decide recommendations and retain category limitations."}
    write(output/"d4_summary.json",summary)
    def top(dist,n=8):return ", ".join(f"{x['value']:g} ({x['frequency']}, {x['map_count']} maps)" for x in dist["frequencies"][:n]) or "insufficient evidence"
    report=f'''# Doom 3 Dimensional Study — D4\n\nD4 consolidates campaign `MEASURED` evidence after an aggregate D3.1 sanity-review approval. It does not generate DMD presets or Deck semantics. Per-candidate human rates remain unavailable because the browser review JSONL was not exported.\n\n## Evidence overview\n\n| Population | Count | Reliability | Evidence |\n|---|---:|---|---|\n| Rooms | {len(rooms)} | {room_stats['reliability']['reliability']} | {room_stats['reliability']['evidence_strength']} |\n| Corridors | {len(corridors)} | {corridor_stats['reliability']['reliability']} | {corridor_stats['reliability']['evidence_strength']} |\n| Door openings | {len(resolved)} | {door_stats['clear_opening']['reliability']['reliability']} | LOW |\n| Stairs | {len(stairs)} | {stair_stats['reliability']['reliability']} | LOW |\n| Stacked architecture | {stack['stack_candidates']} | {stack['reliability']['reliability']} | {stack['reliability']['evidence_strength']} |\n\n## Rooms\n\nClear-height modes: {top(room_stats['clear_height'])}. Median {room_stats['clear_height']['statistics']['median']:g}; P25/P75 {room_stats['clear_height']['statistics']['p25']:g}/{room_stats['clear_height']['statistics']['p75']:g}. Mode records retain map coverage so map-local repetition is not mistaken for a global convention.\n\n## Corridors\n\nWidth modes: {top(corridor_stats['clear_width'])}. Height modes: {top(corridor_stats['clear_height'])}. Values at or below 32 DU remain questionable special cases rather than baseline evidence.\n\n## Doors\n\nDoor geometry and clear openings are separate populations. {door_stats['door_geometry']['samples']} entities have measurable geometry; only {len(resolved)} openings were resolved, so opening evidence is weak.\n\n## Steps, stairs, and platforms\n\nStep brush thickness is reported but is not relabeled as navigable rise. Stair rise increments and counts are measured; run, span, and slope remain insufficient because D2 did not preserve them. Platform results remain usable only with caution.\n\n## Structural thickness and grids\n\nWall thickness modes: {top(thickness['wall'])}. Floor thickness modes: {top(thickness['floor'])}. Ceiling thickness modes: {top(thickness['ceiling'])}. Grid alignment is recomputed separately for STRUCTURAL, DETAIL, and TRIM geometry across X/Y/Z; no DMD grid is selected.\n\n## Vertical and stacked architecture\n\nStacked architecture appears in {stack['campaign_maps_with_stacking']}/28 campaign maps with {stack['stack_candidates']} candidates and maximum observed local depth {stack['maximum_observed_local_stack_depth']}. These are `SPATIAL_LAYER`/`STACK_DEPTH` observations, not evidence that Doom 3 uses DMD Decks.\n\n## Patches\n\n{len(patch_campaign)} campaign patches were confirmed. Dominant control grids: {', '.join(f"{x['width']}×{x['height']} ({x['frequency']}, {x['map_count']} maps)" for x in patch_stats['control_grid_frequency'][:8])}. No defaults are inferred.\n\n## Limitations\n\n- D3.1 supplied aggregate approval but no per-record exported states, so confirmation/rejection rates are unavailable.\n- Door opening, Step run, Stair run/span/slope, family comparisons, and patch control-point alignment remain insufficient.\n- D2 volume bounds approximate spatial occupancy; outliers and low-confidence candidates remain visible.\n\n## D5 boundary\n\nEvidence suitable to inform a future profile: {', '.join(suitable)}. Insufficient categories: {', '.join(insufficient)}. D4 generated zero `RECOMMENDED` records and zero Deck semantics.\n'''
    report_path.write_text(report,encoding="utf-8")
    return summary


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--d2-analysis",type=Path,required=True);parser.add_argument("--d3-analysis",type=Path,required=True);parser.add_argument("--d3-1-review",type=Path,required=True);parser.add_argument("--output",type=Path,required=True);parser.add_argument("--report",type=Path,required=True)
    args=parser.parse_args(argv);print(json.dumps(run_d4(args.d2_analysis.resolve(),args.d3_analysis.resolve(),args.d3_1_review.resolve(),args.output.resolve(),args.report.resolve()),indent=2))


if __name__=="__main__":main()
