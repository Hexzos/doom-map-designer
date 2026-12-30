"""Bounded, transient interior fitting using the existing CSG and generator.

No physical geometry or generation contract is changed. A fitted preset is
ordinary Box Array parameters and is validated again by the normal lifecycle.
"""
from copy import deepcopy
from dataclasses import dataclass
from math import ceil, floor, isfinite

from dmd.core.generative.contracts import SemanticScope, GeneratedCandidate
from dmd.core.generative.spatial import SpatialQueries, QueryState, ConstraintState
from dmd.core.geometry import create_box_brush
from dmd.project.box_array import BoxArray
from dmd.project.generative_context import capture_context
from dmd.project.generative_spatial import ProjectSpatialGeometry


@dataclass(frozen=True)
class InteriorPreset:
    parameters: tuple[tuple[str, float | int], ...]
    dimensions: tuple[float, float, float]
    supporting_sides: int


def fit_interior_preset(project, source_id, grid_step, rows=2, columns=2):
    """Certify an orthogonal free cell with floor, ceiling and >=2 sides.

    Unsupported/non-rectangular cells are explicitly unresolved. Plane-solid
    CSG, scope, occupancy and Opening checks retain their existing authority.
    """
    if type(grid_step) not in (float, int) or not isfinite(grid_step) or grid_step <= 0:
        raise ValueError("Interior fitting requires a positive finite grid step.")
    staged = deepcopy(project)
    source = staged.semantic_world.get(source_id)
    if rows < 1 or columns < 1 or rows * columns > 64:
        raise ValueError("Interior preset supports 1 to 64 boxes. Reduce Rows or Columns.")
    owned = [brush for obj in staged.physical_world.objects
             if obj.semantic_object_id == source_id and not obj.properties.get('generation')
             for brush in obj.brushes]
    if len(owned) < 4:
        raise ValueError("Interior needs a built floor, ceiling and at least two walls. Generate the enclosure first.")
    context = capture_context(staged, scope=SemanticScope.SELECTED, deck_id=source.deck_id,
                              grid_step=grid_step, source_ids=(source_id,))
    geometry = ProjectSpatialGeometry()
    queries = SpatialQueries(context, geometry)
    bounds = queries.region_bounds(source_id)
    inventory = queries.physical_brushes()
    if bounds.state is not QueryState.RESOLVED or inventory.state is not QueryState.RESOLVED:
        raise ValueError("Interior cannot be evaluated: unresolved source or invalid physical geometry.")
    b = bounds.value
    def box(v): return create_box_brush(*v)
    def values(brush):
        b = geometry.bounds(brush)
        return (b.min_x, b.min_y, b.min_z, b.max_x, b.max_y, b.max_z)
    def subtract_all(cells, cutters):
        operations = 0
        for cutter in cutters:
            next_cells = []
            cb = geometry.bounds(cutter)
            for cell in cells:
                bb = geometry.bounds(cell)
                if (bb.max_x <= cb.min_x or cb.max_x <= bb.min_x or
                    bb.max_y <= cb.min_y or cb.max_y <= bb.min_y or
                    bb.max_z <= cb.min_z or cb.max_z <= bb.min_z):
                    next_cells.append(cell)
                else:
                    operations += 1
                    if operations > 2048:
                        raise ValueError("Interior analysis limit reached. Use a simpler enclosure.")
                    next_cells.extend(geometry.subtract(cell, cutter))
                if len(next_cells) > 256:
                    raise ValueError("Interior is too fragmented for automatic fitting. Use Advanced.")
            cells = next_cells
            if not cells: break
        return cells
    physical = [c.to_brush() for c in inventory.value]
    if len(physical) > 256:
        raise ValueError("Interior analysis limit reached (256 Brushes). Automatic fit is unavailable.")
    # Opening volumes are occupied passages for placement, not solid walls.
    for opening in context.query_data.read()['openings']:
        v = opening.get('bounds')
        if (not isinstance(v, (list, tuple)) or len(v) != 6 or
            any(type(x) not in (int, float) or not isfinite(x) for x in v) or
            any(v[i] >= v[i+3] for i in range(3))):
            raise ValueError("An Opening has no valid physical bounds; materialize or repair it before generating.")
        physical.append(box(v))
    cells = subtract_all([box((b.min_x, b.min_y, b.min_z, b.max_x, b.max_y, b.max_z))], physical)
    if not cells:
        raise ValueError("No free interior: this volume is filled by solid Brushes.")
    # Reunite an unobstructed envelope when CSG has merely partitioned it at
    # door/lintel planes. Validate it against actual occupancy and scope.
    extents = [values(c) for c in cells]
    envelope = tuple(min(v[i] for v in extents) for i in range(3)) + tuple(max(v[i] for v in extents) for i in range(3, 6))
    for inset in range(9):
        margin = inset * grid_step
        v = (envelope[0]+margin, envelope[1]+margin, envelope[2],
             envelope[3]-margin, envelope[4]-margin, envelope[5])
        if v[0] >= v[3] or v[1] >= v[4]: break
        united = box(v)
        if any(geometry.intersects(united, cutter) for cutter in physical): continue
        candidate = GeneratedCandidate.from_brush('interior:envelope', context.sources, united)
        if queries.within_scope(candidate).state is ConstraintState.SATISFIED:
            cells = [united] + cells
            break
    # Wall evidence belongs to the selected enclosure, not to each CSG cell.
    # Door cuts produce artificial partition faces that need not be walls.
    owned_bounds = [values(brush) for brush in owned]
    wall_sides = set()
    for v in owned_bounds:
        if v[5]-v[2] < (b.max_z-b.min_z)*0.5: continue
        for axis, lo, hi in ((0, b.min_x, b.max_x), (1, b.min_y, b.max_y)):
            if v[axis+3]-v[axis] >= (hi-lo)*0.5: continue
            if v[axis]-1e-6 <= lo <= v[axis+3]+1e-6: wall_sides.add((axis, False))
            if v[axis]-1e-6 <= hi <= v[axis+3]+1e-6: wall_sides.add((axis, True))
    if len(wall_sides) < 2:
        raise ValueError("The selected enclosure needs at least two physical boundary wall directions.")
    def supported_vertically(v, above):
        # Certify coverage in the cell's XY projection; cuts may have split its
        # Z extent at a lintel, so its own top is not necessarily the ceiling.
        heights = sorted({a[2] if above else a[5] for a in owned_bounds
                          if (a[2] >= v[5]-1e-6 if above else a[5] <= v[2]+1e-6)}, reverse=not above)
        for z in heights:
            slab = (v[0], v[1], z if above else z-0.001,
                    v[3], v[4], z+0.001 if above else z)
            if not subtract_all([box(slab)], owned): return True
        return False
    candidates = []
    for cell in cells:
        v = values(cell)
        # A bounding box is not treated as actual free volume without proof.
        if geometry.subtract(box(v), cell):
            # A chamfered/irregular corner need not invalidate the entire room.
            # Try bounded insets and prove containment with existing CSG.
            for steps in range(1, 9):
                margin = steps * grid_step
                inner = (v[0]+margin, v[1]+margin, v[2], v[3]-margin, v[4]-margin, v[5])
                if inner[0] >= inner[3] or inner[1] >= inner[4]: break
                if not geometry.subtract(box(inner), cell):
                    v = inner
                    break
            else:
                continue
            if geometry.subtract(box(v), cell): continue
        if not (supported_vertically(v, False) and supported_vertically(v, True)): continue
        low = [ceil((v[i]-1e-6)/grid_step)*grid_step for i in range(3)]
        high = [floor((v[i+3]+1e-6)/grid_step)*grid_step for i in range(3)]
        size = [high[i]-low[i] for i in range(3)]
        if min(size) < grid_step: continue
        # Prefer a modest element size and one-grid gaps; shrink only Preset.
        gap_x = grid_step if size[0] >= (2*columns-1)*grid_step else 0
        gap_y = grid_step if size[1] >= (2*rows-1)*grid_step else 0
        width = min(grid_step*2, floor((size[0]-(columns-1)*gap_x)/columns/grid_step)*grid_step)
        depth = min(grid_step*2, floor((size[1]-(rows-1)*gap_y)/rows/grid_step)*grid_step)
        height = min(grid_step*2, size[2])
        if min(width, depth) < grid_step: continue
        params = dict(rows=rows, columns=columns, width=width, depth=depth, height=height,
                      spacing_x=gap_x, spacing_y=gap_y,
                      offset_x=low[0]-b.min_x, offset_y=low[1]-b.min_y, offset_z=low[2]-b.min_z)
        candidates.append((-(size[0]*size[1]*size[2]), tuple(low), params, tuple(size), len(wall_sides)+2))
    reasons = []
    for _, _, params, size, sides in sorted(candidates, key=lambda c: (c[0], c[1]))[:16]:
        normalized = BoxArray().validate_parameters(params)
        if normalized.parameters is None:
            reasons.extend(d.message for d in normalized.diagnostics)
            continue
        prepared = BoxArray().prepare_context(context)
        result = BoxArray().generate(prepared, normalized.parameters, 0)
        if result.valid:
            return InteriorPreset(tuple(sorted(params.items())), size, sides)
        reasons.extend(d.message for d in result.diagnostics if d.severity != 'INFO')
    if reasons:
        raise ValueError("Interior found, but generation is blocked: " + "; ".join(dict.fromkeys(reasons))[:600])
    raise ValueError("No suitable interior found: need a floor, ceiling, two supporting wall sides and enough grid-aligned free space. Irregular or obstructed interiors may require Advanced.")
