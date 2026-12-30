"""Generate a separate editable physical project from local Doom 3 planes."""
from collections import Counter
from hashlib import sha256
from pathlib import Path

from dmd.core.geometry import Brush, Plane
from dmd.project.model import DMDProject, PhysicalObject
from dmd.project.physical_editing import PlaneSolidService
from dmd.tools.doom3_study import parse_map


def generate_replica(path: Path, material="textures/base_wall/boxpanel_rust"):
    source = sha256(path.read_bytes()).hexdigest()
    records = []
    surfaces = {}
    parsed = parse_map(path, path.name, on_brush=lambda *args: records.append(args),
                       on_surfaces=lambda e,i,f: surfaces.update({(e,i):f}))
    if parsed.version != 2 or sha256(path.read_bytes()).hexdigest() != source:
        raise ValueError("Expected unchanged Version 2 MAP")
    project = DMDProject.new(path.stem + " - Brush replica")
    service = PlaneSolidService()
    excluded = Counter()
    issues = []
    redundant = []
    for entity, primitive, planes in records:
        args = parsed.entities[entity]
        kind = args.get("classname", "")
        if kind not in ("worldspawn", "func_static"):
            excluded[kind] += 1
            continue
        if any(key in args for key in ("rotation", "angle", "angles", "bind")):
            raise ValueError(f"Unsupported transform on entity {entity}")
        x, y, z = map(float, args.get("origin", "0 0 0").split())
        brush = Brush([Plane(a,b,c,d-a*x-b*y-c*z) for a,b,c,d in planes], material)
        evidence = surfaces[entity,primitive]
        check = service.analyze(brush)
        if check.code == "DEGENERATE_PLANE":
            from itertools import combinations
            # Only discard inequalities implied by the remaining valid solid.
            for count in (1, 2):
                for dropped in combinations(range(len(planes)), count):
                    trial = Brush([face for j, face in enumerate(brush.planes)
                                   if j not in dropped], material)
                    result = service.analyze(trial)
                    if result.code != "SAFE":
                        continue
                    if all(face.a*u + face.b*v + face.c*w + face.d <= 0
                           for face in (brush.planes[j] for j in dropped)
                           for u,v,w in result.metrics.vertices):
                        redundant.append([entity, primitive, list(dropped)])
                        evidence = [f for i,f in enumerate(evidence) if i not in dropped]
                        brush, check = trial, result
                        break
                if check.code == "SAFE":
                    break
        if check.code != "SAFE":
            issues.append([entity, primitive, check.code])
            continue
        ident = f"replica:{source[:16]}:{entity}:{primitive}"
        project.physical_world.objects.append(PhysicalObject(
            ident, f"{kind} {entity}.{primitive}", "BRUSH_GROUP", (brush,),
            properties={"map_entity":entity,"map_primitive":primitive,"map_class":kind,
                        "map_origin":[x,y,z],"map_faces":evidence}))
    if not project.physical_world.objects:
        raise ValueError("No valid architectural brushes")
    report = dict(source=path.name, sha256=source, excluded=dict(excluded),
                  redundant=redundant, rejected=issues, patches=len(parsed.patches), material=material,
                  generated=len(project.physical_world.objects))
    report.update(unsupported=parsed.unsupported_count, diagnostics=parsed.diagnostics)
    project.physical_world.extensions["dmd.brush-replica"] = report
    return project, report
