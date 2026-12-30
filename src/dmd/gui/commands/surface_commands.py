"""Undoable M15 commands shared by face, brush and multi-selection workflows."""
from copy import deepcopy
from dataclasses import replace
from PySide6.QtGui import QUndoCommand
from dmd.materials import SurfaceClipboard,SurfaceMappingService
from dmd.project.physical_editing import PhysicalEditingService

class SetSurfaceStateCommand(QUndoCommand):
    def __init__(self,project,targets,transform,text="Edit Surface",on_change=None):
        super().__init__(text);self.project=project;self.targets=tuple(dict.fromkeys((str(b),int(f)) for b,f in targets));self.transform=transform;self.on_change=on_change;self.old=[];self.new=[];self.old_properties={}
        service=PhysicalEditingService()
        for brush_id,face_index in self.targets:
            obj,index=service.find(project,brush_id);surface=obj.brushes[index].surfaces[face_index];self.old.append(deepcopy(surface));self.new.append(transform(surface));self.old_properties.setdefault(obj.id,deepcopy(obj.properties))
    def _apply(self,values):
        service=PhysicalEditingService();touched=set()
        for (brush_id,face_index),surface in zip(self.targets,values):
            obj,index=service.find(self.project,brush_id);obj.brushes[index].surfaces[face_index]=deepcopy(surface);obj.brushes[index].material=obj.brushes[index].surfaces[0].material;touched.add(obj.id)
        for object_id in touched:
            obj=next(value for value in self.project.physical_world.objects if value.id==object_id);obj.properties=deepcopy(self.old_properties[object_id]) if values is self.old else service.mark_modified(obj,"SURFACE_OVERRIDE")
        if self.on_change:self.on_change()
    def redo(self):self._apply(self.new)
    def undo(self):self._apply(self.old)

class AssignMaterialCommand(SetSurfaceStateCommand):
    def __init__(self,project,targets,material,on_change=None):
        if not str(material).strip():raise ValueError("MATERIAL_REFERENCE_EMPTY")
        super().__init__(project,targets,lambda value:replace(value,material=material,provenance="USER_OVERRIDE"),"Assign Material",on_change)

class AssignMaterialToBrushCommand(AssignMaterialCommand):
    def __init__(self,project,brush_ids,material,on_change=None):
        service=PhysicalEditingService();targets=[]
        for brush_id in brush_ids:
            obj,index=service.find(project,brush_id);targets.extend((brush_id,face) for face in range(len(obj.brushes[index].planes)))
        super().__init__(project,targets,material,on_change);self.setText("Assign Material to Brush Selection")

class SetSurfaceMappingCommand(SetSurfaceStateCommand):
    def __init__(self,project,targets,on_change=None,**values):super().__init__(project,targets,lambda surface:SurfaceMappingService.set_values(surface,**values),"Set Surface Mapping",on_change)
class ResetSurfaceMappingCommand(SetSurfaceStateCommand):
    def __init__(self,project,targets,on_change=None):super().__init__(project,targets,SurfaceMappingService.reset,"Reset Surface Mapping",on_change)
class FitSurfaceCommand(SetSurfaceStateCommand):
    def __init__(self,project,targets,width,height,on_change=None):super().__init__(project,targets,lambda surface:SurfaceMappingService.fit(surface,width,height),"Fit Surface",on_change)
class AlignSurfaceCommand(SetSurfaceStateCommand):
    def __init__(self,project,targets,edge,width=1,height=1,on_change=None):super().__init__(project,targets,lambda surface:SurfaceMappingService.align(surface,edge,width,height),f"Align Surface {edge.title()}",on_change)
class PasteSurfaceCommand(SetSurfaceStateCommand):
    def __init__(self,project,targets,surface,material_only=False,on_change=None):
        transform=(lambda old:replace(old,material=surface.material,provenance="PASTE_MATERIAL")) if material_only else (lambda _old:replace(surface,provenance="PASTE_SURFACE"))
        super().__init__(project,targets,transform,"Paste Material" if material_only else "Paste Surface",on_change)

class CopySurfaceCommand(QUndoCommand):
    """Copy is normally non-mutating, but restoring clipboard state keeps macros deterministic."""
    def __init__(self,project,brush_id,face_index,clipboard:SurfaceClipboard):
        super().__init__("Copy Surface");obj,index=PhysicalEditingService().find(project,brush_id);self.clipboard=clipboard;self.old=deepcopy(clipboard.value);self.new=deepcopy(obj.brushes[index].surfaces[face_index])
    def redo(self):self.clipboard.value=deepcopy(self.new)
    def undo(self):self.clipboard.value=deepcopy(self.old)

class PasteMaterialCommand(PasteSurfaceCommand):
    def __init__(self,project,targets,surface,on_change=None):super().__init__(project,targets,surface,True,on_change)
