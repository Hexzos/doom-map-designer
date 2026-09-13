"""M9 source-independent horizontal-opening planning and structural CSG."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from itertools import combinations
from math import isfinite

from dmd.core.connector_validation import Bounds3D, brush_bounds
from dmd.core.geometry import Brush, create_box_brush
from dmd.objects.corridor import Corridor, CorridorSourceMode
from dmd.objects.opening import Opening, WallFragment, WallSide, split_wall_around_opening
from dmd.objects.room import Room


TOLERANCE = 1e-6


class OpeningType(str, Enum):
    PASSAGE = "PASSAGE"
    FULL_HEIGHT = "FULL_HEIGHT"
    DOOR_SPACE = "DOOR_SPACE"
    WINDOW_SPACE = "WINDOW_SPACE"
    CUSTOM = "CUSTOM"


class OpeningIntentMode(str, Enum):
    EXPLICIT = "EXPLICIT"
    AUTO = "AUTO"


class OpeningRelationship(str, Enum):
    TOUCHING = "TOUCHING"
    OVERLAPPING = "OVERLAPPING"
    NEAR = "NEAR"
    DISCONNECTED = "DISCONNECTED"
    AMBIGUOUS = "AMBIGUOUS"


class OpeningPlanStatus(str, Enum):
    VALID = "VALID"
    AMBIGUOUS = "AMBIGUOUS"
    BLOCKED = "BLOCKED"


class CSGOperationType(str, Enum):
    SUBTRACT = "SUBTRACT"
    UNION = "UNION"
    INTERSECT = "INTERSECT"
    CLIP = "CLIP"


class CSGMode(str, Enum):
    STRUCTURAL_CSG = "STRUCTURAL_CSG"
    DETAIL_CSG = "DETAIL_CSG"


class CSGStatus(str, Enum):
    VALID = "VALID"
    BLOCKED = "BLOCKED"


@dataclass(frozen=True)
class OpeningDiagnostic:
    code: str
    message: str
    severity: str = "INFO"


@dataclass(frozen=True)
class OpeningIntent:
    id: str
    mode: OpeningIntentMode
    opening_type: OpeningType = OpeningType.PASSAGE
    source_region: str | None = None
    target_region: str | None = None
    preferred_position: tuple[float, float] | None = None
    preferred_orientation: WallSide | None = None
    width: float | None = None
    height: float | None = None
    sill_height: float = 0
    head_height: float | None = None
    provenance: str = "USER"
    constraints: tuple[str, ...] = ()

    def __post_init__(self):
        if not self.id:
            raise ValueError("OpeningIntent ID must not be empty")
        for name in ("width", "height"):
            value = getattr(self, name)
            if value is not None and (isinstance(value, bool) or not isfinite(value) or value <= 0):
                raise ValueError(f"OpeningIntent {name} must be positive and finite")
        if not isfinite(self.sill_height) or self.sill_height < 0:
            raise ValueError("OpeningIntent sill_height must be finite and non-negative")
        if self.head_height is not None and (not isfinite(self.head_height) or self.head_height <= 0):
            raise ValueError("OpeningIntent head_height must be positive and finite")
        if self.preferred_position and (len(self.preferred_position) != 2 or
                not all(isfinite(value) for value in self.preferred_position)):
            raise ValueError("OpeningIntent preferred_position must be finite XY")


@dataclass(frozen=True)
class WallTarget:
    region: str
    side: WallSide


@dataclass(frozen=True)
class OpeningCandidate:
    candidate_id: str
    source_region: str
    target_region: str
    relationship: OpeningRelationship
    contact_axis: str | None
    contact_coordinate: float | None
    contact_min_u: float | None
    contact_max_u: float | None
    candidate_position: tuple[float, float] | None
    orientation: WallSide | None
    available_width: float
    available_vertical_interval: tuple[float, float] | None
    supported_opening_types: tuple[OpeningType, ...]
    affected_walls: tuple[WallTarget, ...]
    confidence: str
    provenance: str
    diagnostics: tuple[OpeningDiagnostic, ...]


@dataclass(frozen=True)
class CutVolume:
    bounds: Bounds3D


@dataclass(frozen=True)
class OpeningPlan:
    plan_id: str
    candidate_id: str
    source_region: str
    target_region: str
    opening_type: OpeningType
    position: tuple[float, float] | None
    orientation: WallSide | None
    width: float
    height: float
    sill_height: float
    affected_walls: tuple[WallTarget, ...]
    cut_volume: CutVolume | None
    reconstruction_strategy: str
    status: OpeningPlanStatus
    diagnostics: tuple[OpeningDiagnostic, ...]
    requires_user_review: bool

    @property
    def can_commit(self):
        return self.status is OpeningPlanStatus.VALID


@dataclass(frozen=True)
class CSGOperation:
    operation: CSGOperationType
    mode: CSGMode
    target_id: str
    cut_volume: CutVolume


@dataclass(frozen=True)
class CSGResult:
    status: CSGStatus
    operation: CSGOperation
    removed_brush_ids: tuple[str, ...]
    replacement_brushes: tuple[Brush, ...]
    replacement_roles: tuple[str, ...]
    diagnostics: tuple[OpeningDiagnostic, ...]
    topology_summary: dict[str, object]

    @property
    def valid(self):
        return self.status is CSGStatus.VALID


@dataclass(frozen=True)
class CommittedOpening:
    plan: OpeningPlan
    openings: tuple[tuple[str, WallSide, Opening], ...]
    csg_results: tuple[CSGResult, ...]


def _interval_overlap(a0, a1, b0, b1):
    return max(a0, b0), min(a1, b1)


def _vertical_interval(obj, level):
    return obj.effective_z(level), obj.effective_z(level) + obj.height


def _object_bounds(obj):
    if isinstance(obj, Room):
        return obj.bounds
    return obj.footprint.bounds


def _contact(left, right):
    a, b = _object_bounds(left), _object_bounds(right)
    possibilities = []
    if abs(a.max_x - b.min_x) <= TOLERANCE:
        lo, hi = _interval_overlap(a.min_y, a.max_y, b.min_y, b.max_y)
        if hi - lo > TOLERANCE: possibilities.append(("x", a.max_x, lo, hi, WallSide.EAST, WallSide.WEST))
    if abs(b.max_x - a.min_x) <= TOLERANCE:
        lo, hi = _interval_overlap(a.min_y, a.max_y, b.min_y, b.max_y)
        if hi - lo > TOLERANCE: possibilities.append(("x", a.min_x, lo, hi, WallSide.WEST, WallSide.EAST))
    if abs(a.max_y - b.min_y) <= TOLERANCE:
        lo, hi = _interval_overlap(a.min_x, a.max_x, b.min_x, b.max_x)
        if hi - lo > TOLERANCE: possibilities.append(("y", a.max_y, lo, hi, WallSide.NORTH, WallSide.SOUTH))
    if abs(b.max_y - a.min_y) <= TOLERANCE:
        lo, hi = _interval_overlap(a.min_x, a.max_x, b.min_x, b.max_x)
        if hi - lo > TOLERANCE: possibilities.append(("y", a.min_y, lo, hi, WallSide.SOUTH, WallSide.NORTH))
    return possibilities


def _relationship(left, right):
    contacts = _contact(left, right)
    if len(contacts) == 1: return OpeningRelationship.TOUCHING, contacts[0]
    if len(contacts) > 1: return OpeningRelationship.AMBIGUOUS, None
    a, b = _object_bounds(left), _object_bounds(right)
    dx = max(0, max(a.min_x, b.min_x) - min(a.max_x, b.max_x))
    dy = max(0, max(a.min_y, b.min_y) - min(a.max_y, b.max_y))
    overlap = (min(a.max_x, b.max_x) - max(a.min_x, b.min_x) > TOLERANCE and
               min(a.max_y, b.max_y) - max(a.min_y, b.min_y) > TOLERANCE)
    if overlap: return OpeningRelationship.OVERLAPPING, None
    if (dx * dx + dy * dy) ** 0.5 <= 16: return OpeningRelationship.NEAR, None
    return OpeningRelationship.DISCONNECTED, None


class StructuralOpeningCSG:
    """Controlled rectangular subtraction from one axis-aligned wall brush."""

    def reconstruct(self, target_id: str, wall: Brush, cut: CutVolume,
                    *, axis: str, material: str = "_emptyname", minimum_fragment: float = 8) -> CSGResult:
        operation = CSGOperation(CSGOperationType.SUBTRACT, CSGMode.STRUCTURAL_CSG, target_id, cut)
        bounds = brush_bounds(wall); cutter = cut.bounds
        if axis == "x":
            wall_min_u, wall_max_u = bounds.min_y, bounds.max_y
            opening_min_u, opening_width = cutter.min_y, cutter.max_y - cutter.min_y
        elif axis == "y":
            wall_min_u, wall_max_u = bounds.min_x, bounds.max_x
            opening_min_u, opening_width = cutter.min_x, cutter.max_x - cutter.min_x
        else:
            raise ValueError("Structural opening axis must be x or y")
        opening = Opening(target_id, opening_min_u - wall_min_u, opening_width,
                          cutter.min_z, cutter.max_z - cutter.min_z)
        try:
            fragments = split_wall_around_opening(
                wall_min_u, wall_max_u, bounds.min_z, bounds.max_z, opening_min_u, opening)
        except ValueError as exc:
            diagnostic = OpeningDiagnostic("OPENING_CSG_FAILED", str(exc), "ERROR")
            return CSGResult(CSGStatus.BLOCKED, operation, (), (), (), (diagnostic,),
                             {"original_preserved": True, "replacement_count": 0})
        diagnostics = []
        for fragment in fragments:
            if min(fragment.max_u - fragment.min_u, fragment.max_z - fragment.min_z) < minimum_fragment:
                diagnostics.append(OpeningDiagnostic(
                    "CSG_SLIVER_FRAGMENT", f"{fragment.name} is smaller than {minimum_fragment:g} DU", "ERROR"))
        if diagnostics:
            return CSGResult(CSGStatus.BLOCKED, operation, (), (), (), tuple(diagnostics),
                             {"original_preserved": True, "replacement_count": 0})
        replacements = tuple(self._brush(bounds, fragment, axis, material) for fragment in fragments)
        return CSGResult(CSGStatus.VALID, operation, (target_id,), replacements,
                         tuple(fragment.name.upper() for fragment in fragments), (),
                         {"original_preserved": True, "replacement_count": len(replacements),
                          "convex_replacements": True, "positive_volume": True})

    @staticmethod
    def _brush(bounds, fragment: WallFragment, axis, material):
        if axis == "x":
            return create_box_brush(bounds.min_x, fragment.min_u, fragment.min_z,
                                    bounds.max_x, fragment.max_u, fragment.max_z, material)
        return create_box_brush(fragment.min_u, bounds.min_y, fragment.min_z,
                                fragment.max_u, bounds.max_y, fragment.max_z, material)


class OpeningPlanner:
    def __init__(self, level, *, corner_clearance=8, minimum_separator=8):
        self.level = level
        self.corner_clearance = float(corner_clearance)
        self.minimum_separator = float(minimum_separator)

    def regions(self):
        values = [*self.level.rooms, *self.level.corridors]
        return tuple(sorted(values, key=lambda obj: obj.name))

    def discover(self, intent: OpeningIntent):
        by_name = {obj.name: obj for obj in self.regions()}
        if intent.mode is OpeningIntentMode.EXPLICIT:
            if intent.source_region not in by_name or intent.target_region not in by_name:
                return ()
            pairs = [(by_name[intent.source_region], by_name[intent.target_region])]
        else:
            pairs = combinations(self.regions(), 2)
        output = []
        for left, right in pairs:
            relationship, contact = _relationship(left, right)
            if intent.mode is OpeningIntentMode.AUTO and relationship is OpeningRelationship.DISCONNECTED:
                continue
            z0, z1 = _interval_overlap(*_vertical_interval(left, self.level), *_vertical_interval(right, self.level))
            vertical = (z0, z1) if z1 - z0 > TOLERANCE else None
            diagnostics = []
            if relationship is OpeningRelationship.TOUCHING:
                diagnostics.append(OpeningDiagnostic("OPENING_CANDIDATE_FOUND", "Shared boundary found"))
            elif relationship is OpeningRelationship.OVERLAPPING:
                diagnostics.append(OpeningDiagnostic("OPENING_AMBIGUOUS", "Overlap is evidence requiring review", "WARNING"))
            else:
                diagnostics.append(OpeningDiagnostic("OPENING_NO_SHARED_BOUNDARY", "No unique shared boundary", "WARNING"))
            if contact:
                axis, coordinate, lo, hi, left_side, right_side = contact
                center = (coordinate, (lo + hi) / 2) if axis == "x" else ((lo + hi) / 2, coordinate)
                walls = tuple(target for target in (
                    WallTarget(left.name, left_side) if isinstance(left, Room) else None,
                    WallTarget(right.name, right_side) if isinstance(right, Room) else None,
                ) if target is not None)
                width, orientation = hi - lo, left_side
            else:
                axis = coordinate = lo = hi = center = orientation = None
                walls = (); width = 0
            output.append(OpeningCandidate(
                f"candidate:{left.name}->{right.name}", left.name, right.name, relationship,
                axis, coordinate, lo, hi, center, orientation, width, vertical,
                tuple(OpeningType), walls,
                "HIGH" if relationship is OpeningRelationship.TOUCHING else "REVIEW",
                intent.provenance, tuple(diagnostics)))
        return tuple(sorted(output, key=lambda item: item.candidate_id))

    def plan(self, intent: OpeningIntent, candidate: OpeningCandidate):
        diagnostics = list(candidate.diagnostics)
        status = OpeningPlanStatus.VALID
        if candidate.relationship is not OpeningRelationship.TOUCHING:
            status = (OpeningPlanStatus.AMBIGUOUS if candidate.relationship in
                      (OpeningRelationship.OVERLAPPING, OpeningRelationship.NEAR,
                       OpeningRelationship.AMBIGUOUS) else OpeningPlanStatus.BLOCKED)
        source = self._find(candidate.source_region); target = self._find(candidate.target_region)
        if ((isinstance(source, Room) and source.is_parametric) or
                (isinstance(target, Room) and target.is_parametric) or
                (isinstance(source, Corridor) and source.source_mode is CorridorSourceMode.CENTERLINE) or
                (isinstance(target, Corridor) and target.source_mode is CorridorSourceMode.CENTERLINE)):
            status = OpeningPlanStatus.BLOCKED
            diagnostics.append(OpeningDiagnostic(
                "OPENING_CURVED_GEOMETRY_UNSUPPORTED",
                "Opening reconstruction currently requires axis-aligned legacy wall geometry", "ERROR"))
        if (source.deck_id or "default") != (target.deck_id or "default"):
            status = OpeningPlanStatus.BLOCKED
            diagnostics.append(OpeningDiagnostic("OPENING_DECK_ISOLATION", "Opening cannot cut a different Deck", "ERROR"))
        vertical = candidate.available_vertical_interval
        if vertical is None:
            status = OpeningPlanStatus.BLOCKED; shared_height = 0
            diagnostics.append(OpeningDiagnostic("OPENING_VERTICAL_INTERVAL_MISMATCH", "No shared clear vertical interval", "ERROR"))
        else:
            shared_height = vertical[1] - vertical[0]
        width = float(intent.width if intent.width is not None else min(128, candidate.available_width))
        sill = float(intent.sill_height)
        lintel=max(getattr(source,"wall_thickness",8),getattr(target,"wall_thickness",8)) if intent.opening_type is OpeningType.PASSAGE else 0
        height = float(intent.height if intent.height is not None else max(0, min(128, shared_height - sill - lintel)))
        if intent.opening_type is OpeningType.FULL_HEIGHT and intent.height is None:height=max(0,shared_height-sill)
        if intent.head_height is not None:
            height = float(intent.head_height - sill)
        if width > candidate.available_width + TOLERANCE:
            status = OpeningPlanStatus.BLOCKED
            diagnostics.append(OpeningDiagnostic("OPENING_TOO_WIDE", "Opening exceeds shared wall width", "ERROR"))
        if height <= 0 or sill + height > shared_height + TOLERANCE:
            status = OpeningPlanStatus.BLOCKED
            diagnostics.append(OpeningDiagnostic("OPENING_TOO_TALL", "Opening exceeds shared vertical interval", "ERROR"))
        position = intent.preferred_position or candidate.candidate_position
        if candidate.contact_axis and position:
            u = position[1] if candidate.contact_axis == "x" else position[0]
            opening_min_u, opening_max_u = u - width / 2, u + width / 2
            if (candidate.contact_min_u is None or opening_min_u < candidate.contact_min_u - TOLERANCE or
                    opening_max_u > candidate.contact_max_u + TOLERANCE):
                status = OpeningPlanStatus.BLOCKED
                diagnostics.append(OpeningDiagnostic("OPENING_OUTSIDE_WALL", "Opening lies outside shared boundary", "ERROR"))
            elif (opening_min_u - candidate.contact_min_u < self.corner_clearance - TOLERANCE or
                  candidate.contact_max_u - opening_max_u < self.corner_clearance - TOLERANCE):
                status = OpeningPlanStatus.BLOCKED
                diagnostics.append(OpeningDiagnostic("OPENING_CORNER_CLEARANCE", "Opening is too close to a structural corner", "ERROR"))
        cut = None
        if candidate.contact_axis and position and vertical:
            bottom, top = vertical[0] + sill, vertical[0] + sill + max(0, height)
            thickness = max([getattr(self._find(w.region), "wall_thickness", 8) for w in candidate.affected_walls] or [8])
            if candidate.contact_axis == "x":
                cut = CutVolume(Bounds3D(candidate.contact_coordinate-thickness, candidate.contact_coordinate+thickness,
                                         position[1]-width/2, position[1]+width/2, bottom, top))
            else:
                cut = CutVolume(Bounds3D(position[0]-width/2, position[0]+width/2,
                                         candidate.contact_coordinate-thickness, candidate.contact_coordinate+thickness,
                                         bottom, top))
        if status is OpeningPlanStatus.VALID:
            conflicts = self._opening_conflicts(candidate, position, width, vertical[0] + sill if vertical else 0,
                                                height)
            if conflicts:
                status = OpeningPlanStatus.BLOCKED
                diagnostics.append(OpeningDiagnostic("OPENING_CONFLICT", "Opening conflicts with: " + ", ".join(conflicts), "ERROR"))
        return OpeningPlan(f"plan:{intent.id}", candidate.candidate_id, candidate.source_region,
                           candidate.target_region, intent.opening_type, position,
                           intent.preferred_orientation or candidate.orientation, width, height, sill,
                           candidate.affected_walls, cut, "RECTANGULAR_CONVEX_RECONSTRUCTION",
                           status, tuple(diagnostics), status is OpeningPlanStatus.AMBIGUOUS)

    def preview_csg(self, plan: OpeningPlan):
        if not plan.can_commit or plan.cut_volume is None:
            return ()
        results = []
        engine = StructuralOpeningCSG()
        for target in plan.affected_walls:
            room = self._find(target.region)
            wall = room._generate_wall_brushes(target.side, self.level)[0]
            axis = "x" if target.side in (WallSide.WEST, WallSide.EAST) else "y"
            results.append(engine.reconstruct(f"{room.name}:{target.side.value}", wall,
                                               plan.cut_volume, axis=axis, material=room.material,
                                               minimum_fragment=self.corner_clearance))
        return tuple(results)

    def commit(self, plan: OpeningPlan):
        if not plan.can_commit:
            raise ValueError("OPENING_BLOCKED: plan cannot be committed")
        results = self.preview_csg(plan)
        if not results or any(not result.valid for result in results):
            raise ValueError("CSG_TRANSACTION_ABORTED: original geometry preserved")
        staged = []
        for target in plan.affected_walls:
            room = self._find(target.region)
            axis = "x" if target.side in (WallSide.WEST, WallSide.EAST) else "y"
            u = plan.position[1] if axis == "x" else plan.position[0]
            start = room.y if axis == "x" else room.x
            bottom = room.effective_z(self.level) + plan.sill_height
            opening = Opening(plan.plan_id, u - plan.width / 2 - start, plan.width, bottom, plan.height)
            room.validate_wall_opening(target.side, opening, self.level)
            staged.append((room, target.side, opening))
        for room, side, opening in staged:
            room.openings.setdefault(side, []).append(opening)
        record = CommittedOpening(plan, tuple((room.name, side, opening) for room, side, opening in staged), results)
        self.level.opening_records.append(record)
        return record

    def _find(self, name):
        for obj in self.regions():
            if obj.name == name: return obj
        raise ValueError(f"Unknown architectural region: {name}")

    def _opening_conflicts(self, candidate, position, width, bottom, height):
        if not position: return ()
        conflicts = []
        for target in candidate.affected_walls:
            room = self._find(target.region)
            axis = "x" if target.side in (WallSide.WEST, WallSide.EAST) else "y"
            u = position[1] if axis == "x" else position[0]
            start = room.y if axis == "x" else room.x
            new_min, new_max = u - width/2 - start, u + width/2 - start
            for existing in room.openings.get(target.side, ()):
                horizontal_gap = max(existing.offset - new_max, new_min - (existing.offset + existing.width))
                vertical_overlap = min(existing.top_z, bottom + height) - max(existing.bottom_z, bottom)
                if vertical_overlap > TOLERANCE and horizontal_gap < self.minimum_separator - TOLERANCE:
                    conflicts.append(existing.name)
        return tuple(sorted(set(conflicts)))
