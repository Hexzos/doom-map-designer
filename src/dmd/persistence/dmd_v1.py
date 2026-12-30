"""Deterministic, safe JSON persistence for native `.dmd` format V1."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable
import copy
import json
import os
import tempfile

from dmd.core.deck import Deck
from dmd.core.deck_region import DeckRegion
from dmd.core.geometry import Brush, Plane, SurfaceState
from dmd.project.model import (
    DMD_FORMAT_VERSION, CoordinateSystem, DMDProject, ImportSession, ImportState,
    ImportedMeshSource, MeshData, MeshFace, PhysicalObject, PhysicalWorld,
    ProjectIdentity, SemanticObject, SemanticWorld, SourceRecord, SourceType,
    Transform2D, Transform3D,
)
from dmd.project.validation import DmdValidationError, validate_project


class DmdFormatError(ValueError):
    pass


class UnsupportedDmdVersion(DmdFormatError):
    pass


class DmdPersistenceError(OSError):
    pass


ROOT_FIELDS = {
    "format", "project", "coordinate_system", "authoring_profile", "sources",
    "imports", "decks", "semantic_world", "physical_world", "materials",
    "extensions",
}


def _deck_to_data(deck: Deck | DeckRegion) -> dict[str, Any]:
    if isinstance(deck, Deck):
        return {"id": deck.id, "name": deck.name, "kind": "DECK",
                "index": deck.index, "base_z": deck.base_z}
    return {"id": deck.id, "name": deck.name, "kind": "REGION",
            "reference_z": deck.reference_z, "display_order": deck.display_order}


def _brush_to_data(brush: Brush) -> dict[str, Any]:
    data={"material": brush.material,
            "planes": [[plane.a, plane.b, plane.c, plane.d] for plane in brush.planes]}
    # Preserve byte-stable V1 round trips until a face actually owns M15 state.
    if any((value.material != brush.material or value.shift_u != 0 or value.shift_v != 0 or
            value.scale_u != .125 or value.scale_v != .125 or value.rotation != 0 or
            value.mapping_mode != "BRUSH_PRIMITIVE" or value.provenance not in {"DEFAULT","PERSISTED"})
           for value in brush.surfaces):
        data["surfaces"]=[{"material": value.material, "shift_u": value.shift_u,
                "shift_v": value.shift_v, "scale_u": value.scale_u,
                "scale_v": value.scale_v, "rotation": value.rotation,
                "mapping_mode": value.mapping_mode, "provenance": value.provenance}
                for value in brush.surfaces]
    return data


def _surface_from_data(data: dict[str, Any], fallback: str) -> SurfaceState:
    return SurfaceState(data.get("material", fallback), data.get("shift_u", 0.0),
        data.get("shift_v", 0.0), data.get("scale_u", 0.125),
        data.get("scale_v", 0.125), data.get("rotation", 0.0),
        data.get("mapping_mode", "BRUSH_PRIMITIVE"), data.get("provenance", "PERSISTED"))


def project_to_document(project: DMDProject) -> dict[str, Any]:
    validate_project(project)
    return {
        "format": {"name": "doom-map-designer", "format_version": project.format_version},
        "project": {
            "id": project.identity.id, "name": project.identity.name,
            "created_with": project.identity.created_with,
            "target_engine": project.identity.target_engine, "units": project.identity.units,
        },
        "coordinate_system": {
            "up_axis": project.coordinate_system.up_axis,
            "handedness": project.coordinate_system.handedness,
            "source_xy": project.coordinate_system.source_xy,
            "project_xy": project.coordinate_system.project_xy,
            "units_per_doom_unit": project.coordinate_system.units_per_doom_unit,
        },
        "authoring_profile": copy.deepcopy(project.authoring_profile),
        "sources": [{
            "id": item.id, "source_type": item.source_type.value, "path": item.path,
            "filename": item.filename, "content_hash": item.content_hash,
            "metadata": copy.deepcopy(item.metadata),
        } for item in sorted(project.sources, key=lambda value: value.id)],
        "imports": [{
            "id": item.id, "source_id": item.source_id, "state": item.state.value,
            "transform": {
                "translation": [item.transform.translate_x, item.transform.translate_y],
                "rotation_degrees": item.transform.rotation_degrees,
                "scale": [item.transform.scale_x, item.transform.scale_y],
            },
            "semantic_object_ids": sorted(item.semantic_object_ids),
            "generated_object_ids": sorted(item.generated_object_ids),
            "decisions": copy.deepcopy(item.decisions),
            "provenance": copy.deepcopy(item.provenance),
            "explicit_instance": item.explicit_instance,
        } for item in sorted(project.imports, key=lambda value: value.id)],
        "decks": [_deck_to_data(item) for item in sorted(project.decks, key=lambda value: value.id)],
        "semantic_world": {
            "objects": [{
                "id": item.id, "name": item.name, "kind": item.kind,
                "deck_id": item.deck_id, "source_id": item.source_id,
                "source_object_id": item.source_object_id,
                "footprint": [list(point) for point in item.footprint],
                "base_z": item.base_z, "height": item.height,
                "thickness": item.thickness, "construction": item.construction,
                "generated_object_ids": sorted(item.generated_object_ids),
                "properties": copy.deepcopy(item.properties),
            } for item in sorted(project.semantic_world.objects, key=lambda value: value.id)],
            "relationships": copy.deepcopy(project.semantic_world.relationships),
        },
        "physical_world": {
            "objects": [{
                "id": item.id, "name": item.name, "kind": item.kind,
                "semantic_object_id": item.semantic_object_id,
                "import_session_id": item.import_session_id,
                "brushes": [_brush_to_data(brush) for brush in item.brushes],
                "properties": copy.deepcopy(item.properties),
            } for item in sorted(project.physical_world.objects, key=lambda value: value.id)],
            "openings": copy.deepcopy(project.physical_world.openings),
            "extensions": copy.deepcopy(project.physical_world.extensions),
        },
        **({"imported_meshes": [{
            "id": item.id, "name": item.name, "source_id": item.source_id,
            "axis_conversion": item.axis_conversion, "scale_factor": item.scale_factor,
            "visible": item.visible,
            "transform": {"position": list(item.transform.position),
                "rotation": list(item.transform.rotation), "scale": list(item.transform.scale)},
            "mesh": {"vertices": [list(value) for value in item.mesh.vertices],
                "normals": [list(value) for value in item.mesh.normals],
                "uvs": [list(value) for value in item.mesh.uvs],
                "faces": [{"corners": [list(corner) for corner in face.corners],
                    "object": face.object_name, "group": face.group_name,
                    "material": face.material_name} for face in item.mesh.faces]},
            "metadata": copy.deepcopy(item.metadata),
        } for item in sorted(project.imported_meshes,key=lambda value:value.id)]} if project.imported_meshes else {}),
        "materials": copy.deepcopy(project.materials),
        "editor_state": copy.deepcopy(project.editor_state),
        "extensions": copy.deepcopy(project.extensions),
    }


def serialize_project(project: DMDProject) -> str:
    try:
        return json.dumps(project_to_document(project), ensure_ascii=False,
                          indent=2, sort_keys=True, allow_nan=False) + "\n"
    except (TypeError, ValueError) as exc:
        if isinstance(exc, DmdValidationError): raise
        raise DmdFormatError(f"PROJECT_NOT_SERIALIZABLE: {exc}") from exc


def _object_pairs(pairs):
    output = {}
    for key, value in pairs:
        if key in output: raise DmdFormatError(f"DUPLICATE_JSON_KEY: {key}")
        output[key] = value
    return output


def _parse(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip(): raise DmdFormatError("EMPTY_DMD_FILE")
    try:
        value = json.loads(text, object_pairs_hook=_object_pairs,
                           parse_constant=lambda token: (_ for _ in ()).throw(
                               DmdFormatError(f"NON_FINITE_NUMBER: {token}")))
    except DmdFormatError: raise
    except (json.JSONDecodeError, TypeError) as exc:
        raise DmdFormatError(f"INVALID_JSON: {exc}") from exc
    if not isinstance(value, dict): raise DmdFormatError("DMD_ROOT_MUST_BE_OBJECT")
    return value


def migrate_document(document: dict[str, Any]) -> dict[str, Any]:
    """Future migration boundary; V1 currently requires no transformation."""
    format_data = document.get("format")
    if not isinstance(format_data, dict): raise DmdFormatError("MISSING_REQUIRED_ROOT: format")
    version = format_data.get("format_version")
    if isinstance(version, bool) or not isinstance(version, int):
        raise DmdFormatError("INVALID_FORMAT_VERSION_TYPE")
    if version > DMD_FORMAT_VERSION: raise UnsupportedDmdVersion(f"UNSUPPORTED_FUTURE_FORMAT: {version}")
    if version < DMD_FORMAT_VERSION: raise UnsupportedDmdVersion(f"UNSUPPORTED_LEGACY_FORMAT: {version}")
    return document


def _required_dict(data: dict[str, Any], key: str) -> dict[str, Any]:
    value = data.get(key)
    if not isinstance(value, dict): raise DmdFormatError(f"MISSING_OR_INVALID_FIELD: {key}")
    return value


def _required_list(data: dict[str, Any], key: str) -> list[Any]:
    value = data.get(key)
    if not isinstance(value, list): raise DmdFormatError(f"MISSING_OR_INVALID_FIELD: {key}")
    return value


def _deck_from_data(data):
    try:
        if data.get("kind") == "DECK":
            return Deck(data["id"], data["name"], data["index"], data["base_z"])
        if data.get("kind") == "REGION":
            return DeckRegion(data["id"], data["name"], data.get("reference_z"), data.get("display_order"))
    except (KeyError, TypeError, ValueError) as exc:
        raise DmdFormatError(f"INVALID_DECK: {exc}") from exc
    raise DmdFormatError("INVALID_DECK_KIND")


def _transform_from_data(data):
    try:
        translation=data["translation"];scale=data["scale"]
        if not isinstance(translation,list) or len(translation)!=2 or not isinstance(scale,list) or len(scale)!=2:
            raise ValueError("translation and scale require two values")
        return Transform2D(translation[0],translation[1],data["rotation_degrees"],scale[0],scale[1])
    except (KeyError, TypeError, ValueError) as exc:
        raise DmdFormatError(f"INVALID_TRANSFORM: {exc}") from exc


def _transform3_from_data(data):
    try:
        position=tuple(data.get("position",(0,0,0)));rotation=tuple(data.get("rotation",(0,0,0)));scale=tuple(data.get("scale",(1,1,1)))
        if any(len(value)!=3 for value in (position,rotation,scale)):raise ValueError("3D transform values require three components")
        return Transform3D(position,rotation,scale)
    except (TypeError,ValueError) as exc:raise DmdFormatError(f"INVALID_MESH_TRANSFORM: {exc}") from exc


def document_to_project(document: dict[str, Any]) -> DMDProject:
    document = migrate_document(document)
    missing = ROOT_FIELDS - set(document)
    if missing: raise DmdFormatError(f"MISSING_REQUIRED_ROOT: {sorted(missing)[0]}")
    try:
        metadata=_required_dict(document,"project");coordinates=_required_dict(document,"coordinate_system")
        project=DMDProject(ProjectIdentity(metadata["id"],metadata["name"],metadata["created_with"],metadata["target_engine"],metadata["units"]),
            coordinate_system=CoordinateSystem(coordinates["up_axis"],coordinates["handedness"],coordinates["source_xy"],coordinates["project_xy"],coordinates["units_per_doom_unit"]),
            authoring_profile=copy.deepcopy(_required_dict(document,"authoring_profile")),
            decks=[_deck_from_data(item) for item in _required_list(document,"decks")],
            sources=[SourceRecord(item["id"],SourceType(item["source_type"]),item["path"],item.get("filename"),item.get("content_hash"),copy.deepcopy(item.get("metadata",{}))) for item in _required_list(document,"sources")],
            materials=copy.deepcopy(_required_dict(document,"materials")),
            editor_state=copy.deepcopy(document.get("editor_state") or {}),
            extensions=copy.deepcopy(_required_dict(document,"extensions")))
        project.imports=[ImportSession(item["id"],item["source_id"],ImportState(item["state"]),_transform_from_data(item["transform"]),list(item.get("semantic_object_ids",[])),list(item.get("generated_object_ids",[])),copy.deepcopy(item.get("decisions",{})),copy.deepcopy(item.get("provenance",{})),bool(item.get("explicit_instance",False))) for item in _required_list(document,"imports")]
        semantic=_required_dict(document,"semantic_world")
        project.semantic_world=SemanticWorld([SemanticObject(item["id"],item["name"],item["kind"],item["deck_id"],item.get("source_id"),item.get("source_object_id"),tuple(tuple(point) for point in item.get("footprint",[])),item.get("base_z",0),item.get("height",0),item.get("thickness",0),item.get("construction","AUTO"),list(item.get("generated_object_ids",[])),copy.deepcopy(item.get("properties",{}))) for item in _required_list(semantic,"objects")],copy.deepcopy(_required_list(semantic,"relationships")))
        physical=_required_dict(document,"physical_world");objects=[]
        for item in _required_list(physical,"objects"):
            brushes=tuple(Brush([Plane(*plane) for plane in brush["planes"]],brush["material"],
                [_surface_from_data(value, brush["material"]) for value in brush.get("surfaces", [])])
                for brush in item.get("brushes",[]))
            objects.append(PhysicalObject(item["id"],item["name"],item["kind"],brushes,item.get("semantic_object_id"),item.get("import_session_id"),copy.deepcopy(item.get("properties",{}))))
        project.physical_world=PhysicalWorld(objects,copy.deepcopy(_required_list(physical,"openings")),copy.deepcopy(_required_dict(physical,"extensions")))
        project.imported_meshes=[]
        for item in document.get("imported_meshes",[]):
            mesh=item.get("mesh",{});faces=tuple(MeshFace(tuple((int(corner[0]),None if len(corner)<2 or corner[1] is None else int(corner[1]),None if len(corner)<3 or corner[2] is None else int(corner[2])) for corner in face.get("corners",())),face.get("object","default"),face.get("group","default"),face.get("material")) for face in mesh.get("faces",()))
            project.imported_meshes.append(ImportedMeshSource(item["id"],item["name"],item["source_id"],MeshData(tuple(tuple(value) for value in mesh.get("vertices",())),tuple(tuple(value) for value in mesh.get("normals",())),tuple(tuple(value) for value in mesh.get("uvs",())),faces),_transform3_from_data(item.get("transform",{})),item.get("axis_conversion","KEEP"),float(item.get("scale_factor",1)),bool(item.get("visible",True)),copy.deepcopy(item.get("metadata",{}))))
        validate_project(project)
        return project
    except (DmdFormatError, DmdValidationError, UnsupportedDmdVersion): raise
    except (KeyError, TypeError, ValueError) as exc:
        raise DmdFormatError(f"INVALID_DMD_STRUCTURE: {exc}") from exc


def deserialize_project(text: str) -> DMDProject:
    return document_to_project(_parse(text))


class DmdProjectStore:
    """New/Open/Save/Save As service for native projects only."""
    def __init__(self, replace: Callable[[str, str], None] = os.replace): self._replace=replace
    @staticmethod
    def new_project(name: str, **kwargs) -> DMDProject: return DMDProject.new(name, **kwargs)
    def open(self, path: str | Path) -> DMDProject:
        candidate=Path(path)
        if candidate.suffix.lower() != ".dmd": raise DmdPersistenceError("OPEN_REQUIRES_DMD_FILE")
        try: text=candidate.read_text(encoding="utf-8")
        except OSError as exc: raise DmdPersistenceError(f"OPEN_FAILED: {candidate}") from exc
        project=deserialize_project(text);project.document_path=str(candidate);return project
    def save(self, project: DMDProject, path: str | Path | None = None) -> Path:
        destination=Path(path or project.document_path or "")
        if not str(destination) or destination.suffix.lower() != ".dmd": raise DmdPersistenceError("SAVE_REQUIRES_DMD_FILE")
        destination.parent.mkdir(parents=True,exist_ok=True)
        old_base=Path(project.document_path).resolve().parent if project.document_path else None
        for source in project.sources:
            if source.source_type is not SourceType.OBJ:continue
            source_path=Path(source.path);resolved=source_path.resolve() if source_path.is_absolute() else (old_base/source_path).resolve() if old_base else source_path.resolve()
            try:source.path=resolved.relative_to(destination.resolve().parent).as_posix()
            except ValueError:source.path=str(resolved)
        payload=serialize_project(project);temporary=None
        try:
            handle=tempfile.NamedTemporaryFile("w",encoding="utf-8",newline="\n",delete=False,dir=destination.parent,prefix=f".{destination.name}.",suffix=".tmp")
            temporary=Path(handle.name)
            with handle:
                handle.write(payload);handle.flush();os.fsync(handle.fileno())
            self._replace(str(temporary),str(destination))
        except OSError as exc:
            if temporary is not None:
                try: temporary.unlink(missing_ok=True)
                except OSError: pass
            raise DmdPersistenceError(f"SAVE_FAILED: {destination}") from exc
        project.document_path=str(destination);return destination
    def save_as(self, project: DMDProject, path: str | Path) -> Path:
        return self.save(project,path)
