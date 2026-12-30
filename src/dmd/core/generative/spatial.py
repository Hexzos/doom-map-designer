"""Deterministic snapshot queries; exact solid operations are injected, not copied."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isclose, isfinite, sqrt
from typing import Generic, Protocol, TypeVar

from dmd.core.connector_validation import Bounds3D, aggregate_bounds
from dmd.core.footprint import Footprint2D, Point2D
from dmd.core.geometry import Brush, Plane, SurfaceState, create_box_brush
from .contracts import FrozenJSON, GeneratedCandidate, GeneratorContext, GeneratorDiagnostic

T = TypeVar("T")
EPSILON = 1e-6


class QueryState(str, Enum):
    RESOLVED = "RESOLVED"
    UNAVAILABLE = "UNAVAILABLE"


class ConstraintState(str, Enum):
    SATISFIED = "SATISFIED"
    VIOLATED = "VIOLATED"
    NOT_EVALUATED = "NOT_EVALUATED"


@dataclass(frozen=True)
class QueryResult(Generic[T]):
    state: QueryState
    value: T | None
    diagnostics: tuple[GeneratorDiagnostic, ...] = ()


@dataclass(frozen=True)
class ConstraintEvaluation:
    name: str
    state: ConstraintState
    diagnostics: tuple[GeneratorDiagnostic, ...] = ()


@dataclass(frozen=True)
class ConstraintReport:
    evaluations: tuple[ConstraintEvaluation, ...]

    @property
    def state(self) -> ConstraintState:
        states = {item.state for item in self.evaluations}
        if ConstraintState.VIOLATED in states:
            return ConstraintState.VIOLATED
        if not states or ConstraintState.NOT_EVALUATED in states:
            return ConstraintState.NOT_EVALUATED
        return ConstraintState.SATISFIED


class SpatialGeometry(Protocol):
    """Stateless bridge to existing solid safety, CSG and decomposition services."""

    def bounds(self, brush: Brush) -> Bounds3D: ...
    def vertices(self, brush: Brush) -> tuple[tuple[float, float, float], ...]: ...
    def intersects(self, first: Brush, second: Brush) -> bool: ...
    def subtract(self, first: Brush, second: Brush) -> tuple[Brush, ...]: ...
    def region_solids(self, footprint: tuple[tuple[float, float], ...], z: float, height: float) -> tuple[Brush, ...]: ...


def unavailable(code: str, message: str, value=None) -> QueryResult:
    return QueryResult(QueryState.UNAVAILABLE, value, (GeneratorDiagnostic(code, message, "WARNING"),))


def _box(bounds: Bounds3D) -> Brush:
    return create_box_brush(bounds.min_x, bounds.min_y, bounds.min_z,
                            bounds.max_x, bounds.max_y, bounds.max_z)


def _record_bounds(values) -> Bounds3D:
    # Existing PhysicalWorld opening records use XYZ minima followed by maxima.
    if not isinstance(values, (list, tuple)) or len(values) != 6 or any(
        type(v) not in (int, float) or not isfinite(v) for v in values
    ) or any(values[i] >= values[i + 3] for i in range(3)):
        raise ValueError("A finite positive 3D volume is required")
    return Bounds3D(values[0], values[3], values[1], values[4], values[2], values[5])


def _brush(record: dict) -> Brush:
    return Brush([Plane(**p) for p in record["planes"]], record["material"],
                 [SurfaceState(**s) for s in record["surfaces"]])


class SpatialQueries:
    def __init__(self, context: GeneratorContext, geometry: SpatialGeometry):
        self.context = context
        self.geometry = geometry

    def _data(self) -> dict:
        if self.context.query_data is None:
            return {}
        data = self.context.query_data.read()
        return data if data.get("version") == 1 else {}

    def region_bounds(self, source_id: str) -> QueryResult[Bounds3D]:
        regions = [r for r in self.context.spatial.read().get("regions", ()) if source_id in r["source_ids"]]
        if not regions:
            return unavailable("REGION_UNRESOLVED", f"No resolved volume for {source_id}.")
        try:
            bounds = []
            for region in regions:
                xy = Footprint2D(points=[Point2D(*p) for p in region["footprint"]]).bounds
                bounds.append(_record_bounds((xy.min_x, xy.min_y, region["base_z"],
                                              xy.max_x, xy.max_y, region["base_z"] + region["height"])))
            return QueryResult(QueryState.RESOLVED, aggregate_bounds(bounds))
        except (ValueError, KeyError, TypeError) as exc:
            return unavailable("REGION_BOUNDS_UNAVAILABLE", str(exc))

    def deck_bounds(self) -> QueryResult[Bounds3D]:
        """Derived semantic envelope, never an invented authored Deck boundary."""
        data = self._data()
        if not data or self.context.deck.read() is None:
            return unavailable("DECK_BOUNDS_UNAVAILABLE", "No captured Deck member inventory.")
        ids = [o["id"] for o in data["semantic_objects"] if o["kind"].upper() in {"ROOM", "CORRIDOR", "SOLID", "CRAWLSPACE", "SHAFT"}]
        bounds = [self.region_bounds(source_id) for source_id in ids]
        if not bounds or any(b.state is QueryState.UNAVAILABLE for b in bounds):
            return unavailable("DECK_BOUNDS_UNAVAILABLE", "Not all volumetric Deck members have resolved bounds.")
        return QueryResult(QueryState.RESOLVED, aggregate_bounds(b.value for b in bounds),
                           (GeneratorDiagnostic("DERIVED_DECK_ENVELOPE", "Bounds derive from captured semantic members, not an authored Deck boundary.", "INFO"),))

    def relations(self, source_id: str) -> QueryResult[FrozenJSON]:
        data = self._data()
        if not data or source_id not in ({o["id"] for o in data["semantic_objects"]} | {o.get("id") for o in data["openings"]}):
            return unavailable("RELATIONS_UNAVAILABLE", "Source is absent from the captured Deck.")
        spatial = self.context.spatial.read()
        return QueryResult(QueryState.RESOLVED, FrozenJSON.capture({
            "spatial": [r for r in spatial.get("relationships", ()) if source_id in (r["first_id"], r["second_id"])],
            "authored": [r for r in data["relationships"] if source_id in (r.get("source_id"), r.get("target_id"))],
            "openings": [r for r in data["openings"] if source_id in (r.get("source_semantic_id"), r.get("target_semantic_id"), r.get("id"))],
        }))

    def physical_brushes(self) -> QueryResult[tuple[GeneratedCandidate, ...]]:
        data = self._data()
        if not data:
            return unavailable("PHYSICAL_INVENTORY_UNAVAILABLE", "Context predates the physical snapshot adapter.")
        brushes, diagnostics = [], []
        for record in data["physical_brushes"]:
            try:
                if record.get("error"):
                    raise ValueError(record["error"])
                brush = _brush(record["geometry"])
                self.geometry.bounds(brush)
                # Reuse the immutable geometry wrapper without assigning semantic ownership.
                brushes.append(GeneratedCandidate.from_brush(record["id"], (), brush))
            except (ValueError, KeyError, TypeError) as exc:
                diagnostics.append(GeneratorDiagnostic("PHYSICAL_BRUSH_UNRESOLVED", f"{record['id']}: {exc}", "WARNING"))
        return QueryResult(QueryState.UNAVAILABLE if diagnostics else QueryState.RESOLVED,
                           tuple(brushes), tuple(diagnostics))

    def intersections(self, candidate: GeneratedCandidate) -> QueryResult[tuple[str, ...]]:
        inventory = self.physical_brushes()
        hits, diagnostics = [], list(inventory.diagnostics)
        try:
            solid = candidate.to_brush()
            self.geometry.bounds(solid)
            for item in inventory.value or ():
                if self.geometry.intersects(solid, item.to_brush()):
                    hits.append(item.id)
        except ValueError as exc:
            diagnostics.append(GeneratorDiagnostic("INTERSECTION_UNRESOLVED", str(exc), "WARNING"))
        return QueryResult(QueryState.UNAVAILABLE if diagnostics else QueryState.RESOLVED, tuple(hits), tuple(diagnostics))

    def reserved_areas(self) -> QueryResult[FrozenJSON]:
        reservations = self._data().get("connector_reservations")
        if reservations is None:
            return unavailable("RESERVATIONS_UNAVAILABLE", "DMDProject has no reservation inventory; supply existing Level.connector_reservations explicitly.")
        return QueryResult(QueryState.RESOLVED, FrozenJSON.capture(reservations))

    def _outcome(self, name: str, satisfied: bool, code: str, message: str) -> ConstraintEvaluation:
        return ConstraintEvaluation(name, ConstraintState.SATISFIED if satisfied else ConstraintState.VIOLATED,
                                    () if satisfied else (GeneratorDiagnostic(code, message),))

    def _unknown(self, name: str, code: str, message: str) -> ConstraintEvaluation:
        return ConstraintEvaluation(name, ConstraintState.NOT_EVALUATED,
                                    (GeneratorDiagnostic(code, message, "WARNING"),))

    def within_scope(self, candidate: GeneratedCandidate) -> ConstraintEvaluation:
        ids = {s.semantic_id for s in self.context.sources}
        regions = [r for r in self.context.spatial.read().get("regions", ()) if ids.intersection(r["source_ids"])]
        if not ids or not ids.issubset({s for r in regions for s in r["source_ids"]}):
            return self._unknown("scope", "SCOPE_UNRESOLVED", "Selected sources lack resolved volume geometry.")
        try:
            remainder = (candidate.to_brush(),)
            self.geometry.bounds(remainder[0])
            for region in regions:
                for cutter in self.geometry.region_solids(tuple(tuple(p) for p in region["footprint"]), region["base_z"], region["height"]):
                    remainder = tuple(piece for brush in remainder for piece in self.geometry.subtract(brush, cutter))
                    if len(remainder) > 256:
                        return self._unknown("scope", "SCOPE_COMPLEXITY_LIMIT", "Containment exceeded 256 transient fragments.")
            return self._outcome("scope", not remainder, "OUTSIDE_SCOPE", "Candidate extends beyond the resolved scope union.")
        except ValueError as exc:
            return self._unknown("scope", "SCOPE_UNRESOLVED", str(exc))

    def within_deck(self, candidate: GeneratedCandidate) -> ConstraintEvaluation:
        bounds = self.deck_bounds()
        if bounds.state is QueryState.UNAVAILABLE:
            return ConstraintEvaluation("deck", ConstraintState.NOT_EVALUATED, bounds.diagnostics)
        try:
            result = self._outcome("deck", bounds.value.contains(self.geometry.bounds(candidate.to_brush())),
                                   "OUTSIDE_DECK_ENVELOPE", "Candidate exceeds the derived Deck envelope.")
            return ConstraintEvaluation(result.name, result.state, bounds.diagnostics + result.diagnostics)
        except ValueError as exc:
            return self._unknown("deck", "CANDIDATE_UNRESOLVED", str(exc))

    def on_grid(self, candidate: GeneratedCandidate) -> ConstraintEvaluation:
        try:
            # Membership check only: no snapping, rounding policy or new GridService.
            vertices = self.geometry.vertices(candidate.to_brush())
            step = self.context.grid_step
            return self._outcome("grid", all(isclose(v / step, round(v / step), rel_tol=0, abs_tol=EPSILON / step)
                                                for point in vertices for v in point),
                                 "OFF_GRID", "Candidate vertices do not lie on the active absolute grid.")
        except ValueError as exc:
            return self._unknown("grid", "CANDIDATE_UNRESOLVED", str(exc))

    def unoccupied(self, candidate: GeneratedCandidate) -> ConstraintEvaluation:
        hits = self.intersections(candidate)
        if hits.value:
            return self._outcome("collision", False, "PHYSICAL_COLLISION", ", ".join(hits.value))
        if hits.state is QueryState.UNAVAILABLE:
            return ConstraintEvaluation("collision", ConstraintState.NOT_EVALUATED, hits.diagnostics)
        return ConstraintEvaluation("collision", ConstraintState.SATISFIED)

    def _avoid_volumes(self, candidate: GeneratedCandidate, records: list[dict], name: str,
                       missing: tuple[str, ...] = ()) -> ConstraintEvaluation:
        unknown = list(missing)
        try:
            solid = candidate.to_brush()
            self.geometry.bounds(solid)
        except ValueError as exc:
            return self._unknown(name, "CANDIDATE_UNRESOLVED", str(exc))
        for record in records:
            try:
                volume = _box(_record_bounds(record.get("bounds")))
                if self.geometry.intersects(solid, volume):
                    return self._outcome(name, False, f"{name.upper()}_BLOCKED", f"Candidate occupies {record.get('id', 'unnamed volume')}.")
            except (ValueError, TypeError) as exc:
                unknown.append(f"{record.get('id', 'unnamed')}: {exc}")
        if unknown:
            return self._unknown(name, f"{name.upper()}_UNRESOLVED", "; ".join(unknown))
        return ConstraintEvaluation(name, ConstraintState.SATISFIED)

    def respects_openings(self, candidate: GeneratedCandidate) -> ConstraintEvaluation:
        data = self._data()
        if not data:
            return self._unknown("openings", "OPENINGS_UNAVAILABLE", "No captured opening inventory.")
        return self._avoid_volumes(candidate, data["openings"], "openings", tuple(data["unresolved_openings"]))

    def respects_reservations(self, candidate: GeneratedCandidate) -> ConstraintEvaluation:
        data = self.reserved_areas()
        if data.state is QueryState.UNAVAILABLE:
            return ConstraintEvaluation("reservations", ConstraintState.NOT_EVALUATED, data.diagnostics)
        return self._avoid_volumes(candidate, data.value.read(), "reservations")

    def clearance(self, candidate: GeneratedCandidate, minimum: float) -> ConstraintEvaluation:
        """Euclidean brush separation: exact for boxes, certified lower bounds otherwise.

        No existing general convex-distance service exists. An inconclusive lower
        bound is NOT_EVALUATED, never a fabricated exact measurement or failure.
        """
        if type(minimum) not in (int, float) or not isfinite(minimum) or minimum < 0:
            return self._unknown("clearance", "INVALID_CLEARANCE", "Minimum must be finite and non-negative.")
        inventory = self.physical_brushes()
        unknown = [d.message for d in inventory.diagnostics]
        try:
            solid = candidate.to_brush()
            first = self.geometry.bounds(solid)
            for other in inventory.value or ():
                brush = other.to_brush()
                second = self.geometry.bounds(brush)
                if self.geometry.intersects(solid, brush):
                    return self._outcome("clearance", False, "CLEARANCE_COLLISION", f"Candidate intersects {other.id}.")
                gap = sqrt(sum(max(0, lo2 - hi1, lo1 - hi2) ** 2 for lo1, hi1, lo2, hi2 in (
                    (first.min_x, first.max_x, second.min_x, second.max_x),
                    (first.min_y, first.max_y, second.min_y, second.max_y),
                    (first.min_z, first.max_z, second.min_z, second.max_z))))
                if gap + EPSILON >= minimum:
                    continue
                # CSG proves whether a solid actually fills its AABB.
                boxes = not self.geometry.subtract(_box(first), solid) and not self.geometry.subtract(_box(second), brush)
                if boxes:
                    return self._outcome("clearance", False, "INSUFFICIENT_CLEARANCE", f"{other.id}: {gap:g} < {minimum:g}.")
                unknown.append(f"{other.id}: bounds gap {gap:g} cannot establish exact convex clearance {minimum:g}.")
        except ValueError as exc:
            unknown.append(str(exc))
        if unknown:
            return self._unknown("clearance", "CLEARANCE_UNRESOLVED", "; ".join(unknown))
        return ConstraintEvaluation("clearance", ConstraintState.SATISFIED)

    def evaluate(self, candidate: GeneratedCandidate, *, minimum_clearance: float = 0,
                 require_reservations: bool = False) -> ConstraintReport:
        results = [self.within_scope(candidate), self.within_deck(candidate), self.on_grid(candidate),
                   self.unoccupied(candidate), self.respects_openings(candidate), self.clearance(candidate, minimum_clearance)]
        if any(d.severity == "ERROR" for d in self.context.diagnostics):
            results.append(self._unknown("context", "CONTEXT_NOT_READY", "Captured context has unresolved errors."))
        if require_reservations:
            results.append(self.respects_reservations(candidate))
        return ConstraintReport(tuple(results))
