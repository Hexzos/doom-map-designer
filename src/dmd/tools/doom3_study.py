"""Copyright-safe D0/D1 dimensional measurements from an extracted Doom 3 dataset."""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from itertools import combinations
import json
from math import isfinite
from pathlib import Path
import re
from statistics import mean, median


NUMBER = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?")
TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*[\s\S]*?\*/|[{}()]|[^\s{}()]+')
GRIDS = (1, 2, 4, 8, 16, 32, 64)


@dataclass(frozen=True)
class Token:
    value: str
    quoted: bool = False


def tokenize(source: str) -> list[Token]:
    output = []
    for match in TOKEN.finditer(source):
        raw = match.group(0)
        if raw.startswith("//") or raw.startswith("/*"):
            continue
        output.append(Token(raw[1:-1] if raw.startswith('"') else raw, raw.startswith('"')))
    return output


@dataclass
class RawBrushMeasurement:
    map_id: str
    relative_source_path: str
    entity_id: int
    primitive_id: int
    primitive_type: str
    bounds_min_x: float
    bounds_min_y: float
    bounds_min_z: float
    bounds_max_x: float
    bounds_max_y: float
    bounds_max_z: float
    size_x: float
    size_y: float
    size_z: float
    center_x: float
    center_y: float
    center_z: float
    plane_count: int
    measurement_authority: str = "MEASURED"
    classification: str = "RAW"
    confidence: str = "HIGH"
    family: str = "UNKNOWN"
    units: str = "doom_units"


@dataclass
class RawPatchMeasurement:
    map_id: str
    relative_source_path: str
    entity_id: int
    primitive_id: int
    primitive_type: str
    grid_width: int
    grid_height: int
    control_point_count: int
    bounds_min_x: float
    bounds_min_y: float
    bounds_min_z: float
    bounds_max_x: float
    bounds_max_y: float
    bounds_max_z: float
    size_x: float
    size_y: float
    size_z: float
    material: str
    measurement_authority: str = "MEASURED"
    classification: str = "RAW"
    confidence: str = "HIGH"
    family: str = "UNKNOWN"
    units: str = "doom_units"


@dataclass
class ParsedMap:
    version: int | None = None
    entities: list[dict[str, str]] = field(default_factory=list)
    brushes: list[RawBrushMeasurement] = field(default_factory=list)
    patches: list[RawPatchMeasurement] = field(default_factory=list)
    primitive_count: int = 0
    unsupported_count: int = 0
    diagnostics: list[str] = field(default_factory=list)


class MapParseError(ValueError):
    pass


class Cursor:
    def __init__(self, tokens): self.tokens, self.position = tokens, 0
    def peek(self): return self.tokens[self.position] if self.position < len(self.tokens) else None
    def take(self, expected=None):
        if self.position >= len(self.tokens): raise MapParseError(f"Unexpected EOF; expected {expected}")
        token = self.tokens[self.position]; self.position += 1
        if expected is not None and token.value != expected:
            raise MapParseError(f"Expected {expected!r}, found {token.value!r}")
        return token


def _number(token: Token) -> float:
    try: value = float(token.value)
    except ValueError as exc: raise MapParseError(f"Expected number, found {token.value!r}") from exc
    if not isfinite(value): raise MapParseError("Non-finite coordinate")
    return value


def _determinant(matrix):
    a, b, c = matrix
    return (a[0] * (b[1] * c[2] - b[2] * c[1])
            - a[1] * (b[0] * c[2] - b[2] * c[0])
            + a[2] * (b[0] * c[1] - b[1] * c[0]))


def _intersection(first, second, third):
    matrix = [first[:3], second[:3], third[:3]]
    determinant = _determinant(matrix)
    if abs(determinant) <= 1e-10: return None
    target = [-first[3], -second[3], -third[3]]
    x = _determinant([(target[0], matrix[0][1], matrix[0][2]),
                      (target[1], matrix[1][1], matrix[1][2]),
                      (target[2], matrix[2][1], matrix[2][2])]) / determinant
    y = _determinant([(matrix[0][0], target[0], matrix[0][2]),
                      (matrix[1][0], target[1], matrix[1][2]),
                      (matrix[2][0], target[2], matrix[2][2])]) / determinant
    z = _determinant([(matrix[0][0], matrix[0][1], target[0]),
                      (matrix[1][0], matrix[1][1], target[1]),
                      (matrix[2][0], matrix[2][1], target[2])]) / determinant
    return x, y, z


def brush_bounds(planes):
    points = []
    for triple in combinations(planes, 3):
        point = _intersection(*triple)
        if point is None or not all(isfinite(value) for value in point): continue
        tolerance = 1e-4 * max(1.0, *(abs(value) for value in point))
        if all(a * point[0] + b * point[1] + c * point[2] + d <= tolerance
               for a, b, c, d in planes):
            points.append(point)
    if len(points) < 4: return None
    return tuple(min(point[axis] for point in points) for axis in range(3)) + \
        tuple(max(point[axis] for point in points) for axis in range(3))


def _skip_group(cursor: Cursor, opening="(", closing=")"):
    cursor.take(opening); depth = 1
    while depth:
        token = cursor.take().value
        if token == opening: depth += 1
        elif token == closing: depth -= 1


def _parse_brush(tokens, surfaces=None):
    cursor = Cursor(tokens); planes = []
    while cursor.peek():
        if cursor.peek().value != "(": cursor.take(); continue
        start = cursor.position
        cursor.take("(")
        values = []
        while cursor.peek() and cursor.peek().value not in {"(", ")"}:
            try: values.append(_number(cursor.take()))
            except MapParseError: break
        if cursor.peek() and cursor.peek().value == ")": cursor.take(")")
        if len(values) == 4:
            planes.append(tuple(values))
            if surfaces is not None:
                cursor.take("(")
                rows = []
                for _ in range(2):
                    cursor.take("(")
                    rows.append([_number(cursor.take()) for _ in range(3)])
                    cursor.take(")")
                cursor.take(")")
                surfaces.append(dict(material=cursor.take().value, matrix=rows))
        if cursor.position == start: cursor.take()
    return planes


def _parse_patch(tokens):
    cursor = Cursor(tokens)
    material = cursor.take().value
    cursor.take("("); width, height = int(_number(cursor.take())), int(_number(cursor.take()))
    for _ in range(3): _number(cursor.take())
    cursor.take(")"); cursor.take("(")
    points = []
    for _ in range(width):
        cursor.take("(")
        for _ in range(height):
            cursor.take("("); values = [_number(cursor.take()) for _ in range(5)]; cursor.take(")")
            points.append(values)
        cursor.take(")")
    cursor.take(")")
    return material, width, height, points


def _measurement(map_id, relative, entity_id, primitive_id, planes):
    bounds = brush_bounds(planes)
    if bounds is None: return None
    min_x, min_y, min_z, max_x, max_y, max_z = bounds
    return RawBrushMeasurement(map_id, relative, entity_id, primitive_id, "brushDef3",
        min_x, min_y, min_z, max_x, max_y, max_z,
        max_x-min_x, max_y-min_y, max_z-min_z,
        (min_x+max_x)/2, (min_y+max_y)/2, (min_z+max_z)/2, len(planes))


def parse_map(path: Path, relative: str, *, on_brush=None, on_surfaces=None) -> ParsedMap:
    parsed = ParsedMap(); cursor = Cursor(tokenize(path.read_text(encoding="utf-8", errors="replace")))
    if cursor.peek() and cursor.peek().value.lower() == "version":
        cursor.take(); parsed.version = int(_number(cursor.take()))
    map_id = relative.replace("\\", "/")
    entity_id = 0
    while cursor.peek():
        cursor.take("{"); spawnargs = {}; primitive_id = 0
        while cursor.peek() and cursor.peek().value != "}":
            if cursor.peek().quoted:
                key, value = cursor.take().value, cursor.take().value
                spawnargs[key] = value; continue
            cursor.take("{"); kind = cursor.take().value; cursor.take("{")
            body, depth = [], 1
            while depth:
                token = cursor.take()
                if token.value == "{": depth += 1
                elif token.value == "}":
                    depth -= 1
                    if depth == 0: break
                body.append(token)
            cursor.take("}")
            try:
                if kind == "brushDef3":
                    planes = _parse_brush(body)
                    if on_surfaces is not None:
                        surfaces = []
                        try:
                            if _parse_brush(body, surfaces) != planes:
                                surfaces = []
                        except MapParseError:
                            surfaces = []
                        on_surfaces(entity_id, primitive_id, surfaces)
                    if on_brush is not None:
                        on_brush(entity_id, primitive_id, planes)
                    measurement = _measurement(map_id, relative, entity_id, primitive_id, planes)
                    if measurement: parsed.brushes.append(measurement)
                    else: parsed.diagnostics.append(f"invalid brush entity={entity_id} primitive={primitive_id}")
                elif kind == "patchDef2":
                    material, width, height, points = _parse_patch(body)
                    xyz = [point[:3] for point in points]
                    bounds = tuple(min(point[axis] for point in xyz) for axis in range(3)) + \
                             tuple(max(point[axis] for point in xyz) for axis in range(3))
                    parsed.patches.append(RawPatchMeasurement(
                        map_id, relative, entity_id, primitive_id, kind, width, height, len(points),
                        *bounds, bounds[3]-bounds[0], bounds[4]-bounds[1], bounds[5]-bounds[2], material))
                else: parsed.unsupported_count += 1
            except (MapParseError, ValueError, IndexError) as exc:
                parsed.diagnostics.append(f"unsupported {kind} entity={entity_id} primitive={primitive_id}: {exc}")
            primitive_id += 1; parsed.primitive_count += 1
        cursor.take("}"); parsed.entities.append(spawnargs); entity_id += 1
    return parsed


def parse_entity_spawnargs(path: Path) -> list[dict[str, str]]:
    """Read entity key/value metadata while skipping primitive bodies entirely."""
    cursor = Cursor(tokenize(path.read_text(encoding="utf-8", errors="replace")))
    if cursor.peek() and cursor.peek().value.lower() == "version":
        cursor.take(); cursor.take()
    entities = []
    while cursor.peek():
        cursor.take("{"); spawnargs = {}
        while cursor.peek() and cursor.peek().value != "}":
            if cursor.peek().quoted:
                key, value = cursor.take().value, cursor.take().value
                spawnargs[key] = value
            else:
                cursor.take("{"); depth = 1
                while depth:
                    value = cursor.take().value
                    if value == "{": depth += 1
                    elif value == "}": depth -= 1
        cursor.take("}"); entities.append(spawnargs)
    return entities


def classify_map(relative: str) -> str:
    normalized = relative.replace("\\", "/").lower()
    name = Path(relative).stem.lower()
    if "/mp/" in normalized: return "MULTIPLAYER"
    if any(marker in name for marker in ("test", "example", "dev", "demo")): return "TEST_OR_DEVELOPMENT"
    if normalized.startswith("maps/game/"): return "CAMPAIGN"
    return "UNKNOWN"


def percentile(values, fraction):
    if not values: return None
    ordered = sorted(values); position = (len(ordered) - 1) * fraction
    lower, upper = int(position), min(int(position) + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1-weight) + ordered[upper] * weight


def numeric_stats(values):
    if not values: return {key: None for key in ("count","minimum","maximum","mean","median","mode","p10","p25","p50","p75","p90")}
    frequencies = Counter(round(value, 6) for value in values)
    mode_value, mode_count = frequencies.most_common(1)[0]
    return {"count": len(values), "minimum": min(values), "maximum": max(values),
            "mean": mean(values), "median": median(values),
            "mode": mode_value if mode_count > 1 else None,
            **{f"p{int(f*100)}": percentile(values, f) for f in (.1,.25,.5,.75,.9)}}


def frequency(values, limit=100):
    return [{"value": value, "count": count} for value, count in
            Counter(round(item, 6) for item in values).most_common(limit)]


def alignment(values):
    return {str(grid): {"aligned": sum(abs(value/grid-round(value/grid)) <= 1e-6 for value in values),
                        "total": len(values),
                        "percentage": (100 * sum(abs(value/grid-round(value/grid)) <= 1e-6 for value in values) / len(values)) if values else 0}
            for grid in GRIDS}


def discover_files(root: Path):
    files = [path for path in root.rglob("*") if path.is_file()]
    by_extension = Counter(path.suffix.lower() for path in files)
    aas = sum(count for extension, count in by_extension.items() if extension.startswith(".aas"))
    return files, by_extension, aas


def def_index(root: Path):
    definitions, evidence, diagnostics = [], [], []
    entity_pattern = re.compile(r"\bentityDef\s+([^\s{]+)\s*\{", re.I)
    property_pattern = re.compile(r'^\s*"?([^"\s]+)"?\s+"([^"]*)"', re.M)
    relevant = re.compile(r"bounds|mins|maxs|size|height|width|radius|speed|step|model|inherit", re.I)
    for path in root.rglob("*.def"):
        relative = path.relative_to(root).as_posix()
        source = path.read_text(encoding="utf-8", errors="replace")
        for match in entity_pattern.finditer(source):
            depth, position = 1, match.end()
            while position < len(source) and depth:
                depth += (source[position] == "{") - (source[position] == "}"); position += 1
            if depth:
                diagnostics.append({"relative_path": relative, "status": "UNSUPPORTED_DEF_CONSTRUCT"}); continue
            properties = {key: value for key, value in property_pattern.findall(source[match.end():position-1]) if relevant.search(key)}
            definitions.append({"name": match.group(1), "relative_path": relative,
                                "inheritance": properties.get("inherit"),
                                "model_reference": properties.get("model"),
                                "dimensional_properties": sorted(key for key in properties if key not in {"inherit","model"})})
            for key, value in properties.items():
                if key not in {"inherit", "model"} and NUMBER.search(value):
                    evidence.append({"authority": "CANONICAL_ASSET", "source": relative,
                                     "entityDef": match.group(1), "property": key, "value": value})
    return definitions, evidence, diagnostics


def write_csv(path, records, fieldnames):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames); writer.writeheader()
        for record in records: writer.writerow(asdict(record) if hasattr(record, "__dataclass_fields__") else record)


def run_study(root: Path, output: Path, map_classifications: set[str] | None = None):
    root, output = root.resolve(), output.resolve(); output.mkdir(parents=True, exist_ok=True)
    files, extensions, aas_count = discover_files(root)
    maps = sorted(path for path in files if path.suffix.lower() == ".map" and
                  (not map_classifications or classify_map(path.relative_to(root).as_posix()) in map_classifications))
    manifest, brushes, patches, entity_counts = [], [], [], Counter()
    entity_maps, player_starts, failures, reviews = defaultdict(set), [], [], []
    origin_axes = [[], [], []]
    for path in maps:
        relative = path.relative_to(root).as_posix(); entry = {"relative_path": relative, "file_size": path.stat().st_size,
            "map_classification": classify_map(relative), "family": "UNKNOWN"}
        try:
            parsed = parse_map(path, relative)
            brushes.extend(parsed.brushes); patches.extend(parsed.patches)
            for entity_id, entity in enumerate(parsed.entities):
                classname = entity.get("classname", "<missing>"); entity_counts[classname] += 1; entity_maps[classname].add(relative)
                origin = entity.get("origin")
                if origin:
                    values = [float(item) for item in NUMBER.findall(origin)[:3]]
                    if len(values) == 3:
                        for axis, value in enumerate(values): origin_axes[axis].append(value)
                        if classname == "info_player_start": player_starts.append({"map": relative, "entity_id": entity_id, "origin_x": values[0], "origin_y": values[1], "origin_z": values[2]})
            status = "PARSED_WITH_REVIEW" if parsed.diagnostics else "PARSED"
            if parsed.diagnostics: reviews.append({"relative_path": relative, "diagnostics": parsed.diagnostics})
            entry.update(map_version=parsed.version, entity_count=len(parsed.entities), primitive_count=parsed.primitive_count,
                         brush_count=len(parsed.brushes), patch_count=len(parsed.patches), parse_status=status)
        except Exception as exc:
            failures.append({"relative_path": relative, "error": str(exc)})
            entry.update(map_version=None, entity_count=0, primitive_count=0, brush_count=0, patch_count=0, parse_status="FAILED")
        manifest.append(entry)
    definitions, canonical, def_diagnostics = def_index(root)
    inventory = [{"classname": name, "count": count, "maps_present": len(entity_maps[name]),
                  "def_resolution_status": "FOUND" if any(item["name"] == name for item in definitions) else "NOT_FOUND"}
                 for name, count in entity_counts.most_common()]
    write_csv(output/"raw_brush_measurements.csv", brushes, list(RawBrushMeasurement.__dataclass_fields__))
    write_csv(output/"raw_patch_measurements.csv", patches, list(RawPatchMeasurement.__dataclass_fields__))
    write_csv(output/"entity_inventory.csv", inventory, ["classname","count","maps_present","def_resolution_status"])
    axes = {"x": [value for item in brushes for value in (item.bounds_min_x,item.bounds_max_x)],
            "y": [value for item in brushes for value in (item.bounds_min_y,item.bounds_max_y)],
            "z": [value for item in brushes for value in (item.bounds_min_z,item.bounds_max_z)]}
    patch_axes = {"x": [], "y": [], "z": []}
    # Patch bounds are retained; exact control coordinates are intentionally not exported.
    for item in patches:
        for axis, low, high in (("x",item.bounds_min_x,item.bounds_max_x),("y",item.bounds_min_y,item.bounds_max_y),("z",item.bounds_min_z,item.bounds_max_z)):
            patch_axes[axis].extend((low, high))
    grid = {"structural_brush_coordinates": {axis: alignment(values) for axis, values in axes.items()},
            "patch_bound_coordinates": {axis: alignment(values) for axis, values in patch_axes.items()}}
    dimensions = {axis: {"statistics": numeric_stats([getattr(item, f"size_{axis}") for item in brushes]),
                         "frequencies": frequency([getattr(item, f"size_{axis}") for item in brushes])}
                  for axis in "xyz"}
    z_values = {"brush_min_z": [item.bounds_min_z for item in brushes], "brush_max_z": [item.bounds_max_z for item in brushes],
                "brush_size_z": [item.size_z for item in brushes], "entity_origin_z": origin_axes[2]}
    z_statistics = {name: {"statistics": numeric_stats(values), "frequencies": frequency(values)} for name, values in z_values.items()}
    classes = sorted({item["map_classification"] for item in manifest})
    class_by_path = {item["relative_path"]: item["map_classification"] for item in manifest}
    dimensions["by_map_classification"] = {
        classification: {
            axis: {"statistics": numeric_stats(values), "frequencies": frequency(values)}
            for axis in "xyz"
            for values in [[getattr(item, f"size_{axis}") for item in brushes
                            if class_by_path.get(item.relative_source_path) == classification]]
        } for classification in classes}
    grid["by_map_classification"] = {
        classification: {
            axis: alignment([value for item in brushes
                             if class_by_path.get(item.relative_source_path) == classification
                             for value in (getattr(item, f"bounds_min_{axis}"), getattr(item, f"bounds_max_{axis}"))])
            for axis in "xyz"
        } for classification in classes}
    z_statistics["by_map_classification"] = {
        classification: {
            "brush_min_z": frequency([item.bounds_min_z for item in brushes if class_by_path.get(item.relative_source_path) == classification]),
            "brush_max_z": frequency([item.bounds_max_z for item in brushes if class_by_path.get(item.relative_source_path) == classification]),
            "brush_size_z": frequency([item.size_z for item in brushes if class_by_path.get(item.relative_source_path) == classification]),
        } for classification in classes}
    summary = {"dataset_root": str(root), "files_discovered": {extension or "<none>": count for extension,count in extensions.items()},
        "aas_files": aas_count, "map_filter": sorted(map_classifications) if map_classifications else "ALL",
        "map_classification_counts": dict(Counter(item["map_classification"] for item in manifest)),
        "maps_analyzed": len(manifest)-len(failures), "maps_failed": len(failures), "maps_requiring_review": len(reviews),
        "brushes_measured": len(brushes), "world_brushes_measured": sum(item.entity_id == 0 for item in brushes),
        "entity_owned_brushes_measured": sum(item.entity_id != 0 for item in brushes), "patches_measured": len(patches),
        "entity_classes": len(entity_counts), "player_starts": len(player_starts), "canonical_asset_records": len(canonical),
        "measured_records": len(brushes)+len(patches), "recommended_records": 0, "failures": failures, "reviews": reviews,
        "def_diagnostics": def_diagnostics, "player_start_records": player_starts}
    outputs = {"dataset_manifest.json": manifest, "grid_statistics.json": grid, "z_statistics.json": z_statistics,
               "dimension_frequencies.json": dimensions,
               "canonical_asset_evidence.json": {"definitions": definitions, "evidence": canonical, "recommended": []},
               "study_summary.json": summary}
    for name, value in outputs.items(): (output/name).write_text(json.dumps(value, indent=2), encoding="utf-8")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--doom3-data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--map-classification", action="append",
                        choices=["CAMPAIGN", "MULTIPLAYER", "TEST_OR_DEVELOPMENT", "UNKNOWN"],
                        help="Repeat to include selected map classes; default analyzes all with stratified outputs.")
    args = parser.parse_args(argv)
    if not args.doom3_data.is_dir(): parser.error("--doom3-data must be an accessible directory")
    print(json.dumps(run_study(args.doom3_data, args.output,
                               set(args.map_classification) if args.map_classification else None), indent=2))


if __name__ == "__main__": main()
