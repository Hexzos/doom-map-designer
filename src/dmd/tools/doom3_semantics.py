"""D2 candidate-level semantic reconstruction over immutable D0/D1 outputs."""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
import json
from math import hypot
from pathlib import Path
import re

from dmd.tools.doom3_study import frequency, numeric_stats, parse_entity_spawnargs


CONFIDENCE = ("HIGH", "MEDIUM", "LOW", "REVIEW_REQUIRED")
TOLERANCE = 0.01


def normalized(value: float):
    nearest = round(value)
    return nearest if abs(value - nearest) <= TOLERANCE else round(value, 3)


def measurement_id(item):
    return f"{item['relative_source_path']}|e{item['entity_id']}|p{item['primitive_id']}"


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_csv(path, records, fields):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fields, extrasaction="ignore"); writer.writeheader(); writer.writerows(records)


def numberize(item):
    result = dict(item)
    for key in ("entity_id", "primitive_id", "plane_count"):
        result[key] = int(result[key])
    for key in ("bounds_min_x","bounds_min_y","bounds_min_z","bounds_max_x","bounds_max_y","bounds_max_z",
                "size_x","size_y","size_z","center_x","center_y","center_z"):
        result[key] = float(result[key])
    result["source_measurement_id"] = measurement_id(result)
    return result


def orientation(item):
    x, y, z = item["size_x"], item["size_y"], item["size_z"]
    if item["plane_count"] != 6:
        return "SLOPED_OR_IRREGULAR"
    if z <= min(x, y) * .25 and z <= 64: return "HORIZONTAL"
    if x <= min(y, z) * .25 and x <= 64: return "VERTICAL_X"
    if y <= min(x, z) * .25 and y <= 64: return "VERTICAL_Y"
    return "IRREGULAR"


def classify_brush(item, map_extent):
    sizes = sorted((item["size_x"], item["size_y"], item["size_z"]))
    orient = orientation(item); evidence = [f"orientation={orient}"]
    diagnostics = ["material signal unavailable in D0 raw schema"]
    peripheral = any(abs(item[f"center_{axis}"] - map_extent[axis]) > map_extent[f"span_{axis}"] * .42 for axis in "xyz")
    if item["entity_id"] != 0:
        kind, confidence = "DETAIL_BRUSH", "MEDIUM"
        evidence.append("entity-owned primitive")
    elif sizes[2] >= 4096:
        kind, confidence = "SEALING_BRUSH", "MEDIUM" if peripheral else "LOW"
        evidence.append("large worldspawn extent")
        if peripheral: evidence.append("peripheral to measured map bounds")
        else: diagnostics.append("large geometry requires occupancy review before sealing classification")
    elif orient in {"HORIZONTAL", "VERTICAL_X", "VERTICAL_Y"} and sizes[1] >= 128:
        kind, confidence = "STRUCTURAL_BRUSH", "MEDIUM"
        evidence.extend(("worldspawn ownership", "thin axis surface with two substantial dimensions"))
    elif sizes[0] <= 8 and sizes[2] <= 512:
        kind, confidence = "TRIM_BRUSH", "LOW"
        evidence.extend(("thin primitive", "limited spatial extent"))
    elif sizes[0] <= 32 and sizes[1] <= 256 and sizes[2] <= 512:
        kind, confidence = "DETAIL_BRUSH", "LOW"
        evidence.append("thin compact worldspawn primitive")
    elif item["entity_id"] == 0 and sizes[1] >= 64:
        kind, confidence = "STRUCTURAL_BRUSH", "MEDIUM" if orient != "IRREGULAR" else "LOW"
        evidence.extend(("worldspawn ownership", "two substantial dimensions"))
    else:
        kind, confidence = "UNKNOWN", "REVIEW_REQUIRED"
        evidence.append("insufficient multi-signal evidence")
    return kind, confidence, orient, evidence, diagnostics


def contains_xy(bounds, x, y, margin=0):
    return bounds[0]-margin <= x <= bounds[2]+margin and bounds[1]-margin <= y <= bounds[3]+margin


def overlap_xy(a, b):
    width = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    depth = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return width * depth


def bounds2(item): return (item["bounds_min_x"], item["bounds_min_y"], item["bounds_max_x"], item["bounds_max_y"])


def origin(spawnargs):
    values = re.findall(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)", spawnargs.get("origin", ""))
    return tuple(float(value) for value in values[:3]) if len(values) >= 3 else None


def confidence_counts(records): return dict(Counter(item["confidence"] for item in records))


def mode_values(records, field):
    values = [float(item[field]) for item in records if item.get(field) not in (None, "") and item["confidence"] in {"HIGH","MEDIUM"}]
    return {"statistics": numeric_stats(values), "frequencies": frequency(values, 25)}


def run_d2(dataset_root: Path, analysis_dir: Path):
    manifest = json.loads((analysis_dir/"dataset_manifest.json").read_text(encoding="utf-8"))
    campaign = {item["relative_path"] for item in manifest if item["map_classification"] == "CAMPAIGN"}
    all_brushes = [numberize(item) for item in read_csv(analysis_dir/"raw_brush_measurements.csv")]
    brushes = [item for item in all_brushes if item["relative_source_path"] in campaign]
    patches = [item for item in read_csv(analysis_dir/"raw_patch_measurements.csv")]
    map_brushes = defaultdict(list)
    for item in brushes: map_brushes[item["relative_source_path"]].append(item)
    extents = {}
    for map_id, items in map_brushes.items():
        extents[map_id] = {}
        for axis in "xyz":
            low, high = min(item[f"bounds_min_{axis}"] for item in items), max(item[f"bounds_max_{axis}"] for item in items)
            extents[map_id][axis], extents[map_id][f"span_{axis}"] = (low+high)/2, max(high-low, 1)

    entities, entity_origins = {}, defaultdict(list)
    for relative in sorted(campaign):
        try: entities[relative] = parse_entity_spawnargs(dataset_root/Path(relative))
        except Exception: entities[relative] = []
        for entity_id, spawnargs in enumerate(entities[relative]):
            point = origin(spawnargs)
            if point: entity_origins[relative].append((entity_id, spawnargs.get("classname","<missing>"), point))

    classifications, review = [], []
    structural_by_map, walls_by_map = defaultdict(list), defaultdict(list)
    floors, ceilings, walls = [], [], []
    for item in brushes:
        kind, confidence, orient, evidence, diagnostics = classify_brush(item, extents[item["relative_source_path"]])
        record = {"source_measurement_id": item["source_measurement_id"], "map": item["relative_source_path"],
                  "entity_id": item["entity_id"], "primitive_id": item["primitive_id"], "semantic_type": kind,
                  "orientation": orient, "confidence": confidence, "evidence": "; ".join(evidence),
                  "diagnostics": "; ".join(diagnostics)}
        classifications.append(record)
        if kind == "STRUCTURAL_BRUSH": structural_by_map[item["relative_source_path"]].append(item)
        if kind == "SEALING_BRUSH": review.append({"priority":"MEDIUM","map":item["relative_source_path"],"semantic_type":kind,
            "candidate_id":item["source_measurement_id"],"reason":"possible sealing geometry","approximate_xyz":f"{item['center_x']} {item['center_y']} {item['center_z']}"})
        if kind != "STRUCTURAL_BRUSH": continue
        source = item["source_measurement_id"]; map_id = item["relative_source_path"]
        b = bounds2(item)
        support_above = sum(contains_xy(b,*point[:2]) and 0 <= point[2]-item["bounds_max_z"] <= 128 for _,_,point in entity_origins[map_id])
        support_below = sum(contains_xy(b,*point[:2]) and 0 <= item["bounds_min_z"]-point[2] <= 512 for _,_,point in entity_origins[map_id])
        common = {"map":map_id,"source_measurement_ids":source,"min_x":b[0],"min_y":b[1],"max_x":b[2],"max_y":b[3],
                  "confidence":"MEDIUM" if support_above or support_below else "LOW",
                  "evidence":"horizontal structural world brush; entity spatial support" if support_above or support_below else "horizontal structural world brush",
                  "diagnostics":"candidate surface; face-level material unavailable"}
        if orient == "HORIZONTAL":
            floors.append({**common,"candidate_id":f"floor:{source}","z_plane":item["bounds_max_z"],"entity_support":support_above})
            ceilings.append({**common,"candidate_id":f"ceiling:{source}","z_plane":item["bounds_min_z"],"entity_support":support_below})
        elif orient in {"VERTICAL_X","VERTICAL_Y"}:
            wall = {"candidate_id":f"wall:{source}","map":map_id,"source_measurement_ids":source,
                    "axis":"X" if orient=="VERTICAL_X" else "Y", "min_x":b[0],"min_y":b[1],"max_x":b[2],"max_y":b[3],
                    "bottom_z":item["bounds_min_z"],"top_z":item["bounds_max_z"],
                    "thickness":item["size_x"] if orient=="VERTICAL_X" else item["size_y"],"confidence":confidence,
                    "evidence":"vertical structural world brush","diagnostics":"surface side remains inferred from brush bounds"}
            walls.append(wall); walls_by_map[map_id].append(wall)

    # Map-local plane candidates retain coarse XY clustering rather than merging equal-Z areas globally.
    plane_groups = defaultdict(lambda: {"floor":[],"ceiling":[]})
    for role, records in (("floor",floors),("ceiling",ceilings)):
        for item in records:
            cx, cy = (item["min_x"]+item["max_x"])/2, (item["min_y"]+item["max_y"])/2
            key = (item["map"], normalized(float(item["z_plane"])), round(cx/1024), round(cy/1024))
            plane_groups[key][role].append(item)
    vertical_planes = []
    for (map_id,z,cx,cy), grouped in plane_groups.items():
        entity_support = sum(1 for _,_,point in entity_origins[map_id] if abs(point[2]-float(z)) <= 128 and round(point[0]/1024)==cx and round(point[1]/1024)==cy)
        support = len(grouped["floor"])+len(grouped["ceiling"])
        vertical_planes.append({"candidate_id":f"plane:{map_id}:{z}:{cx}:{cy}","map":map_id,"z":z,"cluster_x":cx,"cluster_y":cy,
            "supporting_floor_count":len(grouped["floor"]),"supporting_ceiling_count":len(grouped["ceiling"]),"entity_support":entity_support,
            "confidence":"HIGH" if support>=4 and entity_support else "MEDIUM" if support>=2 else "LOW",
            "evidence":"map-local XY/Z surface cluster","diagnostics":"not a Deck interpretation"})

    # Conservative elevation semantics. These remain reviewable candidates and do
    # not imply traversability, a Deck, or a production dimensional preset.
    measurement_lookup = {item["source_measurement_id"]: item for item in brushes}
    platforms, steps = [], []
    for floor in floors:
        source = measurement_lookup[floor["source_measurement_ids"]]
        short_side = min(source["size_x"], source["size_y"])
        long_side = max(source["size_x"], source["size_y"])
        thickness = source["size_z"]
        common = {
            "candidate_id": "", "map": floor["map"],
            "source_measurement_ids": floor["source_measurement_ids"],
            "min_x": floor["min_x"], "min_y": floor["min_y"],
            "max_x": floor["max_x"], "max_y": floor["max_y"],
            "top_z": floor["z_plane"], "thickness": thickness,
            "confidence": "MEDIUM" if floor["entity_support"] else "LOW",
            "diagnostics": "candidate from brush proportions and local elevation; traversal unverified",
        }
        if 4 <= thickness <= 32 and 64 <= short_side <= 256 and long_side <= 512:
            steps.append({**common, "candidate_id": f"step:{floor['source_measurement_ids']}",
                          "semantic_type": "STEP_CANDIDATE",
                          "evidence": "thin compact horizontal structural surface"})
        elif 4 <= thickness <= 64 and short_side >= 256 and long_side <= 2048:
            platforms.append({**common, "candidate_id": f"platform:{floor['source_measurement_ids']}",
                              "semantic_type": "PLATFORM_CANDIDATE",
                              "evidence": "raised-capable horizontal structural surface with platform-like proportions"})

    # A stair candidate requires a spatially local run of at least three distinct
    # step elevations with plausible increments. It is deliberately not called a
    # staircase until assisted review confirms adjacency and traversal intent.
    step_groups = defaultdict(list)
    for item in steps:
        cx = (item["min_x"] + item["max_x"]) / 2
        cy = (item["min_y"] + item["max_y"]) / 2
        step_groups[(item["map"], int(cx // 512), int(cy // 512))].append(item)
    stairs = []
    for (map_id, cx, cy), items in step_groups.items():
        ordered_z = sorted({float(item["top_z"]) for item in items})
        increments = [b - a for a, b in zip(ordered_z, ordered_z[1:])]
        plausible = [value for value in increments if 4 <= value <= 32]
        if len(ordered_z) < 3 or len(plausible) < 2:
            continue
        members = [item for item in items if float(item["top_z"]) in ordered_z]
        stairs.append({
            "candidate_id": f"stair:{map_id}:{cx}:{cy}:{normalized(ordered_z[0])}",
            "map": map_id, "semantic_type": "STAIR_CANDIDATE",
            "source_measurement_ids": ";".join(item["source_measurement_ids"] for item in members),
            "step_candidate_ids": [item["candidate_id"] for item in members],
            "bottom_z": ordered_z[0], "top_z": ordered_z[-1],
            "step_count": len(ordered_z), "rise_increments": [normalized(value) for value in increments],
            "confidence": "MEDIUM" if len(plausible) == len(increments) else "LOW",
            "evidence": "local sequence of compact horizontal surfaces at successive elevations",
            "diagnostics": "candidate grouping; adjacency, direction, and traversability require D3 review",
        })

    # Door geometry and plausible wall coincidence.
    brushes_by_entity = defaultdict(list)
    for item in brushes: brushes_by_entity[(item["relative_source_path"],item["entity_id"])].append(item)
    doors = []
    for map_id, spawnargs_list in entities.items():
        for entity_id, spawnargs in enumerate(spawnargs_list):
            if spawnargs.get("classname") != "func_door": continue
            owned = brushes_by_entity[(map_id,entity_id)]; point = origin(spawnargs)
            geometry = None
            if owned:
                geometry = {f"min_{axis}":min(item[f"bounds_min_{axis}"] for item in owned) for axis in "xyz"} | \
                           {f"max_{axis}":max(item[f"bounds_max_{axis}"] for item in owned) for axis in "xyz"}
            if geometry:
                sx,sy,sz = (geometry[f"max_{a}"]-geometry[f"min_{a}"] for a in "xyz")
                orient = "X" if sx <= sy else "Y"; width = sy if orient=="X" else sx; depth = sx if orient=="X" else sy
                nearby = [wall for wall in walls_by_map[map_id] if wall["axis"]==orient and
                          overlap_xy((geometry["min_x"],geometry["min_y"],geometry["max_x"],geometry["max_y"]),
                                     (wall["min_x"]-64,wall["min_y"]-64,wall["max_x"]+64,wall["max_y"]+64)) > 0 and
                          wall["bottom_z"] <= geometry["max_z"] and wall["top_z"] >= geometry["min_z"]]
                confidence = "HIGH" if len(nearby)==1 else "REVIEW_REQUIRED" if len(nearby)>1 else "MEDIUM"
                opening_width, opening_height = (width, sz) if nearby else (None,None)
                evidence = "func_door; entity brush bounds" + ("; coincident structural wall" if nearby else "")
            else:
                sx=sy=sz=width=depth=opening_width=opening_height=None; orient="UNKNOWN"; nearby=[]; confidence="LOW"; evidence="func_door; no measurable owned brush"
            record = {"candidate_id":f"door:{map_id}:e{entity_id}","map":map_id,"entity_id":entity_id,"classname":"func_door",
                "origin_x":point[0] if point else None,"origin_y":point[1] if point else None,"origin_z":point[2] if point else None,
                "width":width,"height":sz,"depth":depth,"opening_width":opening_width,"opening_height":opening_height,
                "bottom_z":geometry["min_z"] if geometry else None,"top_z":geometry["max_z"] if geometry else None,"orientation":orient,
                "confidence":confidence,"source_measurement_ids":";".join(item["source_measurement_id"] for item in owned),
                "evidence":evidence,"diagnostics":"opening bounds are correlated candidates, not CSG clearance"}
            doors.append(record)
            if confidence in {"LOW","REVIEW_REQUIRED"}: review.append({"priority":"HIGH","map":map_id,"semantic_type":"DOOR_OPENING",
                "candidate_id":record["candidate_id"],"reason":"unresolved or ambiguous door opening","approximate_xyz":" ".join(map(str,point)) if point else ""})

    # Pair plausible horizontal surfaces; walls and occupation decide confidence/type.
    ceiling_buckets = defaultdict(list)
    for ceiling in ceilings:
        cx,cy=(ceiling["min_x"]+ceiling["max_x"])/2,(ceiling["min_y"]+ceiling["max_y"])/2
        ceiling_buckets[(ceiling["map"],round(cx/512),round(cy/512))].append(ceiling)
    rooms, corridors, ambiguous = [], [], []
    door_points = defaultdict(list)
    for door in doors:
        if door["origin_x"] is not None: door_points[door["map"]].append((door["origin_x"],door["origin_y"]))
    for floor in floors:
        if floor["confidence"] == "LOW": continue
        cx,cy=(floor["min_x"]+floor["max_x"])/2,(floor["min_y"]+floor["max_y"])/2
        candidates=[]
        for dx in (-1,0,1):
            for dy in (-1,0,1): candidates.extend(ceiling_buckets[(floor["map"],round(cx/512)+dx,round(cy/512)+dy)])
        area=max((floor["max_x"]-floor["min_x"])*(floor["max_y"]-floor["min_y"]),1)
        candidates=[item for item in candidates if 64 <= float(item["z_plane"])-float(floor["z_plane"]) <= 1024 and
                    overlap_xy((floor["min_x"],floor["min_y"],floor["max_x"],floor["max_y"]),
                               (item["min_x"],item["min_y"],item["max_x"],item["max_y"]))/area >= .25]
        if not candidates: continue
        ceiling=min(candidates,key=lambda item:float(item["z_plane"])-float(floor["z_plane"]))
        bounds=(max(floor["min_x"],ceiling["min_x"]),max(floor["min_y"],ceiling["min_y"]),
                min(floor["max_x"],ceiling["max_x"]),min(floor["max_y"],ceiling["max_y"]))
        nearby_walls=[wall for wall in walls_by_map[floor["map"]] if wall["bottom_z"] <= float(floor["z_plane"])+32 and
                      wall["top_z"] >= float(ceiling["z_plane"])-32 and overlap_xy(bounds,(wall["min_x"]-64,wall["min_y"]-64,wall["max_x"]+64,wall["max_y"]+64))>0]
        entity_support=sum(contains_xy(bounds,*point[:2]) and floor["z_plane"]-32 <= point[2] <= ceiling["z_plane"] for _,_,point in entity_origins[floor["map"]])
        door_support=sum(contains_xy(bounds,*point,64) for point in door_points[floor["map"]])
        width,depth=bounds[2]-bounds[0],bounds[3]-bounds[1]
        if min(width,depth)<=0: continue
        ratio=max(width,depth)/min(width,depth); wall_count=len(nearby_walls)
        confidence="HIGH" if wall_count>=3 and entity_support else "MEDIUM" if wall_count>=2 and (entity_support or door_support) else "LOW"
        semantic="CORRIDOR_VOLUME" if ratio>=3 and wall_count>=2 and (door_support or entity_support) else "ROOM_VOLUME" if ratio<3 and wall_count>=2 else "ROOM_OR_CORRIDOR"
        record={"candidate_id":f"volume:{floor['candidate_id']}","map":floor["map"],"semantic_type":semantic,
            "source_measurement_ids":f"{floor['source_measurement_ids']};{ceiling['source_measurement_ids']}",
            "min_x":bounds[0],"min_y":bounds[1],"max_x":bounds[2],"max_y":bounds[3],"floor_z":floor["z_plane"],"ceiling_z":ceiling["z_plane"],
            "clear_height":float(ceiling["z_plane"])-float(floor["z_plane"]),"estimated_area":width*depth,
            "clear_width":min(width,depth),"length":max(width,depth),"opening_count":door_support,"wall_support":wall_count,
            "entity_support":entity_support,"confidence":confidence,"evidence":"paired floor/ceiling; wall enclosure; entity/door support",
            "diagnostics":"bounding-box volume approximation; no exact BSP reconstruction"}
        if semantic=="CORRIDOR_VOLUME": corridors.append(record)
        elif semantic=="ROOM_VOLUME": rooms.append(record)
        else:
            ambiguous.append(record); review.append({"priority":"HIGH","map":floor["map"],"semantic_type":semantic,
                "candidate_id":record["candidate_id"],"reason":"insufficient enclosure evidence","approximate_xyz":f"{cx} {cy} {floor['z_plane']}"})

    # Analysis-only connectivity: doors connect the nearest two candidate volumes by XY center.
    volumes=rooms+corridors+ambiguous; by_map_volumes=defaultdict(list)
    for item in volumes: by_map_volumes[item["map"]].append(item)
    edges=[]
    for door in doors:
        if door["origin_x"] is None: continue
        ranked=sorted(by_map_volumes[door["map"]],key=lambda item:hypot((item["min_x"]+item["max_x"])/2-door["origin_x"],(item["min_y"]+item["max_y"])/2-door["origin_y"]))[:2]
        if len(ranked)==2: edges.append({"edge_id":door["candidate_id"],"type":"DOOR_CANDIDATE","from":ranked[0]["candidate_id"],"to":ranked[1]["candidate_id"],"confidence":door["confidence"]})

    campaign_patches=[item for item in patches if item["relative_source_path"] in campaign]
    grids=Counter((int(item["grid_width"]),int(item["grid_height"])) for item in campaign_patches)
    patches_per_map=Counter(item["relative_source_path"] for item in campaign_patches)
    patch_conventions={"patches_analyzed":len(campaign_patches),"control_grids":[{"width":w,"height":h,"count":count} for (w,h),count in grids.most_common()],
        "per_map_density":[{"map":map_id,"patches":count} for map_id,count in patches_per_map.most_common()],
        "note":"Patch bounds are not mixed with navigable volume dimensions."}
    stats={"semantic_brushes":dict(Counter(item["semantic_type"] for item in classifications)),
        "surface_counts":{"floors":len(floors),"ceilings":len(ceilings),"walls":len(walls)},
        "elevation_candidate_counts":{"platforms":len(platforms),"steps":len(steps),"stairs":len(stairs)},
        "platform_confidence":confidence_counts(platforms),"step_confidence":confidence_counts(steps),"stair_confidence":confidence_counts(stairs),
        "door_confidence":confidence_counts(doors),"room_confidence":confidence_counts(rooms),"corridor_confidence":confidence_counts(corridors),
        "ambiguous_count":len(ambiguous),"room_clear_height":mode_values(rooms,"clear_height"),
        "corridor_clear_width":mode_values(corridors,"clear_width"),"corridor_clear_height":mode_values(corridors,"clear_height"),
        "door_geometry_width":mode_values(doors,"width"),"door_geometry_height":mode_values(doors,"height"),
        "door_opening_width":mode_values(doors,"opening_width"),"door_opening_height":mode_values(doors,"opening_height"),
        "confidence_total":dict(Counter(item["confidence"] for item in classifications+floors+ceilings+walls+doors+volumes))}
    summary={"campaign_maps_analyzed":len(campaign),"semantic_brush_classification":stats["semantic_brushes"],
        "floors":len(floors),"ceilings":len(ceilings),"walls":len(walls),"func_door_analyzed":len(doors),"door_candidates":len(doors),
        "door_openings_resolved":sum(item["opening_width"] is not None for item in doors),"rooms":len(rooms),"corridors":len(corridors),"ambiguous":len(ambiguous),
        "platform_candidates":len(platforms),"step_candidates":len(steps),"stair_candidates":len(stairs),
        "vertical_plane_candidates":len(vertical_planes),"patches_analyzed":len(campaign_patches),"recommended_records":0,
        "no_deck_interpretation":True,"methodological_warning":"All records are candidates; D3 review is required before semantic statistics become authoritative."}

    common_surface=["candidate_id","map","source_measurement_ids","min_x","min_y","max_x","max_y","z_plane","confidence","evidence","diagnostics","entity_support"]
    write_csv(analysis_dir/"semantic_brush_classification.csv",classifications,["source_measurement_id","map","entity_id","primitive_id","semantic_type","orientation","confidence","evidence","diagnostics"])
    write_csv(analysis_dir/"floor_candidates.csv",floors,common_surface)
    write_csv(analysis_dir/"ceiling_candidates.csv",ceilings,common_surface)
    write_csv(analysis_dir/"wall_candidates.csv",walls,["candidate_id","map","source_measurement_ids","axis","min_x","min_y","max_x","max_y","bottom_z","top_z","thickness","confidence","evidence","diagnostics"])
    write_csv(analysis_dir/"vertical_plane_candidates.csv",vertical_planes,["candidate_id","map","z","cluster_x","cluster_y","supporting_floor_count","supporting_ceiling_count","entity_support","confidence","evidence","diagnostics"])
    write_csv(analysis_dir/"door_candidates.csv",doors,["candidate_id","map","entity_id","classname","origin_x","origin_y","origin_z","width","height","depth","opening_width","opening_height","bottom_z","top_z","orientation","confidence","source_measurement_ids","evidence","diagnostics"])
    volume_fields=["candidate_id","map","semantic_type","source_measurement_ids","min_x","min_y","max_x","max_y","floor_z","ceiling_z","clear_height","estimated_area","clear_width","length","opening_count","wall_support","entity_support","confidence","evidence","diagnostics"]
    write_csv(analysis_dir/"room_candidates.csv",rooms+ambiguous,volume_fields)
    write_csv(analysis_dir/"corridor_candidates.csv",corridors,volume_fields)
    write_csv(analysis_dir/"semantic_review_queue.csv",review,["priority","map","semantic_type","candidate_id","reason","approximate_xyz"])
    (analysis_dir/"spatial_connectivity.json").write_text(json.dumps({"nodes":volumes,"edges":edges,
        "elevation_candidates":{"platforms":platforms,"steps":steps,"stairs":stairs}},indent=2),encoding="utf-8")
    (analysis_dir/"patch_conventions.json").write_text(json.dumps(patch_conventions,indent=2),encoding="utf-8")
    (analysis_dir/"semantic_statistics.json").write_text(json.dumps(stats,indent=2),encoding="utf-8")
    (analysis_dir/"d2_summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    return summary


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--doom3-data",type=Path,required=True)
    parser.add_argument("--analysis",type=Path,required=True)
    args=parser.parse_args(argv)
    print(json.dumps(run_d2(args.doom3_data.resolve(),args.analysis.resolve()),indent=2))


if __name__=="__main__": main()
