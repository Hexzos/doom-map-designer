"""Persistent authoring revisions, selective locks, and derived build status."""

from __future__ import annotations

from enum import Enum

from dmd.project.model import DMDProject, SemanticObject


class PhysicalStatus(str, Enum):
    NOT_GENERATED = "NOT_GENERATED"
    CURRENT = "CURRENT"
    AUTHORING_MODIFIED = "AUTHORING_MODIFIED"
    PHYSICAL_STALE = "PHYSICAL_STALE"
    BLOCKED = "BLOCKED"
    WARNING = "WARNING"


def authoring_revision(obj: SemanticObject) -> int:
    return int(obj.properties.get("authoring_revision", obj.properties.get("geometry_revision", 0)))


def physical_revision(obj: SemanticObject) -> int | None:
    value = obj.properties.get("physical_revision")
    return None if value is None else int(value)


def advance_authoring_properties(obj: SemanticObject, operation: str, **updates) -> dict:
    properties = dict(obj.properties)
    revision = authoring_revision(obj) + 1
    properties.update(updates)
    properties.update(authoring_revision=revision, geometry_revision=revision,
                      authoring_last_operation=operation, brush_safe="NOT_EVALUATED")
    return properties


def effective_authoring_locked(project: DMDProject, obj: SemanticObject) -> bool:
    if "authoring_locked" in obj.properties:
        return bool(obj.properties["authoring_locked"])
    from dmd.project.authoring import object_is_committed
    return object_is_committed(project, obj)


def derive_physical_status(obj: SemanticObject, safety_status: str | None = None) -> PhysicalStatus:
    if safety_status == "BLOCKED":
        return PhysicalStatus.BLOCKED
    if safety_status == "WARNING":
        return PhysicalStatus.WARNING
    physical = physical_revision(obj)
    if physical is None:
        return PhysicalStatus.NOT_GENERATED
    if physical == authoring_revision(obj):
        return PhysicalStatus.CURRENT
    return PhysicalStatus.PHYSICAL_STALE
