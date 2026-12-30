"""Named logical Location Zones stored through the extensible DMD v1 boundary."""

from __future__ import annotations

from dataclasses import dataclass

from dmd.project.model import DMDProject


EXTENSION_KEY = "org.doom-map-designer.locations-v1"


@dataclass(frozen=True)
class LocationZone:
    id: str
    internal_name: str
    display_name: str
    member_object_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class LocationDiagnostic:
    code: str
    location_id: str
    message: str


class LocationService:
    def all(self, project: DMDProject) -> tuple[LocationZone, ...]:
        payload = project.extensions.get(EXTENSION_KEY, {})
        return tuple(LocationZone(item["id"], item["internal_name"], item.get("display_name", item["internal_name"]),
                                  tuple(item.get("member_object_ids", ())))
                     for item in payload.get("locations", ()))

    def replace(self, project: DMDProject, locations) -> None:
        project.extensions[EXTENSION_KEY] = {"locations": [
            {"id": item.id, "internal_name": item.internal_name, "display_name": item.display_name,
             "member_object_ids": sorted(set(item.member_object_ids))}
            for item in sorted(locations, key=lambda value: value.id)]}

    def validate(self, project: DMDProject) -> tuple[LocationDiagnostic, ...]:
        diagnostics = []
        locations = self.all(project)
        valid_ids = {obj.id for obj in project.semantic_world.objects}
        ids, names = set(), set()
        for zone in locations:
            if zone.id in ids:
                diagnostics.append(LocationDiagnostic("DUPLICATE_LOCATION_ID", zone.id, "Location ID is duplicated."))
            if zone.internal_name in names:
                diagnostics.append(LocationDiagnostic("DUPLICATE_LOCATION_NAME", zone.id, "Internal name is duplicated."))
            ids.add(zone.id); names.add(zone.internal_name)
            for member in zone.member_object_ids:
                if member not in valid_ids:
                    diagnostics.append(LocationDiagnostic("MISSING_LOCATION_MEMBER", zone.id,
                        f"Member {member} no longer exists."))
        return tuple(diagnostics)
