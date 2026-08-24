from copy import deepcopy
from math import isfinite

from PySide6.QtGui import QUndoCommand

from dmd.project.authoring import ensure_authoring_editable, stored_kind
from dmd.project.revisions import advance_authoring_properties


def _object(project,object_id):return project.semantic_world.get(object_id)


class ProjectCommand(QUndoCommand):
    def __init__(self,project,text,on_change=None):super().__init__(text);self.project=project;self.on_change=on_change or (lambda:None)
    def changed(self):self.on_change()


class RenameObjectCommand(ProjectCommand):
    def __init__(self,project,object_id,name,on_change=None):
        if not isinstance(name,str) or not name.strip():raise ValueError("Object name must not be empty")
        obj=_object(project,object_id);super().__init__(project,f'Rename "{obj.name}"',on_change);self.object_id=object_id;self.old=obj.name;self.new=name
    def redo(self):_object(self.project,self.object_id).rename(self.new);self.changed()
    def undo(self):_object(self.project,self.object_id).rename(self.old);self.changed()


class ChangePropertyCommand(ProjectCommand):
    def __init__(self,project,object_id,property_name,value,on_change=None):
        obj=_object(project,object_id)
        if not hasattr(obj,property_name):raise AttributeError(property_name)
        if property_name in {"height","thickness"} and (isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value) or value<=0):raise ValueError(f"{property_name} must be positive and finite")
        if property_name=="base_z" and (isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value)):raise ValueError("base_z must be finite")
        super().__init__(project,f'Change {property_name} for "{obj.name}"',on_change);self.object_id=object_id;self.property_name=property_name;self.old=deepcopy(getattr(obj,property_name));self.new=deepcopy(value)
    def redo(self):setattr(_object(self.project,self.object_id),self.property_name,deepcopy(self.new));self.changed()
    def undo(self):setattr(_object(self.project,self.object_id),self.property_name,deepcopy(self.old));self.changed()


class ChangeDeckCommand(ChangePropertyCommand):
    def __init__(self,project,object_id,deck_id,on_change=None):
        if not any(deck.id==deck_id for deck in project.decks):raise ValueError(f"Unknown Deck ID: {deck_id}")
        super().__init__(project,object_id,"deck_id",deck_id,on_change);self.setText(f'Change Deck for "{_object(project,object_id).name}"')


class MoveObjectCommand(ProjectCommand):
    COMMAND_ID=0xD4D
    def __init__(self,project,object_id,dx,dy,dz=0,on_change=None,gesture_id=None):
        if not all(isinstance(value,(int,float)) and not isinstance(value,bool) and isfinite(value) for value in (dx,dy,dz)):raise ValueError("Move delta must be finite")
        obj=_object(project,object_id);super().__init__(project,f'Move "{obj.name}"',on_change);self.object_id=object_id;self.old_footprint=deepcopy(obj.footprint);self.old_z=obj.base_z;self.dx=dx;self.dy=dy;self.dz=dz;self.new_footprint=tuple((x+dx,y+dy) for x,y in obj.footprint);self.new_z=obj.base_z+dz;self.gesture_id=gesture_id
    def id(self):return self.COMMAND_ID if self.gesture_id is not None else -1
    def mergeWith(self,other):
        if not isinstance(other,MoveObjectCommand) or other.object_id!=self.object_id or other.gesture_id!=self.gesture_id:return False
        self.dx,self.dy,self.dz=other.dx,other.dy,other.dz;self.new_footprint=tuple((x+self.dx,y+self.dy) for x,y in self.old_footprint);self.new_z=self.old_z+self.dz
        obj=_object(self.project,self.object_id);obj.footprint=deepcopy(self.new_footprint);obj.base_z=self.new_z;self.changed();return True
    def redo(self):
        obj=_object(self.project,self.object_id);obj.footprint=deepcopy(self.new_footprint);obj.base_z=self.new_z;self.changed()
    def undo(self):
        obj=_object(self.project,self.object_id);obj.footprint=deepcopy(self.old_footprint);obj.base_z=self.old_z;self.changed()


class SvgAuthoringPropertyCommand(ProjectCommand):
    def __init__(self,project,object_id,property_name,value,on_change=None,text=None):
        obj=_object(project,object_id);ensure_authoring_editable(project,obj)
        if property_name not in {"kind","deck_id","construction","height","thickness","base_z"}:raise AttributeError(property_name)
        if property_name in {"height","thickness"} and (isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value) or value<=0):raise ValueError(f"{property_name} must be positive and finite")
        if property_name=="base_z" and (isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value)):raise ValueError("base_z must be finite")
        if property_name=="deck_id" and not any(deck.id==value for deck in project.decks):raise ValueError(f"Unknown Deck ID: {value}")
        if property_name=="construction" and value not in {"AUTO","HOLLOW","SOLID"}:raise ValueError(f"Unsupported construction: {value}")
        if property_name=="kind":value=stored_kind(value)
        super().__init__(project,text or f"Change {property_name} for \"{obj.name}\"",on_change);self.object_id=object_id;self.property_name=property_name;self.old=deepcopy(getattr(obj,property_name));self.new=deepcopy(value);self.old_properties=deepcopy(obj.properties)
        updates={"user_overrides":deepcopy(obj.properties.get("user_overrides",{}))}
        updates["user_overrides"][property_name]=True
        if property_name=="kind":updates["semantic_resolved"]=True
        if property_name=="deck_id":updates["deck_resolved"]=True
        self.new_properties=advance_authoring_properties(obj,f"CHANGE_{property_name.upper()}",**updates)
    def redo(self):
        obj=_object(self.project,self.object_id);setattr(obj,self.property_name,deepcopy(self.new));obj.properties=deepcopy(self.new_properties)
        self.changed()
    def undo(self):
        obj=_object(self.project,self.object_id);setattr(obj,self.property_name,deepcopy(self.old));obj.properties=deepcopy(self.old_properties);self.changed()


class MoveSvgObjectCommand(MoveObjectCommand):
    def __init__(self,project,object_id,dx,dy,dz=0,on_change=None,gesture_id=None):
        ensure_authoring_editable(project,_object(project,object_id));super().__init__(project,object_id,dx,dy,dz,on_change,gesture_id)


def push_compound_property(document,project,object_ids,property_name,value,on_change=None):
    ids=tuple(object_ids)
    if not ids:return
    document.begin_macro(f"Set {property_name.replace('_',' ').title()} for {len(ids)} Objects")
    try:
        for object_id in ids:document.push(SvgAuthoringPropertyCommand(project,object_id,property_name,value,on_change))
    finally:document.end_macro()
