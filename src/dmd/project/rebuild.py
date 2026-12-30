"""Relationship-driven structural dependency and rebuild planning."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import copy

from dmd.project.authoring import display_kind
from dmd.project.model import DMDProject


class DependencyClass(str, Enum):
    STRUCTURAL = "STRUCTURAL"
    LOGICAL = "LOGICAL"
    SPATIAL_FUTURE = "SPATIAL_FUTURE"


class RebuildUnitType(str, Enum):
    ROOM_HOLLOW = "ROOM_HOLLOW"
    CORRIDOR_HOLLOW = "CORRIDOR_HOLLOW"
    SOLID = "SOLID"
    OPENING_BOUNDARY = "OPENING_BOUNDARY"
    CONNECTOR_BOUNDARY = "CONNECTOR_BOUNDARY"
    VOID = "VOID"


class RebuildScope(str, Enum):
    SELECTED_ONLY = "SELECTED_ONLY"
    AFFECTED = "AFFECTED"
    ALL = "ALL"


@dataclass(frozen=True)
class StructuralDependency:
    source_id: str
    target_id: str
    dependency_class: DependencyClass
    relationship_id: str = ""


@dataclass(frozen=True)
class StructuralRebuildUnit:
    id: str
    unit_type: RebuildUnitType
    semantic_object_ids: tuple[str, ...]
    future_physical_ids: tuple[str, ...]
    dependencies: tuple[str, ...]


@dataclass(frozen=True)
class RebuildPlan:
    scope: RebuildScope
    selected_ids: tuple[str, ...]
    affected_ids: tuple[str, ...]
    units: tuple[StructuralRebuildUnit, ...]


@dataclass(frozen=True)
class DirtyRegion:
    min_x: float; min_y: float; min_z: float
    max_x: float; max_y: float; max_z: float


def dirty_region(old_points, new_points, old_z=0.0, new_z=0.0, old_height=0.0, new_height=0.0):
    points = tuple(old_points) + tuple(new_points)
    if not points:
        return None
    xs = [p[0] for p in points]; ys = [p[1] for p in points]
    return DirtyRegion(min(xs), min(ys), min(old_z, new_z), max(xs), max(ys),
                       max(old_z + old_height, new_z + new_height))


class DependencyAnalyzer:
    def dependencies(self, project: DMDProject) -> tuple[StructuralDependency, ...]:
        known = {obj.id for obj in project.semantic_world.objects}
        result = []
        for index, relation in enumerate(project.semantic_world.relationships):
            relation_id = str(relation.get("id", f"relationship:{index}"))
            kind = str(relation.get("kind", relation.get("type", ""))).upper()
            values = []
            for key in ("source_id", "target_id", "object_id", "host_id", "opening_id", "connector_id"):
                value = relation.get(key)
                if isinstance(value, str) and value in known and value not in values:
                    values.append(value)
            for value in relation.get("members", ()):
                if value in known and value not in values:
                    values.append(value)
            category = DependencyClass.LOGICAL if "LOGICAL" in kind or ("DIAGNOSTIC" in kind and not relation.get("structural_dependency")) else DependencyClass.STRUCTURAL
            for first in values:
                for second in values:
                    if first != second:
                        result.append(StructuralDependency(first, second, category, relation_id))
        return tuple(sorted(set(result), key=lambda item: (item.source_id, item.target_id, item.relationship_id)))

    def affected_ids(self, project: DMDProject, selected_ids) -> tuple[str, ...]:
        affected = set(selected_ids)
        dependencies = self.dependencies(project)
        # A structural relationship identifies the directly shared rebuild
        # boundary.  Expanding transitively would rebuild an entire connected
        # floor plan (room -> corridor -> unrelated room), defeating selective
        # preservation.  Each generated neighbour will, in turn, regenerate
        # the shared opening records for its own boundary.
        selected = set(affected)
        for item in dependencies:
            if item.dependency_class is DependencyClass.STRUCTURAL and item.source_id in selected:
                affected.add(item.target_id)
        return tuple(sorted(affected))


class RebuildAnalyzer:
    def __init__(self, dependencies: DependencyAnalyzer | None = None):
        self.dependencies = dependencies or DependencyAnalyzer()

    def plan(self, project: DMDProject, selected_ids=(), scope=RebuildScope.AFFECTED) -> RebuildPlan:
        snapshot = copy.deepcopy(project.physical_world)
        selected = tuple(sorted(set(selected_ids)))
        if scope is RebuildScope.ALL:
            affected = tuple(sorted(obj.id for obj in project.semantic_world.objects))
        elif scope is RebuildScope.SELECTED_ONLY:
            affected = selected
        else:
            affected = self.dependencies.affected_ids(project, selected)
        deps = self.dependencies.dependencies(project)
        objects = {obj.id: obj for obj in project.semantic_world.objects}
        units = []
        for object_id in affected:
            obj = objects.get(object_id)
            if obj is None: continue
            kind = display_kind(obj.kind)
            unit_type = _unit_type(kind)
            if unit_type is None: continue
            linked = tuple(sorted(item.target_id for item in deps if item.source_id == object_id))
            units.append(StructuralRebuildUnit(f"rebuild:{object_id}", unit_type, (object_id,),
                         tuple(sorted(obj.generated_object_ids)), linked))
        if project.physical_world != snapshot:
            raise RuntimeError("REBUILD_ANALYSIS_MUTATED_PHYSICAL_WORLD")
        return RebuildPlan(scope, selected, affected, tuple(units))


def _unit_type(kind):
    return {"ROOM": RebuildUnitType.ROOM_HOLLOW, "CORRIDOR": RebuildUnitType.CORRIDOR_HOLLOW,
            "SOLID": RebuildUnitType.SOLID, "OPENING": RebuildUnitType.OPENING_BOUNDARY,
            "DOOR": RebuildUnitType.OPENING_BOUNDARY, "STAIR": RebuildUnitType.CONNECTOR_BOUNDARY,
            "LIFT": RebuildUnitType.CONNECTOR_BOUNDARY, "MOVING_PLATFORM": RebuildUnitType.CONNECTOR_BOUNDARY,
            "VOID": RebuildUnitType.VOID}.get(kind)
