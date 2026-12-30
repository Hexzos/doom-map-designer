"""Non-destructive Wavefront OBJ V1 source import for the production 3D workspace."""
from __future__ import annotations

from dataclasses import dataclass,replace
from hashlib import sha256
from math import isfinite
from pathlib import Path

from dmd.project.model import ImportedMeshSource,ImportSession,ImportState,MeshData,MeshFace,SourceRecord,SourceType,Transform3D,new_id

AXIS_CONVERSIONS=("KEEP","Y_UP_TO_Z_UP","Z_UP_IDENTITY")

@dataclass(frozen=True)
class ObjImportPreview:
    path:str;mesh:MeshData;axis_conversion:str;scale_factor:float
    objects:tuple[str,...];groups:tuple[str,...];materials:tuple[str,...]
    bounds:tuple[float,float,float,float,float,float]|None;warnings:tuple[str,...]=()
    @property
    def vertex_count(self):return len(self.mesh.vertices)
    @property
    def face_count(self):return len(self.mesh.faces)

def _index(token,count,label,line):
    if token=="":return None
    try:value=int(token)
    except ValueError as exc:raise ValueError(f"OBJ_INVALID_{label}_INDEX:line {line}") from exc
    value=value-1 if value>0 else count+value
    if value<0 or value>=count:raise ValueError(f"OBJ_{label}_INDEX_OUT_OF_RANGE:line {line}")
    return value

class ObjImportService:
    """Parse OBJ without mutating Project; explicit preview is the transaction boundary."""
    def parse(self,path,axis_conversion="KEEP",scale_factor=1.0)->ObjImportPreview:
        path=Path(path);axis_conversion=str(axis_conversion).upper();scale_factor=float(scale_factor)
        if axis_conversion not in AXIS_CONVERSIONS:raise ValueError("OBJ_AXIS_CONVERSION_INVALID")
        if not isfinite(scale_factor) or scale_factor<=0:raise ValueError("OBJ_SCALE_FACTOR_INVALID")
        try:lines=path.read_text(encoding="utf-8-sig",errors="strict").splitlines()
        except (OSError,UnicodeError) as exc:raise ValueError(f"OBJ_SOURCE_UNREADABLE:{path}") from exc
        vertices=[];normals=[];uvs=[];faces=[];objects=[];groups=[];materials=[];current_object="default";current_group="default";current_material=None;warnings=[]
        for line_number,raw in enumerate(lines,1):
            line=raw.strip()
            if not line or line.startswith("#"):continue
            parts=line.split();keyword=parts[0];values=parts[1:]
            try:
                if keyword=="v":
                    if len(values)<3:raise ValueError(f"OBJ_VERTEX_REQUIRES_XYZ:line {line_number}")
                    point=tuple(float(value) for value in values[:3]);vertices.append(self._axis(point,axis_conversion,scale_factor))
                elif keyword=="vn":
                    if len(values)<3:raise ValueError(f"OBJ_NORMAL_REQUIRES_XYZ:line {line_number}")
                    normals.append(self._axis(tuple(float(value) for value in values[:3]),axis_conversion,1.0))
                elif keyword=="vt":
                    if len(values)<2:raise ValueError(f"OBJ_UV_REQUIRES_UV:line {line_number}")
                    uvs.append(tuple(float(value) for value in values[:2]))
                elif keyword=="o":current_object=" ".join(values) or "default";objects.append(current_object)
                elif keyword=="g":current_group=" ".join(values) or "default";groups.append(current_group)
                elif keyword=="usemtl":current_material=" ".join(values) or None;materials.extend([current_material] if current_material else [])
                elif keyword=="f":
                    if len(values)<3:raise ValueError(f"OBJ_FACE_REQUIRES_THREE_CORNERS:line {line_number}")
                    corners=[]
                    for value in values:
                        fields=value.split("/");corners.append((_index(fields[0],len(vertices),"VERTEX",line_number),_index(fields[1],len(uvs),"UV",line_number) if len(fields)>1 else None,_index(fields[2],len(normals),"NORMAL",line_number) if len(fields)>2 else None))
                    faces.append(MeshFace(tuple(corners),current_object,current_group,current_material))
                elif keyword in {"mtllib","s","l","p"}:warnings.append(f"OBJ_{keyword.upper()}_METADATA_ONLY:line {line_number}")
            except (TypeError,ValueError) as exc:
                if str(exc).startswith("OBJ_"):raise
                raise ValueError(f"OBJ_INVALID_NUMBER:line {line_number}") from exc
        if not vertices:raise ValueError("OBJ_HAS_NO_VERTICES")
        if not faces:raise ValueError("OBJ_HAS_NO_FACES")
        mesh=MeshData(tuple(vertices),tuple(normals),tuple(uvs),tuple(faces));xs,ys,zs=zip(*vertices);bounds=(min(xs),min(ys),min(zs),max(xs),max(ys),max(zs))
        return ObjImportPreview(str(path),mesh,axis_conversion,scale_factor,tuple(dict.fromkeys(objects or ["default"])),tuple(dict.fromkeys(groups or ["default"])),tuple(dict.fromkeys(materials)),bounds,tuple(dict.fromkeys(warnings)))
    @staticmethod
    def _axis(point,conversion,scale):
        x,y,z=point;converted=(x,-z,y) if conversion=="Y_UP_TO_Z_UP" else (x,y,z)
        result=tuple(float(value)*scale for value in converted)
        if not all(isfinite(value) for value in result):raise ValueError("OBJ_NON_FINITE_COORDINATE")
        return result
    def candidate(self,preview,name=None):
        path=Path(preview.path);source=SourceRecord.create(SourceType.OBJ,str(path),content_hash="sha256:"+sha256(path.read_bytes()).hexdigest(),metadata={"axis_conversion":preview.axis_conversion,"scale_factor":preview.scale_factor,"source_only":True})
        mesh=ImportedMeshSource(new_id("mesh"),name or path.stem,source.id,preview.mesh,Transform3D(),preview.axis_conversion,preview.scale_factor,True,{"objects":list(preview.objects),"groups":list(preview.groups),"materials":list(preview.materials),"bounds":list(preview.bounds) if preview.bounds else None,"warnings":list(preview.warnings),"provenance":"IMPORTED_SOURCE_GEOMETRY","map_export":"OMITTED_UNSUPPORTED"})
        session=ImportSession(new_id("import"),source.id,ImportState.COMMITTED,decisions={"axis_conversion":preview.axis_conversion,"scale_factor":preview.scale_factor},provenance={"kind":"OBJ_V1_SOURCE_ONLY"},explicit_instance=True)
        return source,session,mesh
    @staticmethod
    def relativize_source(source,project):
        if not project.document_path:return source
        try:path=Path(source.path).resolve().relative_to(Path(project.document_path).resolve().parent)
        except ValueError:return source
        return replace(source,path=path.as_posix())
