"""Undoable internal clipboard insertion shared by SVG and Brush workspaces."""
from copy import deepcopy
from PySide6.QtGui import QUndoCommand
from dmd.gui.transforms import TransformService
from dmd.project import PlaneSolidService,dmd_created_properties
from dmd.project.model import new_id

class PasteGeometryCommand(QUndoCommand):
    def __init__(self,project,payload,offset=(16,16,0),on_change=None):
        super().__init__("Paste Geometry");self.project=project;self.on_change=on_change or (lambda:None);self.semantic=[];self.physical=[];dx,dy,dz=offset
        for source in payload.get("semantic",()):
            item=deepcopy(source);item.id=new_id("semantic");item.name=f"{source.name} Copy";item.source_id=None;item.source_object_id=None;item.generated_object_ids=[];item.footprint=TransformService().translated_footprint(source.footprint,dx,dy);item.base_z+=dz;item.properties=dmd_created_properties("PASTE");self.semantic.append(item)
        solid=PlaneSolidService()
        for source in payload.get("physical",()):
            item=deepcopy(source);item.id=new_id("physical");item.name=f"{source.name} Copy";item.brushes=tuple(solid.translated(brush,dx,dy,dz) for brush in source.brushes);item.semantic_object_id=None;item.import_session_id=None;item.properties={"provenance":"MANUAL_PHYSICAL","pasted_from":source.id,"physical_edit_revision":1,"brush_ids":[f"brush:{item.id}:{index}" for index in range(len(item.brushes))]};self.physical.append(item)
        if not self.semantic and not self.physical:raise ValueError("CLIPBOARD_EMPTY")
    @property
    def selected_ids(self):return tuple([item.id for item in self.semantic]+[item.id for item in self.physical])
    def redo(self):
        semantic_ids={value.id for value in self.project.semantic_world.objects};physical_ids={value.id for value in self.project.physical_world.objects};self.project.semantic_world.objects.extend(deepcopy(item) for item in self.semantic if item.id not in semantic_ids);self.project.physical_world.objects.extend(deepcopy(item) for item in self.physical if item.id not in physical_ids);self.on_change()
    def undo(self):
        semantic_ids={item.id for item in self.semantic};physical_ids={item.id for item in self.physical};self.project.semantic_world.objects[:]=[item for item in self.project.semantic_world.objects if item.id not in semantic_ids];self.project.physical_world.objects[:]=[item for item in self.project.physical_world.objects if item.id not in physical_ids];self.on_change()
