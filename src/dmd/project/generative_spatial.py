"""Adapters to existing domain geometry; no live project retained by queries."""

from dataclasses import asdict

from dmd.core.connector_placement import ConnectorReservation
from dmd.core.connector_validation import Bounds3D
from dmd.core.decomposition import decompose_to_convex
from dmd.core.footprint import Footprint2D, Point2D
from dmd.core.generative.contracts import FrozenJSON
from dmd.core.geometry import create_convex_prism_brush
from dmd.project.physical_authoring import AuthoringStatus, PhysicalCSGService
from dmd.project.physical_editing import PlaneSolidService, PhysicalSafetyStatus


class ProjectSpatialGeometry:
    """Stateless bridge; input Brushes are detached from immutable snapshots."""

    def _metrics(self, brush):
        report = PlaneSolidService().analyze(brush)
        if report.status is PhysicalSafetyStatus.BLOCKED:
            raise ValueError(f"{report.code}: {report.message}")
        return report.metrics

    def bounds(self, brush):
        x0, y0, z0, x1, y1, z1 = self._metrics(brush).bounds
        return Bounds3D(x0, x1, y0, y1, z0, z1)

    def vertices(self, brush):
        return self._metrics(brush).vertices

    def _checked(self, proposal):
        if proposal.status not in {AuthoringStatus.ACCEPTED, AuthoringStatus.EMPTY}:
            raise ValueError("; ".join(d.code for d in proposal.diagnostics) or "CSG_UNRESOLVED")
        return proposal.brushes

    def intersects(self, first, second):
        return bool(self._checked(PhysicalCSGService().intersect(first, second)))

    def subtract(self, first, second):
        return tuple(self._checked(PhysicalCSGService().subtract(first, second)))

    def region_solids(self, footprint, z, height):
        shape = Footprint2D(points=[Point2D(*p) for p in footprint])
        return tuple(create_convex_prism_brush([(p.x, p.y) for p in part.vertices], z, z + height)
                     for part in decompose_to_convex(shape))


def capture_query_data(project, deck_objects, connector_reservations=None):
    """Called on the same detached project as the M17.1 resolver.

    Reservations, when supplied, are the real existing Level inventory. None
    means unavailable, whereas an explicitly supplied empty tuple means empty.
    This function never creates or persists a Reserved Areas model.
    """
    physical = []
    for obj in sorted(project.physical_world.objects, key=lambda o: o.id):
        for index, brush in enumerate(obj.brushes):
            record = {"id": f"{obj.id}/brush/{index}", "object_id": obj.id, "brush_index": index}
            # Support identity must survive the same revision check as its planes.
            props = obj.properties
            for field in ("brush_roles", "brush_ids"):
                values = props.get(field) or ()
                record[field] = values[index] if index < len(values) else None
            record["owner"] = obj.semantic_object_id
            record["support"] = {k: props.get(k) for k in (
                "deck_id", "physical_hidden", "physical_locked", "physical_manual_divergence",
                "physical_group_state", "physical_group_transform_revision", "provenance")}
            if index == 0:
                # A multi-brush receipt belongs to the group. Capture it just once.
                record["support_receipt"] = props.get("generation") or props.get("structural_replacement")
            try:
                ProjectSpatialGeometry().bounds(brush)
                record["geometry"] = asdict(brush)
            except ValueError as exc:
                record["geometry"] = None
                record["error"] = str(exc)
            physical.append(record)
    openings = []
    for record in project.physical_world.openings:
        try:
            openings.append(FrozenJSON.capture(record).read())
        except (ValueError, TypeError) as exc:
            openings.append({"id": record.get("id", "unknown"), "error": str(exc)})
    # Canonical content sorting also handles equal/missing record IDs.
    openings.sort(key=lambda r: FrozenJSON.capture(r).text)
    covered = {r.get("semantic_object_id", r.get("id")) for r in openings}
    unresolved = sorted(o.id for o in deck_objects if o.kind.upper() in {"OPENING", "DOOR"} and o.id not in covered)
    deck_ids = {o.id for o in deck_objects}
    materialized_pairs = {frozenset((r.get("source_semantic_id"), r.get("target_semantic_id"))) for r in openings}
    for relation in project.semantic_world.relationships:
        pair = frozenset((relation.get("source_id"), relation.get("target_id")))
        declared_opening = (
            relation.get("kind") == "OPENING_BOUNDARY" and relation.get("relationship") in {"EXACT", "TOUCHING"}
        ) or (
            relation.get("contract") == "SVG_AUTHORING_V2" and relation.get("relationship") == "EXACT"
            and relation.get("opening_eligible")
        )
        if declared_opening and pair.intersection(deck_ids) and pair not in materialized_pairs:
            unresolved.append(str(relation.get("id", "unmaterialized opening boundary")))
    unresolved.sort()
    reservations = None
    if connector_reservations is not None:
        reservations = []
        for item in connector_reservations:
            if not isinstance(item, ConnectorReservation):
                raise TypeError("Expected existing ConnectorReservation values")
            b = item.footprint
            reservations.append({
                "id": item.reservation_id, "source_region": item.source_region,
                "target_region": item.target_region, "status": item.status,
                "bounds": [b.min_x, b.min_y, item.min_z, b.max_x, b.max_y, item.max_z],
            })
        reservations.sort(key=lambda r: FrozenJSON.capture(r).text)
    return FrozenJSON.capture({
        "version": 1,
        "semantic_objects": [asdict(o) for o in deck_objects],
        "relationships": sorted(project.semantic_world.relationships, key=lambda r: FrozenJSON.capture(r).text),
        "physical_brushes": physical,
        "openings": openings,
        "unresolved_openings": unresolved,
        "connector_reservations": reservations,
    })
