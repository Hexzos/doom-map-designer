"""Face material assignment, surface transforms and structured validation."""
from dataclasses import dataclass, replace
from math import isfinite
from dmd.core.geometry import SurfaceState

class SurfaceMappingService:
    @staticmethod
    def set_values(surface,**values):
        values.setdefault("provenance","USER_OVERRIDE");result=replace(surface,**values);result.validate();return result
    @staticmethod
    def reset(surface):return SurfaceState(material=surface.material,provenance="RESET")
    @staticmethod
    def fit(surface,width,height,tiles_u=1.0,tiles_v=1.0):
        if width<=0 or height<=0:raise ValueError("INVALID_FACE_BOUNDS")
        return replace(surface,shift_u=0,shift_v=0,scale_u=tiles_u/width,scale_v=tiles_v/height,rotation=0,provenance="FIT")
    @staticmethod
    def align(surface,edge,width=1.0,height=1.0):
        shifts={"LEFT":(0,surface.shift_v),"RIGHT":(-width*surface.scale_u,surface.shift_v),"TOP":(surface.shift_u,0),"BOTTOM":(surface.shift_u,-height*surface.scale_v),"CENTER":(-width*surface.scale_u/2,-height*surface.scale_v/2)}
        if edge.upper() not in shifts:raise ValueError("UNSUPPORTED_SURFACE_ALIGNMENT")
        u,v=shifts[edge.upper()];return replace(surface,shift_u=u,shift_v=v,provenance="ALIGN")

@dataclass
class SurfaceClipboard:
    value: SurfaceState | None = None
    def copy(self,surface):self.value=surface;return surface
    def paste(self,material_only=False):
        if self.value is None:raise ValueError("SURFACE_CLIPBOARD_EMPTY")
        return self.value.material if material_only else self.value

class MaterialValidator:
    def validate_surface(self,surface,registry=None):
        diagnostics=[]
        try:surface.validate();matrix=surface.texture_matrix()
        except ValueError as exc:return ({"code":str(exc),"severity":"ERROR","message":"Invalid face surface mapping."},)
        if not all(isfinite(value) for row in matrix for value in row):diagnostics.append({"code":"INVALID_SURFACE_MAPPING","severity":"ERROR","message":"Projection matrix is not finite."})
        if registry is not None and registry.resolve(surface.material) is None:diagnostics.append({"code":"MATERIAL_NOT_FOUND","severity":"WARNING","message":f"Material definition unavailable: {surface.material}"})
        return tuple(diagnostics)
    def validate_project(self,project,registry=None):
        output=[]
        for obj in project.physical_world.objects:
            ids=obj.properties.get("brush_ids",())
            for brush_index,brush in enumerate(obj.brushes):
                for face_index,surface in enumerate(brush.surfaces):
                    for item in self.validate_surface(surface,registry):output.append(dict(item,object=obj.name,object_id=obj.id,brush_id=ids[brush_index] if brush_index<len(ids) else None,face_index=face_index,material=surface.material))
        return tuple(output)
