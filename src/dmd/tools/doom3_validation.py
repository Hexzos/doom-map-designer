"""D3 assisted validation over immutable D2 semantic candidates."""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path


SEED = "dmd-doom3-d3-v1"
STATES = {"UNREVIEWED", "CONFIRMED", "REJECTED", "RECLASSIFIED", "UNCERTAIN"}
SAMPLE_LIMITS = {
    "room": 60, "corridor": 60, "ambiguous": 70, "door": 140,
    "platform": 60, "step": 100, "stair": None, "vertical": 90, "unknown": 90,
}
DIMENSIONAL_FIELDS = {"room":"clear_height","corridor":"clear_width","ambiguous":"clear_height","door":"opening_width",
                      "platform":"thickness","step":"thickness","stair":"step_count","vertical":"z","unknown":"size_z"}


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.write_text("".join(json.dumps(item, sort_keys=True) + "\n" for item in records), encoding="utf-8")


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def stable_key(record: dict, seed: str = SEED) -> str:
    identity = record.get("candidate_id") or record.get("source_measurement_id") or json.dumps(record, sort_keys=True)
    return hashlib.sha256(f"{seed}|{identity}".encode()).hexdigest()


def deterministic_sample(records: list[dict], limit: int | None, strata: tuple[str, ...], seed: str = SEED) -> list[dict]:
    """Cover every available stratum once, then fill reproducibly by hash."""
    ordered = sorted(records, key=lambda item: stable_key(item, seed))
    if limit is None or limit >= len(ordered):
        return ordered
    chosen, seen = [], set()
    for field in strata:
        groups = defaultdict(list)
        for item in ordered:
            groups[str(item.get(field, "<missing>"))].append(item)
        for key in sorted(groups):
            item = groups[key][0]
            identity = item.get("candidate_id") or item.get("source_measurement_id")
            if identity not in seen and len(chosen) < limit:
                chosen.append(item); seen.add(identity)
    for item in ordered:
        identity = item.get("candidate_id") or item.get("source_measurement_id")
        if identity not in seen and len(chosen) < limit:
            chosen.append(item); seen.add(identity)
    return chosen


def validate_record(record: dict) -> None:
    required = {"validation_id", "candidate_type", "d2_classification", "d2_confidence",
                "source_reference", "validation_state", "original_class"}
    missing = required - set(record)
    if missing:
        raise ValueError(f"missing validation fields: {sorted(missing)}")
    if record["validation_state"] not in STATES:
        raise ValueError(f"invalid validation state: {record['validation_state']}")
    if record["validation_state"] == "RECLASSIFIED" and not record.get("new_class"):
        raise ValueError("RECLASSIFIED requires new_class")
    if record["validation_state"] != "RECLASSIFIED" and record.get("new_class"):
        raise ValueError("new_class is only valid for RECLASSIFIED")


def transition_validation(record: dict, state: str, *, new_class: str = "", reason: str = "", notes: str = "") -> dict:
    updated = deepcopy(record)
    updated.update(validation_state=state, new_class=new_class, review_reason=reason, review_notes=notes)
    validate_record(updated)
    return updated


def review_metrics(records: list[dict]) -> dict:
    counts = Counter(item["validation_state"] for item in records)
    reviewed = sum(counts[state] for state in STATES - {"UNREVIEWED"})
    output = {"sample_size": len(records), "reviewed": reviewed}
    for state in ("CONFIRMED", "REJECTED", "RECLASSIFIED", "UNCERTAIN", "UNREVIEWED"):
        output[state.lower()] = counts[state]
    for state, name in (("CONFIRMED", "confirmation_rate"), ("REJECTED", "rejection_rate"),
                        ("RECLASSIFIED", "reclassification_rate"), ("UNCERTAIN", "uncertainty_rate")):
        output[name] = counts[state] / reviewed if reviewed else None
    return output


def grouped_metrics(records: list[dict], field: str) -> dict:
    groups = defaultdict(list)
    for item in records:
        groups[str(item.get(field, "<missing>"))].append(item)
    return {key: review_metrics(value) for key, value in sorted(groups.items())}


def floats(record: dict, fields: tuple[str, ...]) -> dict:
    output = {}
    for field in fields:
        try: output[field] = float(record[field])
        except (KeyError, TypeError, ValueError): pass
    return output


def review_record(kind: str, item: dict, source_file: str) -> dict:
    candidate_id = item.get("candidate_id", item.get("source_measurement_id", "unknown"))
    geometry = floats(item, ("min_x", "min_y", "max_x", "max_y", "floor_z", "ceiling_z", "z_plane",
                              "bottom_z", "top_z", "width", "height", "depth", "clear_width", "clear_height",
                              "opening_width", "opening_height", "length", "estimated_area", "thickness", "center_x", "center_y", "center_z",
                              "size_x", "size_y", "size_z"))
    bounds = None
    if all(key in geometry for key in ("min_x", "min_y", "max_x", "max_y")):
        bounds = {key: geometry[key] for key in ("min_x", "min_y", "max_x", "max_y")}
        if "floor_z" in geometry: bounds.update(min_z=geometry["floor_z"])
        if "ceiling_z" in geometry: bounds.update(max_z=geometry["ceiling_z"])
    return {
        "validation_id": f"d3:{kind}:{candidate_id}", "candidate_type": kind.upper(),
        "map_name": item.get("map", ""), "entity_id": item.get("entity_id", ""),
        "primitive_id": item.get("primitive_id", ""), "candidate_id": candidate_id,
        "d2_classification": item.get("semantic_type", kind.upper()),
        "d2_confidence": item.get("confidence", "REVIEW_REQUIRED"),
        "original_class": item.get("semantic_type", kind.upper()), "new_class": "",
        "validation_state": "UNREVIEWED", "review_reason": "", "review_notes": "",
        "bounding_box": bounds, "dimensions_and_z": geometry,
        "orientation": item.get("orientation", item.get("axis", "UNKNOWN")),
        "material_semantics": "UNAVAILABLE_IN_D1_BRUSH_SCHEMA",
        "entity_classname": item.get("classname", ""), "entity_name": "", "parent_entity": "",
        "neighbor_context": {key: item[key] for key in ("opening_count", "wall_support", "entity_support", "supporting_floor_count", "supporting_ceiling_count") if key in item},
        "d2_reason": item.get("evidence", ""), "d2_diagnostics": item.get("diagnostics", ""),
        "source_measurement_ids": item.get("source_measurement_ids", item.get("source_measurement_id", "")),
        "source_reference": {"file": source_file, "record_id": candidate_id},
        "review_hypotheses": [],
    }


def overlap(a: dict, b: dict) -> dict:
    width = max(0.0, min(float(a["max_x"]), float(b["max_x"])) - max(float(a["min_x"]), float(b["min_x"])))
    depth = max(0.0, min(float(a["max_y"]), float(b["max_y"])) - max(float(a["min_y"]), float(b["min_y"])))
    intersection = width * depth
    area_a = max((float(a["max_x"])-float(a["min_x"]))*(float(a["max_y"])-float(a["min_y"])), 1.0)
    area_b = max((float(b["max_x"])-float(b["min_x"]))*(float(b["max_y"])-float(b["min_y"])), 1.0)
    union = area_a + area_b - intersection
    return {"intersection_area": intersection, "overlap_smaller": intersection/min(area_a, area_b),
            "overlap_larger": intersection/max(area_a, area_b), "intersection_over_union": intersection/union}


def stacked_candidates(volumes: list[dict], stairs: list[dict], platforms: list[dict]) -> list[dict]:
    """Build local upward chains; a usable D2 volume is required for every layer."""
    by_map = defaultdict(list)
    for item in volumes: by_map[item["map"]].append(item)
    output, signatures = [], set()
    for map_name, items in by_map.items():
        items = sorted(items, key=lambda item: (float(item["floor_z"]), stable_key(item)))
        for base in items:
            chain = [base]; links = []
            while True:
                current = chain[-1]
                above = []
                for candidate in items:
                    if candidate in chain or float(candidate["floor_z"]) < float(current["ceiling_z"]) + 8: continue
                    metric = overlap(current, candidate)
                    if metric["overlap_smaller"] >= .35:
                        above.append((float(candidate["floor_z"])-float(current["ceiling_z"]), -metric["overlap_smaller"], candidate, metric))
                if not above: break
                gap, _, candidate, metric = min(above, key=lambda value: (value[0], value[1], stable_key(value[2])))
                if gap > 1024: break
                links.append({"from": current["candidate_id"], "to": candidate["candidate_id"], "vertical_gap": gap,
                              "z_relationship": "TOUCHING" if gap <= 8 else "SEPARATE", **metric})
                chain.append(candidate)
            signature = tuple(item["candidate_id"] for item in chain)
            if len(chain) < 2 or signature in signatures: continue
            signatures.add(signature)
            min_x=max(float(item["min_x"]) for item in chain); min_y=max(float(item["min_y"]) for item in chain)
            max_x=min(float(item["max_x"]) for item in chain); max_y=min(float(item["max_y"]) for item in chain)
            connection_ids=[]
            for connector in stairs + platforms:
                if connector.get("map") != map_name: continue
                if any(overlap(item, connector)["intersection_area"] > 0 for item in chain if all(k in connector for k in ("min_x","min_y","max_x","max_y"))):
                    connection_ids.append(connector["candidate_id"])
            minimum_overlap=min(link["overlap_smaller"] for link in links)
            confidence="HIGH" if minimum_overlap >= .7 and len(chain) >= 3 else "MEDIUM" if minimum_overlap >= .5 else "LOW"
            layers=[{"label":chr(65+i) if i < 26 else f"L{i+1}", "z_range":[float(item["floor_z"]),float(item["ceiling_z"])],
                     "clear_height":float(item["clear_height"]), "xy_area":float(item["estimated_area"]),
                     "semantic_id":item["candidate_id"], "confidence":item["confidence"]} for i,item in enumerate(chain)]
            output.append({"map":map_name,"candidate_id":f"stack:{map_name}:{len(output)}","stack_depth":len(chain),
                "min_x":min_x,"min_y":min_y,"max_x":max_x,"max_y":max_y,"layers":layers,"overlap_metrics":links,
                "vertical_separations":[link["vertical_gap"] for link in links],
                "supporting_semantic_ids":[item["candidate_id"] for item in chain],"supporting_brush_ids":";".join(item["source_measurement_ids"] for item in chain),
                "vertical_connection":"PROBABLE" if connection_ids else "NOT_DETECTED","vertical_connection_ids":connection_ids,
                "confidence":confidence,"irregular_footprints":any(link["overlap_larger"] < .8 for link in links),
                "review_status":"UNREVIEWED","evidence":"usable D2 spatial volumes with substantial local XY overlap at separate Z ranges",
                "elevation_diagram":"\n".join(f"{layer['z_range'][1]:g} ── {layer['label']}\n{layer['z_range'][0]:g} ──" for layer in reversed(layers))})
    return output


def metric_mode(values: list[float], limit: int = 10) -> list[dict]:
    counts = Counter(round(float(value), 3) for value in values)
    return [{"value": value, "count": count} for value, count in counts.most_common(limit)]


def run_d3(d2_dir: Path, output_dir: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    source_files = ["room_candidates.csv","corridor_candidates.csv","door_candidates.csv","vertical_plane_candidates.csv",
                    "semantic_brush_classification.csv","spatial_connectivity.json","d2_summary.json","semantic_statistics.json","patch_conventions.json"]
    before = {name:file_hash(d2_dir/name) for name in source_files}
    rooms_all=read_csv(d2_dir/"room_candidates.csv")
    rooms=[item for item in rooms_all if item["semantic_type"]=="ROOM_VOLUME"]
    ambiguous=[item for item in rooms_all if item["semantic_type"]=="ROOM_OR_CORRIDOR"]
    corridors=read_csv(d2_dir/"corridor_candidates.csv"); doors=read_csv(d2_dir/"door_candidates.csv")
    vertical=read_csv(d2_dir/"vertical_plane_candidates.csv")
    classifications=read_csv(d2_dir/"semantic_brush_classification.csv")
    raw_lookup={f"{item['relative_source_path']}|e{item['entity_id']}|p{item['primitive_id']}":item
                for item in read_csv(d2_dir/"raw_brush_measurements.csv")}
    unknown=[]
    for item in classifications:
        if item["semantic_type"] != "UNKNOWN": continue
        enriched={**raw_lookup.get(item["source_measurement_id"],{}),**item,"map":item["map"]}
        unknown.append(enriched)
    spatial=json.loads((d2_dir/"spatial_connectivity.json").read_text(encoding="utf-8"))
    elevations=spatial.get("elevation_candidates",{}); platforms=elevations.get("platforms",[]); steps=elevations.get("steps",[]); stairs=elevations.get("stairs",[])
    configs={
        "room":(rooms,"room_candidates.csv",("map","confidence","clear_height")),
        "corridor":(corridors,"corridor_candidates.csv",("map","confidence","clear_width","clear_height")),
        "ambiguous":(ambiguous,"room_candidates.csv",("map","confidence","clear_height")),
        "door":(doors,"door_candidates.csv",("map","confidence","orientation","opening_width")),
        "platform":(platforms,"spatial_connectivity.json",("map","confidence","thickness")),
        "step":(steps,"spatial_connectivity.json",("map","confidence","thickness")),
        "stair":(stairs,"spatial_connectivity.json",("map","confidence","step_count")),
        "vertical":(vertical,"vertical_plane_candidates.csv",("map","confidence","z")),
        "unknown":(unknown,"semantic_brush_classification.csv",("map","confidence","orientation","size_z")),
    }
    reviews={}
    for kind,(records,source,strata) in configs.items():
        sampled=deterministic_sample(records,SAMPLE_LIMITS[kind],strata)
        reviews[kind]=[review_record(kind,item,source) for item in sampled]
        for review in reviews[kind]:
            review["dimensional_mode"]=review["dimensions_and_z"].get(DIMENSIONAL_FIELDS[kind],"<missing>")
        if kind=="door":
            for review,item in zip(reviews[kind],sampled):
                review["review_hypotheses"]=["insufficient_context","multipart_or_model_door","unusual_motion_or_orientation"] if item.get("opening_width","")=="" else ["resolved_opening_requires_confirmation"]
        if kind=="step":
            for review in reviews[kind]: review["review_hypotheses"]=["step","trim","platform_edge","detail_brush","structural_ledge"]
        write_jsonl(output_dir/f"{kind}_review.jsonl",reviews[kind])

    stacks=stacked_candidates(rooms+corridors+ambiguous,stairs,platforms)
    stack_reviews=[]
    for item in stacks:
        record=review_record("stacked_architecture",item,"stacked_architecture_candidates.csv")
        record["stack_signature"]={key:item[key] for key in ("stack_depth","layers","overlap_metrics","vertical_separations","vertical_connection","elevation_diagram")}
        record["review_hypotheses"]=["stacked_usable_architecture","false_overlap_from_bounds","missed_patch_heavy_context"]
        stack_reviews.append(record)
    write_jsonl(output_dir/"stacked_architecture_review.jsonl",stack_reviews)
    stack_fields=["map","candidate_id","stack_depth","min_x","min_y","max_x","max_y","layers","overlap_metrics","vertical_separations","supporting_semantic_ids","supporting_brush_ids","vertical_connection","vertical_connection_ids","confidence","irregular_footprints","review_status","evidence","elevation_diagram"]
    with (output_dir/"stacked_architecture_candidates.csv").open("w",newline="",encoding="utf-8") as handle:
        writer=csv.DictWriter(handle,stack_fields); writer.writeheader()
        for item in stacks: writer.writerow({**item,**{key:json.dumps(item[key],sort_keys=True) for key in ("layers","overlap_metrics","vertical_separations","supporting_semantic_ids","vertical_connection_ids")}})

    all_reviews=[item for records in reviews.values() for item in records]+stack_reviews
    metrics={kind:{"overall":review_metrics(records),"by_confidence":grouped_metrics(records,"d2_confidence"),
                   "by_map":grouped_metrics(records,"map_name"),
                   "by_dimensional_mode":grouped_metrics(records,"dimensional_mode")} for kind,records in reviews.items()}
    for kind, records in reviews.items():
        metrics[kind]["by_dimensional_mode"]=grouped_metrics(records,"dimensional_mode")
    metrics["stacked_architecture"]={"overall":review_metrics(stack_reviews),"by_confidence":grouped_metrics(stack_reviews,"d2_confidence"),"by_map":grouped_metrics(stack_reviews,"map_name")}
    door_reviewed=[item for item in reviews["door"] if item["validation_state"]!="UNREVIEWED"]
    door_metrics={level:{"reviewed":sum(item["d2_confidence"]==level for item in door_reviewed),
                         "confirmed":sum(item["d2_confidence"]==level and item["validation_state"]=="CONFIRMED" for item in door_reviewed)} for level in ("HIGH","MEDIUM","LOW","REVIEW_REQUIRED")}
    door_metrics.update(resolved_opening_validation=review_metrics([item for item in reviews["door"] if item["dimensions_and_z"].get("opening_width") is not None]),
                        unresolved_but_valid_door_cases=0,incorrect_inference_cases=0)
    depth_counts=Counter(item["stack_depth"] for item in stacks)
    maps=sorted({item["map"] for item in stacks})
    per_map=[]
    for map_name in sorted({item["map"] for item in rooms+corridors+ambiguous}):
        local=[item for item in stacks if item["map"]==map_name]; local_depth=Counter(item["stack_depth"] for item in local)
        per_map.append({"map":map_name,"stack_candidates":len(local),"maximum_stack_depth":max(local_depth,default=0),
                        "dominant_stack_depth":local_depth.most_common(1)[0][0] if local_depth else 0,
                        "common_z_separations":metric_mode([v for item in local for v in item["vertical_separations"]],5),
                        "largest_xy_overlapping_stack":max((sum(link["intersection_area"] for link in item["overlap_metrics"]) for item in local),default=0),
                        "confidence_distribution":dict(Counter(item["confidence"] for item in local))})
    stack_summary={"campaign_maps_with_stacking":len(maps),"stack_candidates":len(stacks),
        "depth_distribution":{"2_layer":depth_counts[2],"3_layer":depth_counts[3],"4_layer":depth_counts[4],"5_plus_layer":sum(v for k,v in depth_counts.items() if k>=5)},
        "maximum_observed_local_stack_depth":max(depth_counts,default=0),
        "common_vertical_separations":metric_mode([v for item in stacks for v in item["vertical_separations"]]),
        "common_clear_heights":metric_mode([layer["clear_height"] for item in stacks for layer in item["layers"]]),
        "irregular_footprint_stacks":sum(item["irregular_footprints"] for item in stacks),
        "large_horizontal_structures_spanning_smaller_regions":sum(any(link["overlap_larger"]<.5 and link["overlap_smaller"]>=.7 for link in item["overlap_metrics"]) for item in stacks),
        "vertical_connections_detected":sum(item["vertical_connection"]=="PROBABLE" for item in stacks),
        "confidence":dict(Counter(item["confidence"] for item in stacks)),"per_map":per_map,
        "no_deck_semantics_generated":True,"note":"Geometric observations only; not DMD Deck classifications."}
    (output_dir/"stacked_architecture_summary.json").write_text(json.dumps(stack_summary,indent=2),encoding="utf-8")
    feedback={"status":"PROPOSALS_ONLY","findings":[
        {"classifier_issue":"door opening context frequently unavailable","observed_pattern":"most sampled LOW doors have no measurable opening bounds","affected_records":"pending human count","example_records":[],"possible_fix":"analyze bind/team/model and mover relationships","confidence_in_fix":"UNVALIDATED"},
        {"classifier_issue":"step versus trim/detail ambiguity","observed_pattern":"compact horizontal proportions alone are non-semantic","affected_records":"pending human count","example_records":[],"possible_fix":"add adjacency and repeated-rise evidence","confidence_in_fix":"UNVALIDATED"},
        {"classifier_issue":"bounding-box overlap may overstate stacked architecture","observed_pattern":"D2 volumes are approximate bounds","affected_records":"pending human count","example_records":[],"possible_fix":"validate local structural occupancy before classifier changes","confidence_in_fix":"UNVALIDATED"}],"d2_heuristics_modified":False}
    (output_dir/"classifier_feedback.json").write_text(json.dumps(feedback,indent=2),encoding="utf-8")
    after={name:file_hash(d2_dir/name) for name in source_files}
    if before != after: raise RuntimeError("D2 source records changed during D3")
    manifest={"study_stage":"D3","sampling_seed":SEED,"sampling_algorithm":"stratum coverage followed by SHA-256 order",
        "source_directory":str(d2_dir),"source_hashes":before,"sample_limits":SAMPLE_LIMITS,"validation_states":sorted(STATES),
        "records_by_classifier":{kind:len(records) for kind,records in reviews.items()}|{"stacked_architecture":len(stack_reviews)},
        "campaign_maps_represented":len({item["map_name"] for item in all_reviews}),"d2_records_modified":False,
        "dmd_presets_generated":0,"deck_interpretations_generated":0,"original_assets_copied":False}
    (output_dir/"validation_manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    summary={"campaign_maps_represented":manifest["campaign_maps_represented"],"validation_records_generated":len(all_reviews),
        "records_by_classifier":manifest["records_by_classifier"],"validation_metrics":metrics,"door_metrics":door_metrics,
        "recurring_classifier_issues_discovered":[],"potential_classifier_improvements":[item["possible_fix"] for item in feedback["findings"]],
        "d2_records_modified":False,"dmd_presets_generated":0,"deck_interpretations_generated":0,"original_assets_copied":False,
        "ready_for_human_assisted_review":True,"ready_for_d4_consolidated_statistics":sum(item["validation_state"]!="UNREVIEWED" for item in all_reviews)>0,
        "methodological_warning":"Rates are null until human reviews exist; samples do not establish population-wide accuracy."}
    (output_dir/"validation_summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    (output_dir/"REVIEW_GUIDE.md").write_text("""# D3 assisted review\n\nReview the JSONL records without editing D2. Set `validation_state` to `CONFIRMED`, `REJECTED`, `RECLASSIFIED`, or `UNCERTAIN`; a reclassification requires `new_class`. Record evidence in `review_reason` and `review_notes`. Bounds and elevation diagrams are derived analytical metadata, not original map geometry. Re-run statistics through this module after review. Z stacks are geometric observations and must not be renamed as Decks.\n""",encoding="utf-8")
    return summary


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--d2-analysis",type=Path,required=True); parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args(argv)
    print(json.dumps(run_d3(args.d2_analysis.resolve(),args.output.resolve()),indent=2))


if __name__ == "__main__": main()
