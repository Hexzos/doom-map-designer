"""Undoable transactional commands for direct Physical World editing."""

from copy import deepcopy
from PySide6.QtGui import QUndoCommand

from dmd.project.model import new_id
from dmd.project.physical_editing import PhysicalEditingService,PlaneSolidService,create_manual_block


class _BrushCommand(QUndoCommand):
    def __init__(self,project,text,on_change=None):super().__init__(text);self.project=project;self.on_change=on_change or (lambda:None)
    def changed(self):self.on_change()


class TransformPhysicalBrushesCommand(_BrushCommand):
    COMMAND_ID=0x1440
    def __init__(self,project,brush_ids,operation,values,on_change=None,gesture_id=None):
        ids=tuple(sorted(set(brush_ids)));service=PhysicalEditingService();solid=PlaneSolidService();candidates={};old={};props={}
        if not ids:raise ValueError("PHYSICAL_SELECTION_EMPTY")
        for brush_id in ids:
            obj,index=service.find(project,brush_id)
            if obj.properties.get("physical_locked"):raise ValueError("PHYSICAL_BRUSH_LOCKED")
            old[brush_id]=deepcopy(obj.brushes[index]);props.setdefault(obj.id,deepcopy(obj.properties));brush=old[brush_id]
            if operation=="MOVE":candidate=solid.translated(brush,*values)
            elif operation=="ROTATE":candidate=solid.rotated_z(brush,values[0])
            elif operation=="SCALE":candidate=solid.scaled(brush,*values)
            else:raise ValueError(operation)
            candidates[brush_id]=candidate
        super().__init__(project,f"{operation.title()} {len(ids)} Physical Brush(es)",on_change);self.ids=ids;self.operation=operation;self.values=tuple(values);self.old=old;self.new=candidates;self.old_properties=props;self.gesture_id=gesture_id
    def id(self):return self.COMMAND_ID if self.gesture_id is not None else -1
    def mergeWith(self,other):
        if not isinstance(other,TransformPhysicalBrushesCommand) or self.gesture_id is None or self.gesture_id!=other.gesture_id or self.ids!=other.ids or self.operation!=other.operation:return False
        self.new=deepcopy(other.new);self.values=other.values;return True
    def _apply(self,brushes,modified):
        service=PhysicalEditingService();touched=set()
        for brush_id,brush in brushes.items():obj,index=service.find(self.project,brush_id);values=list(obj.brushes);values[index]=deepcopy(brush);obj.brushes=tuple(values);touched.add(obj.id)
        for object_id in touched:
            obj=next(item for item in self.project.physical_world.objects if item.id==object_id);obj.properties=service.mark_modified(obj,self.operation) if modified else deepcopy(self.old_properties[object_id])
        self.changed()
    def redo(self):self._apply(self.new,True)
    def undo(self):self._apply(self.old,False)


class _ComponentCommand(_BrushCommand):
    COMMAND_IDS={"MOVE_FACE":0x1441,"MOVE_EDGE":0x1442,"MOVE_VERTEX":0x1443}
    def __init__(self,project,brush_id,operation,builder,on_change=None,gesture_id=None):
        service=PhysicalEditingService();obj,index=service.find(project,brush_id)
        if obj.properties.get("physical_locked"):raise ValueError("PHYSICAL_BRUSH_LOCKED")
        old=deepcopy(obj.brushes[index]);new=builder(PlaneSolidService(),old);super().__init__(project,f"{operation.title()} {brush_id}",on_change);self.brush_id=brush_id;self.operation=operation;self.old=old;self.new=new;self.old_properties=deepcopy(obj.properties);self.gesture_id=gesture_id
    def id(self):return self.COMMAND_IDS[self.operation] if self.gesture_id is not None else -1
    def mergeWith(self,other):
        if not isinstance(other,_ComponentCommand) or self.gesture_id is None or self.gesture_id!=other.gesture_id or self.brush_id!=other.brush_id or self.operation!=other.operation:return False
        self.new=deepcopy(other.new);return True
    def _apply(self,brush,modified):
        service=PhysicalEditingService();obj,index=service.find(self.project,self.brush_id);values=list(obj.brushes);values[index]=deepcopy(brush);obj.brushes=tuple(values);obj.properties=service.mark_modified(obj,self.operation) if modified else deepcopy(self.old_properties);self.changed()
    def redo(self):self._apply(self.new,True)
    def undo(self):self._apply(self.old,False)


class MovePhysicalFaceCommand(_ComponentCommand):
    def __init__(self,project,brush_id,face_index,distance,on_change=None,gesture_id=None):super().__init__(project,brush_id,"MOVE_FACE",lambda service,brush:service.moved_face(brush,face_index,distance),on_change,gesture_id)
class MovePhysicalEdgeCommand(_ComponentCommand):
    def __init__(self,project,brush_id,edge_index,delta,on_change=None,gesture_id=None):super().__init__(project,brush_id,"MOVE_EDGE",lambda service,brush:service.moved_edge(brush,edge_index,delta),on_change,gesture_id)
class MovePhysicalVertexCommand(_ComponentCommand):
    def __init__(self,project,brush_id,vertex_index,delta,on_change=None,gesture_id=None):super().__init__(project,brush_id,"MOVE_VERTEX",lambda service,brush:service.moved_vertex(brush,vertex_index,delta),on_change,gesture_id)


class CreateManualBrushCommand(_BrushCommand):
    def __init__(self,project,name,bounds,on_change=None,physical_id=None):super().__init__(project,"Create Manual Block",on_change);self.created=create_manual_block(name,bounds,physical_id);self.index=len(project.physical_world.objects);PlaneSolidService()._validated(self.created.brushes[0])
    def redo(self):
        if not any(item.id==self.created.id for item in self.project.physical_world.objects):self.project.physical_world.objects.insert(min(self.index,len(self.project.physical_world.objects)),deepcopy(self.created))
        self.changed()
    def undo(self):self.project.physical_world.objects[:]=[item for item in self.project.physical_world.objects if item.id!=self.created.id];self.changed()


class DuplicatePhysicalBrushCommand(_BrushCommand):
    def __init__(self,project,brush_id,offset=(16,16,0),on_change=None,physical_id=None):
        service=PhysicalEditingService();source,index=service.find(project,brush_id);brush=PlaneSolidService().translated(source.brushes[index],*offset);physical_id=physical_id or new_id("physical");self.created=deepcopy(source);self.created.id=physical_id;self.created.name=source.name+" Copy";self.created.brushes=(brush,);self.created.semantic_object_id=None;self.created.import_session_id=None;self.created.properties={"provenance":"MANUAL_PHYSICAL","duplicated_from":brush_id,"physical_edit_revision":1,"brush_ids":[f"brush:{physical_id}:0"]};self.index=len(project.physical_world.objects);super().__init__(project,"Duplicate Physical Brush",on_change)
    def redo(self):
        if not any(item.id==self.created.id for item in self.project.physical_world.objects):self.project.physical_world.objects.insert(min(self.index,len(self.project.physical_world.objects)),deepcopy(self.created))
        self.changed()
    def undo(self):self.project.physical_world.objects[:]=[item for item in self.project.physical_world.objects if item.id!=self.created.id];self.changed()


class DeletePhysicalBrushCommand(_BrushCommand):
    def __init__(self,project,brush_id,on_change=None):
        service=PhysicalEditingService();obj,index=service.find(project,brush_id);super().__init__(project,"Delete Physical Brush",on_change);self.object_id=obj.id;self.brush_id=brush_id;self.index=index;self.old_brush=deepcopy(obj.brushes[index]);self.old_properties=deepcopy(obj.properties);self.remove_object=len(obj.brushes)==1;self.object=deepcopy(obj);self.object_index=project.physical_world.objects.index(obj)
    def redo(self):
        obj=next(item for item in self.project.physical_world.objects if item.id==self.object_id)
        if self.remove_object:self.project.physical_world.objects.remove(obj)
        else:
            values=list(obj.brushes);del values[self.index];obj.brushes=tuple(values);props=PhysicalEditingService().mark_modified(obj,"DELETE_BRUSH");props["structural_status"]="WARNING";props["leak_risk"]="DELETED_GENERATED_BRUSH";obj.properties=props
        self.changed()
    def undo(self):
        if self.remove_object:self.project.physical_world.objects.insert(min(self.object_index,len(self.project.physical_world.objects)),deepcopy(self.object))
        else:
            obj=next(item for item in self.project.physical_world.objects if item.id==self.object_id);values=list(obj.brushes);values.insert(self.index,deepcopy(self.old_brush));obj.brushes=tuple(values);obj.properties=deepcopy(self.old_properties)
        self.changed()


class SetPhysicalStateCommand(_BrushCommand):
    def __init__(self,project,physical_ids,key,value,on_change=None):
        ids=tuple(sorted(set(physical_ids)));objects=[next(item for item in project.physical_world.objects if item.id==value_id) for value_id in ids];super().__init__(project,f"Set Physical {key}",on_change);self.ids=ids;self.key=key;self.value=bool(value);self.old={item.id:deepcopy(item.properties) for item in objects}
    def redo(self):
        for object_id in self.ids:next(item for item in self.project.physical_world.objects if item.id==object_id).properties[self.key]=self.value
        self.changed()
    def undo(self):
        for object_id,props in self.old.items():next(item for item in self.project.physical_world.objects if item.id==object_id).properties=deepcopy(props)
        self.changed()
