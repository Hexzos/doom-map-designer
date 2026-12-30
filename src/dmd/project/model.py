"""Persistent native project model for the `.dmd` V1 format."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Iterable
from uuid import uuid4
import copy

from dmd.core.deck import Deck
from dmd.core.deck_region import DeckRegion
from dmd.core.geometry import Brush

DMD_FORMAT_VERSION = 1
APPLICATION_VERSION = "0.3.0"


def new_id(prefix: str) -> str:
    return f"{prefix}:{uuid4()}"


@dataclass(frozen=True)
class ProjectIdentity:
    id: str
    name: str
    created_with: str = APPLICATION_VERSION
    target_engine: str = "idTech4/Doom3"
    units: str = "doom_units"


@dataclass(frozen=True)
class CoordinateSystem:
    up_axis: str = "Z"
    handedness: str = "right"
    source_xy: str = "SVG_X_RIGHT_Y_DOWN"
    project_xy: str = "X_RIGHT_Y_FORWARD"
    units_per_doom_unit: float = 1.0


@dataclass(frozen=True)
class Transform2D:
    translate_x: float = 0.0
    translate_y: float = 0.0
    rotation_degrees: float = 0.0
    scale_x: float = 1.0
    scale_y: float = 1.0

    def values(self) -> tuple[float, ...]:
        return (self.translate_x, self.translate_y, self.rotation_degrees,
                self.scale_x, self.scale_y)


@dataclass(frozen=True)
class Transform3D:
    position: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0)

    def values(self) -> tuple[float, ...]:
        return self.position + self.rotation + self.scale


@dataclass(frozen=True)
class MeshFace:
    """OBJ polygon corners as zero-based (vertex, uv, normal) references."""
    corners: tuple[tuple[int, int | None, int | None], ...]
    object_name: str = "default"
    group_name: str = "default"
    material_name: str | None = None


@dataclass(frozen=True)
class MeshData:
    vertices: tuple[tuple[float, float, float], ...] = ()
    normals: tuple[tuple[float, float, float], ...] = ()
    uvs: tuple[tuple[float, float], ...] = ()
    faces: tuple[MeshFace, ...] = ()


@dataclass
class ImportedMeshSource:
    id: str
    name: str
    source_id: str
    mesh: MeshData
    transform: Transform3D = field(default_factory=Transform3D)
    axis_conversion: str = "KEEP"
    scale_factor: float = 1.0
    visible: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def material_override(self) -> str:
        """Whole-mesh editor material; OBJ face names remain source metadata."""
        return str(self.metadata.get("material_override", ""))

    @material_override.setter
    def material_override(self, value: str) -> None:
        value = str(value).strip()
        if value:
            self.metadata["material_override"] = value
        else:
            self.metadata.pop("material_override", None)


class SourceType(str, Enum):
    SVG = "SVG"
    MAP = "MAP"
    OBJ = "OBJ"
    REFERENCE_IMAGE = "REFERENCE_IMAGE"


@dataclass
class SourceRecord:
    id: str
    source_type: SourceType
    path: str
    filename: str | None = None
    content_hash: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def create(cls, source_type: SourceType, path: str, **kwargs) -> "SourceRecord":
        return cls(new_id("source"), source_type, path,
                   kwargs.pop("filename", None) or Path(path).name, **kwargs)

    def is_available(self, project_path: str | Path | None = None) -> bool:
        candidate = Path(self.path)
        if not candidate.is_absolute() and project_path is not None:
            candidate = Path(project_path).parent / candidate
        return candidate.exists()


class ImportState(str, Enum):
    IMPORTED = "IMPORTED"
    RESOLVED = "RESOLVED"
    PREVIEW = "PREVIEW"
    COMMITTED = "COMMITTED"


_NEXT_STATE = {
    ImportState.IMPORTED: ImportState.RESOLVED,
    ImportState.RESOLVED: ImportState.PREVIEW,
    ImportState.PREVIEW: ImportState.COMMITTED,
}


@dataclass
class ImportSession:
    id: str
    source_id: str
    state: ImportState = ImportState.IMPORTED
    transform: Transform2D = field(default_factory=Transform2D)
    semantic_object_ids: list[str] = field(default_factory=list)
    generated_object_ids: list[str] = field(default_factory=list)
    decisions: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, Any] = field(default_factory=dict)
    explicit_instance: bool = False

    @classmethod
    def create(cls, source_id: str, **kwargs) -> "ImportSession":
        return cls(new_id("import"), source_id, **kwargs)

    @property
    def frozen(self) -> bool:
        return self.state is ImportState.COMMITTED

    def advance(self, target: ImportState) -> None:
        if self.frozen:
            raise ValueError("COMMITTED_IMPORT_FROZEN")
        if _NEXT_STATE.get(self.state) is not target:
            raise ValueError(f"INVALID_IMPORT_TRANSITION: {self.state.value} -> {target.value}")
        self.state = target

    def set_decision(self, key: str, value: Any) -> None:
        if self.frozen:
            raise ValueError("COMMITTED_IMPORT_FROZEN")
        self.decisions[key] = value


@dataclass
class SemanticObject:
    id: str
    name: str
    kind: str
    deck_id: str | None
    source_id: str | None = None
    source_object_id: str | None = None
    footprint: tuple[tuple[float, float], ...] = ()
    base_z: float = 0.0
    height: float = 0.0
    thickness: float = 0.0
    construction: str = "AUTO"
    generated_object_ids: list[str] = field(default_factory=list)
    properties: dict[str, Any] = field(default_factory=dict)

    def rename(self, name: str) -> None:
        self.name = name


@dataclass
class SemanticWorld:
    objects: list[SemanticObject] = field(default_factory=list)
    relationships: list[dict[str, Any]] = field(default_factory=list)

    def get(self, object_id: str) -> SemanticObject:
        try:
            return next(item for item in self.objects if item.id == object_id)
        except StopIteration as exc:
            raise ValueError(f"Unknown semantic object: {object_id}") from exc


@dataclass
class PhysicalObject:
    id: str
    name: str
    kind: str
    brushes: tuple[Brush, ...]
    semantic_object_id: str | None = None
    import_session_id: str | None = None
    properties: dict[str, Any] = field(default_factory=dict)


@dataclass
class PhysicalWorld:
    objects: list[PhysicalObject] = field(default_factory=list)
    openings: list[dict[str, Any]] = field(default_factory=list)
    extensions: dict[str, Any] = field(default_factory=dict)

    def brushes(self) -> list[Brush]:
        return [copy.deepcopy(brush) for item in self.objects for brush in item.brushes]


@dataclass(frozen=True)
class AssemblyPreview:
    import_session_id: str
    object_count: int
    brush_count: int
    conflicts: tuple[str, ...] = ()
    diagnostics: tuple[str, ...] = ()


@dataclass
class DMDProject:
    identity: ProjectIdentity
    format_version: int = DMD_FORMAT_VERSION
    coordinate_system: CoordinateSystem = field(default_factory=CoordinateSystem)
    authoring_profile: dict[str, Any] = field(default_factory=lambda: {"name": "doom3_default"})
    decks: list[Deck | DeckRegion] = field(default_factory=list)
    sources: list[SourceRecord] = field(default_factory=list)
    imports: list[ImportSession] = field(default_factory=list)
    semantic_world: SemanticWorld = field(default_factory=SemanticWorld)
    physical_world: PhysicalWorld = field(default_factory=PhysicalWorld)
    imported_meshes: list[ImportedMeshSource] = field(default_factory=list)
    materials: dict[str, Any] = field(default_factory=lambda: {"libraries": [], "references": {}})
    editor_state: dict[str, Any] = field(default_factory=dict)
    extensions: dict[str, Any] = field(default_factory=dict)
    document_path: str | None = field(default=None, compare=False, repr=False)

    @classmethod
    def new(cls, name: str, *, project_id: str | None = None,
            application_version: str = APPLICATION_VERSION,
            target_engine: str = "idTech4/Doom3", units: str = "doom_units") -> "DMDProject":
        return cls(ProjectIdentity(project_id or new_id("project"), name,
                                   application_version, target_engine, units))

    def add_deck(self, deck: Deck | DeckRegion) -> None:
        if any(item.id == deck.id for item in self.decks):
            raise ValueError(f"Duplicate Deck ID: {deck.id}")
        self.decks.append(deck)

    def add_source(self, source: SourceRecord) -> None:
        if any(item.id == source.id for item in self.sources):
            raise ValueError(f"Duplicate source ID: {source.id}")
        self.sources.append(source)

    def start_import(self, source_id: str, **kwargs) -> ImportSession:
        if not any(item.id == source_id for item in self.sources):
            raise ValueError(f"Unknown source ID: {source_id}")
        session = ImportSession.create(source_id, **kwargs)
        self.imports.append(session)
        return session

    def get_import(self, import_id: str) -> ImportSession:
        try:
            return next(item for item in self.imports if item.id == import_id)
        except StopIteration as exc:
            raise ValueError(f"Unknown import session: {import_id}") from exc

    def preview(self, import_id: str, builder: Callable[["DMDProject", ImportSession], AssemblyPreview]) -> AssemblyPreview:
        session = self.get_import(import_id)
        if session.state not in (ImportState.RESOLVED, ImportState.PREVIEW):
            raise ValueError("IMPORT_NOT_PREVIEWABLE")
        snapshot = copy.deepcopy(self.physical_world)
        preview = builder(copy.deepcopy(self), copy.deepcopy(session))
        if self.physical_world != snapshot:
            raise RuntimeError("ASSEMBLY_PREVIEW_MUTATED_PHYSICAL_WORLD")
        if preview.import_session_id != import_id:
            raise ValueError("ASSEMBLY_PREVIEW_IMPORT_MISMATCH")
        if session.state is ImportState.RESOLVED:
            session.advance(ImportState.PREVIEW)
        return preview

    def transactional_commit(self, import_id: str,
            builder: Callable[["DMDProject", ImportSession], Iterable[PhysicalObject]]) -> tuple[PhysicalObject, ...]:
        session = self.get_import(import_id)
        if session.state is not ImportState.PREVIEW:
            raise ValueError("IMPORT_NOT_PREVIEWED")
        staged = copy.deepcopy(self)
        staged_session = staged.get_import(import_id)
        generated = tuple(builder(staged, staged_session))
        existing = {item.id for item in staged.physical_world.objects}
        if not generated or any(item.id in existing for item in generated):
            raise ValueError("PHYSICAL_TRANSACTION_INVALID_OUTPUT")
        staged.physical_world.objects.extend(generated)
        staged_session.generated_object_ids.extend(item.id for item in generated)
        for item in generated:
            if item.semantic_object_id:
                staged.semantic_world.get(item.semantic_object_id).generated_object_ids.append(item.id)
        staged_session.advance(ImportState.COMMITTED)
        from dmd.project.validation import validate_project
        validate_project(staged)
        self.__dict__.clear()
        self.__dict__.update(staged.__dict__)
        return generated

    def source_diagnostics(self) -> tuple[str, ...]:
        return tuple(f"SOURCE_MISSING:{item.id}" for item in self.sources
                     if not item.is_available(self.document_path))

    def as_map_project(self):
        """Return an existing-exporter-compatible view of the Physical World."""
        return _PhysicalMapProjectView(self)


class _PhysicalMapProjectView:
    def __init__(self, project: DMDProject):
        from dmd.core.footprint import Footprint2D, Point2D
        from dmd.core.level import Level
        from dmd.objects.corridor import Corridor
        from dmd.objects.room import Room
        level=Level(project.identity.name, decks=copy.deepcopy(project.decks))
        for item in project.semantic_world.objects:
            if item.kind not in {"ROOM","CORRIDOR"}:continue
            footprint=Footprint2D(points=[Point2D(x,y) for x,y in item.footprint])
            common=dict(name=item.name,footprint=footprint,z=item.base_z,height=item.height,
                        wall_thickness=item.thickness,floor_thickness=item.thickness,
                        ceiling_thickness=item.thickness,deck_id=item.deck_id,
                        material=item.properties.get("material","_emptyname"))
            if item.kind == "ROOM": level.rooms.append(Room.from_footprint(**common))
            elif item.kind == "CORRIDOR": level.corridors.append(Corridor.from_footprint(**common))
        self.name=project.identity.name
        self.levels=[level]
        self._brushes=project.physical_world.brushes()
        self.brush_only=bool(project.physical_world.extensions.get("dmd.brush-replica"))
        self.technical_entities=copy.deepcopy(project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",[]))

    def generate_brushes(self): return copy.deepcopy(self._brushes)
    @staticmethod
    def generate_patches(): return []
    def iter_room_contexts(self):
        for level in self.levels:
            for room in level.rooms: yield room,level
