"""Integrity validation for authoritative native project state."""

from math import isfinite
from typing import Any
import re

from dmd.project.model import DMD_FORMAT_VERSION, DMDProject, ImportState


class DmdValidationError(ValueError):
    pass


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$")


def _valid_id(value: Any, label: str) -> None:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise DmdValidationError(f"INVALID_ID: {label}")


def _finite_tree(value: Any, path: str = "project") -> None:
    if isinstance(value, float) and not isfinite(value):
        raise DmdValidationError(f"NON_FINITE_NUMBER: {path}")
    if isinstance(value, dict):
        for key, item in value.items(): _finite_tree(item, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value): _finite_tree(item, f"{path}[{index}]")


def validate_project(project: DMDProject) -> None:
    if project.format_version != DMD_FORMAT_VERSION:
        raise DmdValidationError(f"UNSUPPORTED_FORMAT_VERSION: {project.format_version}")
    _valid_id(project.identity.id, "project.id")
    if not project.identity.name.strip(): raise DmdValidationError("PROJECT_NAME_REQUIRED")
    if not isfinite(project.coordinate_system.units_per_doom_unit):
        raise DmdValidationError("INVALID_COORDINATE_SYSTEM")
    collections = {"deck": project.decks, "source": project.sources,
                   "import": project.imports, "semantic": project.semantic_world.objects,
                   "physical": project.physical_world.objects,
                   "mesh": project.imported_meshes}
    all_ids: dict[str, str] = {}
    for label, values in collections.items():
        for item in values:
            _valid_id(item.id, f"{label}.id")
            if item.id in all_ids: raise DmdValidationError(f"DUPLICATE_ID: {item.id}")
            all_ids[item.id] = label
    deck_ids={item.id for item in project.decks};source_ids={item.id for item in project.sources}
    semantic_ids={item.id for item in project.semantic_world.objects};physical_ids={item.id for item in project.physical_world.objects}
    import_ids={item.id for item in project.imports}
    for item in project.imported_meshes:
        if item.source_id not in source_ids:raise DmdValidationError(f"BROKEN_SOURCE_REFERENCE: {item.id}")
        if len(item.transform.position)!=3 or len(item.transform.rotation)!=3 or len(item.transform.scale)!=3 or not all(isfinite(value) for value in item.transform.values()) or not all(value!=0 for value in item.transform.scale):raise DmdValidationError(f"INVALID_MESH_TRANSFORM: {item.id}")
        if item.axis_conversion not in {"KEEP","Y_UP_TO_Z_UP","Z_UP_IDENTITY"}:raise DmdValidationError(f"INVALID_MESH_AXIS_CONVERSION: {item.id}")
        if not isfinite(item.scale_factor) or item.scale_factor<=0:raise DmdValidationError(f"INVALID_MESH_SCALE: {item.id}")
        vertex_count=len(item.mesh.vertices);uv_count=len(item.mesh.uvs);normal_count=len(item.mesh.normals)
        for face in item.mesh.faces:
            if len(face.corners)<3:raise DmdValidationError(f"INVALID_MESH_FACE: {item.id}")
            for vertex,uv,normal in face.corners:
                if not 0<=vertex<vertex_count or uv is not None and not 0<=uv<uv_count or normal is not None and not 0<=normal<normal_count:raise DmdValidationError(f"INVALID_MESH_INDEX: {item.id}")
        _finite_tree((item.mesh.vertices,item.mesh.normals,item.mesh.uvs,item.metadata),f"mesh.{item.id}")
    for item in project.imports:
        if not isinstance(item.state, ImportState): raise DmdValidationError(f"INVALID_IMPORT_STATE: {item.id}")
        if item.source_id not in source_ids: raise DmdValidationError(f"BROKEN_SOURCE_REFERENCE: {item.id}")
        if any(value not in semantic_ids for value in item.semantic_object_ids): raise DmdValidationError(f"BROKEN_SEMANTIC_REFERENCE: {item.id}")
        if any(value not in physical_ids for value in item.generated_object_ids): raise DmdValidationError(f"BROKEN_PHYSICAL_REFERENCE: {item.id}")
        if item.state is not ImportState.COMMITTED and item.generated_object_ids: raise DmdValidationError(f"UNCOMMITTED_IMPORT_HAS_PHYSICAL_OBJECTS: {item.id}")
        if not all(isfinite(value) for value in item.transform.values()) or item.transform.scale_x == 0 or item.transform.scale_y == 0:
            raise DmdValidationError(f"INVALID_TRANSFORM: {item.id}")
        _finite_tree(item.decisions, f"import.{item.id}.decisions")
        _finite_tree(item.provenance, f"import.{item.id}.provenance")
    for item in project.semantic_world.objects:
        if item.deck_id is not None and item.deck_id not in deck_ids: raise DmdValidationError(f"BROKEN_DECK_REFERENCE: {item.id}")
        if item.source_id is not None and item.source_id not in source_ids: raise DmdValidationError(f"BROKEN_SOURCE_REFERENCE: {item.id}")
        if any(value not in physical_ids for value in item.generated_object_ids): raise DmdValidationError(f"BROKEN_PHYSICAL_REFERENCE: {item.id}")
        _finite_tree((item.footprint,item.base_z,item.height,item.thickness,item.properties), f"semantic.{item.id}")
    for item in project.physical_world.objects:
        if item.semantic_object_id is not None and item.semantic_object_id not in semantic_ids: raise DmdValidationError(f"BROKEN_SEMANTIC_REFERENCE: {item.id}")
        if item.import_session_id is not None and item.import_session_id not in import_ids: raise DmdValidationError(f"BROKEN_IMPORT_REFERENCE: {item.id}")
        for brush in item.brushes:
            if not brush.planes: raise DmdValidationError(f"EMPTY_BRUSH: {item.id}")
            if any(not all(isfinite(value) for value in (plane.a,plane.b,plane.c,plane.d)) for plane in brush.planes):
                raise DmdValidationError(f"NON_FINITE_BRUSH: {item.id}")
        _finite_tree(item.properties, f"physical.{item.id}.properties")
    for item in project.sources: _finite_tree(item.metadata, f"source.{item.id}.metadata")
    for value in (project.semantic_world.relationships, project.physical_world.openings,
                  project.physical_world.extensions, project.authoring_profile,
                  project.materials, project.editor_state, project.extensions):
        _finite_tree(value)
