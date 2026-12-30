"""V1 research tooling for Doom 3 stairs, lifts, and moving platforms.

This module produces evidence artifacts only. It deliberately has no imports
from DMD production geometry, exporters, profiles, or runtime defaults.
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from dataclasses import asdict, dataclass
import json
from math import hypot
from pathlib import Path
import re
from statistics import mean

from dmd.tools.doom3_study import parse_entity_spawnargs


CONFIDENCE = {"HIGH", "MEDIUM", "LOW", "REVIEW_REQUIRED"}
EVIDENCE_LABELS = {
    "MEASURED_DOOM3", "COMMUNITY_SUPPORTED", "DMD_RECOMMENDATION",
    "ENGINE_REQUIREMENT", "GAMEPLAY_REQUIREMENT", "UNCONFIRMED",
}
RELATIONSHIPS = {
    "STRONGLY_SUPPORTS", "SUPPORTS", "PARTIALLY_SUPPORTS", "CONTEXT_ONLY",
    "CONTRADICTS", "INSUFFICIENT_EVIDENCE",
}
MOVER_WORDS = re.compile(r"lift|elevator|platform|mover", re.I)
LIFT_WORDS = re.compile(r"lift|elevator", re.I)
PLATFORM_WORDS = re.compile(r"platform|plat", re.I)
EXCLUDED_WORDS = re.compile(r"ladder|rung|trim|cinematic|machine|machinery", re.I)


def _regular(values: list[float], tolerance: float = 1.0) -> bool:
    return bool(values) and max(values) - min(values) <= tolerance


def _aligned(value: float, grid: int) -> bool:
    return abs(value / grid - round(value / grid)) <= 1e-6


def _bounds(step: dict) -> tuple[float, float, float, float]:
    return tuple(float(step[key]) for key in ("min_x", "min_y", "max_x", "max_y"))


def refine_stair(candidate: dict, steps_by_id: dict[str, dict]) -> dict:
    """Require a coherent XY/Z sequence instead of merely distinct Z planes."""
    members = [steps_by_id[item] for item in candidate.get("step_candidate_ids", [])
               if item in steps_by_id]
    base = {"candidate_id": candidate["candidate_id"], "map": candidate["map"],
            "source_candidate": "D2_STAIR_CANDIDATE"}
    if len(members) < 3:
        return {**base, "classification": "REJECTED", "confidence": "LOW",
                "reason": "fewer than three recoverable step surfaces"}
    if EXCLUDED_WORDS.search(" ".join(str(value) for item in members for value in item.values())):
        return {**base, "classification": "EXCLUDED", "confidence": "HIGH",
                "reason": "ladder/trim/machinery signal"}

    centers = [((float(s["min_x"])+float(s["max_x"]))/2,
                (float(s["min_y"])+float(s["max_y"]))/2, float(s["top_z"]), s)
               for s in members]
    axis = 0 if max(p[0] for p in centers)-min(p[0] for p in centers) >= \
                    max(p[1] for p in centers)-min(p[1] for p in centers) else 1
    ordered = sorted(centers, key=lambda item: (item[axis], item[2]))
    rises = [b[2]-a[2] for a, b in zip(ordered, ordered[1:])]
    runs = [abs(b[axis]-a[axis]) for a, b in zip(ordered, ordered[1:])]
    cross = 1-axis
    widths = [float(item[3]["max_y"])-float(item[3]["min_y"]) if axis == 0
              else float(item[3]["max_x"])-float(item[3]["min_x"]) for item in ordered]
    progressive = all(value > 0 for value in rises) or all(value < 0 for value in rises)
    rise_values = [abs(value) for value in rises]
    positive_runs = all(value > 0 for value in runs)
    cross_drift = max(item[cross] for item in ordered)-min(item[cross] for item in ordered)
    width_mean = mean(widths)
    adjacency = all(run <= max(float(a[3]["max_x"])-float(a[3]["min_x"]),
                               float(a[3]["max_y"])-float(a[3]["min_y"])) + 32
                    for a, run in zip(ordered, runs))
    signals = [progressive, positive_runs, _regular(rise_values), _regular(runs),
               max(widths)-min(widths) <= max(1, width_mean*.1),
               cross_drift <= max(widths), adjacency]
    score = sum(signals)
    classification = "STAIRCASE" if score >= 6 else "REJECTED" if score <= 3 else "UNRESOLVED"
    confidence = "HIGH" if score == 7 else "MEDIUM" if score >= 6 else \
                 "LOW" if score <= 3 else "REVIEW_REQUIRED"
    direction = ("+" if ordered[-1][axis] >= ordered[0][axis] else "-") + ("X" if axis == 0 else "Y")
    return {**base, "classification": classification, "confidence": confidence,
            "step_rise": round(mean(rise_values), 6) if rise_values else None,
            "step_run": round(mean(runs), 6) if runs else None,
            "stair_width": round(width_mean, 6), "step_count": len(ordered),
            "total_rise": round(abs(ordered[-1][2]-ordered[0][2]), 6),
            "total_run": round(abs(ordered[-1][axis]-ordered[0][axis]), 6),
            "start_z": ordered[0][2], "end_z": ordered[-1][2],
            "landing_count": 0, "landing_width": None, "landing_depth": None,
            "direction_xy": direction, "shape": "STRAIGHT" if score >= 5 else "UNKNOWN",
            "rise_regularity": _regular(rise_values), "run_regularity": _regular(runs),
            "width_regularity": max(widths)-min(widths) <= max(1, width_mean*.1),
            "sequential_adjacency": adjacency,
            "alignment_to_8": all(_aligned(v, 8) for v in [*rise_values, *runs, *widths]),
            "alignment_to_16": all(_aligned(v, 16) for v in [*rise_values, *runs, *widths]),
            "evidence_label": "MEASURED_DOOM3", "signal_score": score}


def detect_landings(surfaces: list[dict], ordinary_run: float) -> list[dict]:
    """Return surfaces whose travel-axis depth is substantially above step run."""
    return [item for item in surfaces
            if min(float(item["max_x"])-float(item["min_x"]),
                   float(item["max_y"])-float(item["min_y"])) >= ordinary_run * 1.75]


def classify_mover(spawnargs: dict, has_geometry: bool, vertical_displacement: float | None) -> dict:
    text = " ".join(str(value) for value in spawnargs.values())
    classname = spawnargs.get("classname", "")
    if EXCLUDED_WORDS.search(text):
        kind, confidence, reason = "EXCLUDED", "HIGH", "excluded ladder/cinematic/machinery signal"
    elif not MOVER_WORDS.search(classname + " " + text):
        kind, confidence, reason = "UNRESOLVED", "LOW", "no mover semantic signal"
    elif not has_geometry:
        kind, confidence, reason = "UNRESOLVED", "REVIEW_REQUIRED", "entity signal without associated geometry"
    elif vertical_displacement in (None, 0):
        kind, confidence, reason = "UNRESOLVED", "REVIEW_REQUIRED", "geometry present but vertical travel unresolved"
    elif LIFT_WORDS.search(classname + " " + text):
        kind, confidence, reason = "LIFT", "HIGH", "lift semantics, geometry, and vertical displacement correlate"
    elif PLATFORM_WORDS.search(text) or classname.startswith("func_mover"):
        kind, confidence, reason = "MOVING_PLATFORM", "MEDIUM", "mover semantics, geometry, and vertical displacement correlate"
    else:
        kind, confidence, reason = "UNRESOLVED", "REVIEW_REQUIRED", "ambiguous mover context"
    return {"classification": kind, "confidence": confidence, "reason": reason}


def measure_entity_geometry(brushes: list) -> dict | None:
    if not brushes:
        return None
    def value(item, key):
        raw = item[key] if isinstance(item, dict) else getattr(item, key)
        return float(raw)
    lows = {axis: min(value(item, f"bounds_min_{axis}") for item in brushes) for axis in "xyz"}
    highs = {axis: max(value(item, f"bounds_max_{axis}") for item in brushes) for axis in "xyz"}
    return {"platform_width_x": highs["x"]-lows["x"],
            "platform_depth_y": highs["y"]-lows["y"],
            "platform_thickness_z": highs["z"]-lows["z"],
            "bounds": {f"min_{a}": lows[a] for a in "xyz"} |
                      {f"max_{a}": highs[a] for a in "xyz"}}


def travel_from_spawnargs(spawnargs: dict) -> tuple[float | None, list[float]]:
    values = []
    for key, raw in spawnargs.items():
        if re.fullmatch(r"(?:height|distance|travel|travel_z|move_z|stop\d*_z)", key, re.I):
            found = re.findall(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)", raw)
            if found:
                values.extend(float(value) for value in found[-1:])
    nonzero = [abs(value) for value in values if value]
    return (max(nonzero) if nonzero else None), values


def validate_evidence_record(record: dict) -> None:
    if record.get("evidence_label") not in EVIDENCE_LABELS:
        raise ValueError("invalid evidence_label")
    if "relationship" in record and record["relationship"] not in RELATIONSHIPS:
        raise ValueError("invalid relationship")


def _read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True)+"\n", encoding="utf-8")


def _write_jsonl(path: Path, records: list[dict]) -> None:
    path.write_text("".join(json.dumps(item, sort_keys=True)+"\n" for item in records), encoding="utf-8")


def run_v1(dataset_root: Path, d2: Path, output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    spatial = json.loads((d2/"spatial_connectivity.json").read_text(encoding="utf-8"))
    steps = spatial["elevation_candidates"]["steps"]
    stairs = spatial["elevation_candidates"]["stairs"]
    steps_by_id = {item["candidate_id"]: item for item in steps}
    refined = [refine_stair(item, steps_by_id) for item in stairs]
    _write_jsonl(output/"stair_candidates.jsonl", refined)
    measured_stairs = [item for item in refined if item["classification"] == "STAIRCASE"]
    _write_jsonl(output/"stair_measurements.jsonl", measured_stairs)

    manifest = json.loads((d2/"dataset_manifest.json").read_text(encoding="utf-8"))
    campaign = [item["relative_path"] for item in manifest if item["map_classification"] == "CAMPAIGN"]
    mover_candidates, target_maps, entities_by_map = [], set(), {}
    for relative in campaign:
        entities = parse_entity_spawnargs(dataset_root/relative)
        entities_by_map[relative] = entities
        for entity_id, spawnargs in enumerate(entities):
            classname = spawnargs.get("classname", "")
            identity = classname + " " + spawnargs.get("name", "") + " " + spawnargs.get("model", "")
            targeted = classname == "func_elevator" or \
                (classname.startswith("func_mover") and (LIFT_WORDS.search(identity) or PLATFORM_WORDS.search(identity)))
            if targeted:
                mover_candidates.append((relative, entity_id, spawnargs)); target_maps.add(relative)

    raw_brushes = _read_csv(d2/"raw_brush_measurements.csv")
    by_map_entity = {}
    for brush in raw_brushes:
        by_map_entity.setdefault((brush["relative_source_path"], int(brush["entity_id"])), []).append(brush)
    lifts, platforms = [], []
    for relative in sorted(target_maps):
        for map_name, entity_id, spawnargs in [item for item in mover_candidates if item[0] == relative]:
            named_ids = {item.get("name"): index for index, item in enumerate(entities_by_map[map_name])
                         if item.get("name")}
            geometry_entity_id = entity_id
            if not by_map_entity.get((map_name, entity_id)) and spawnargs.get("model") in named_ids:
                geometry_entity_id = named_ids[spawnargs["model"]]
            geometry = measure_entity_geometry(by_map_entity.get((map_name, geometry_entity_id), []))
            travel, stops = travel_from_spawnargs(spawnargs)
            names = {item.get("name"): item for item in entities_by_map[map_name] if item.get("name")}
            target_z = []
            for key, target_name in spawnargs.items():
                if not key.lower().startswith("target") or target_name not in names:
                    continue
                raw_origin = names[target_name].get("origin", "")
                values = re.findall(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)", raw_origin)
                if len(values) >= 3:
                    target_z.append(float(values[2]))
            if len(set(target_z)) >= 2:
                stops = sorted(set(target_z))
                travel = max(stops)-min(stops)
            result = classify_mover(spawnargs, geometry is not None, travel)
            record = {"candidate_id": f"mover:{map_name}:e{entity_id}", "map": map_name,
                      "entity_id": entity_id, "classname": spawnargs.get("classname"),
                      "name": spawnargs.get("name"), **result, "travel_z": travel,
                      "stop_z": stops, "geometry": geometry,
                      "geometry_entity_id": geometry_entity_id if geometry else None,
                      "movement_spawnargs": {key: value for key, value in spawnargs.items()
                                             if re.search(r"target|model|origin|bind|team|floor|stop|move|speed|height|distance", key, re.I)},
                      "spawnarg_keys": sorted(spawnargs), "evidence_label": "MEASURED_DOOM3"}
            (lifts if result["classification"] == "LIFT" else platforms).append(record)
    all_movers = lifts + platforms
    lift_candidates = [x for x in all_movers if x.get("classname") == "func_elevator" or
                       LIFT_WORDS.search((x.get("name") or "")+(x.get("classname") or ""))]
    platform_candidates = [x for x in all_movers if PLATFORM_WORDS.search(
                           (x.get("name") or "")+" "+(x.get("movement_spawnargs", {}).get("model") or ""))]
    _write_jsonl(output/"lift_candidates.jsonl", lift_candidates)
    _write_jsonl(output/"lift_measurements.jsonl", lifts)
    _write_jsonl(output/"moving_platform_candidates.jsonl", platform_candidates)
    _write_jsonl(output/"moving_platform_measurements.jsonl", [x for x in platform_candidates if x["classification"] == "MOVING_PLATFORM"])
    summary = {"previous_step_candidates": len(steps), "previous_stair_candidates": len(stairs),
               "refined_staircases": len(measured_stairs),
               "stair_confidence": dict(Counter(item["confidence"] for item in refined)),
               "mover_entity_candidates": len(mover_candidates), "target_maps_revisited": len(target_maps),
               "validated_lifts": len(lifts),
               "validated_moving_platforms": sum(x["classification"] == "MOVING_PLATFORM" for x in platforms)}
    _write_json(output/"study_summary.json", summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doom3-data", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, default=Path("analysis/doom3_dimensions"))
    parser.add_argument("--output", type=Path, default=Path("analysis/doom3_vertical_connectors/v1"))
    args = parser.parse_args()
    print(json.dumps(run_v1(args.doom3_data, args.analysis, args.output), indent=2))


if __name__ == "__main__":
    main()
