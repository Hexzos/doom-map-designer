from copy import deepcopy
from math import isfinite

from PySide6.QtGui import QUndoCommand

from dmd.project.authoring import ensure_authoring_editable, semantic_assignment_error, stored_kind
from dmd.project.revisions import advance_authoring_properties
from dmd.project.boundary_connections import BoundaryConnectionService,BoundaryConnectionState


def _object(project,object_id):return project.semantic_world.get(object_id)

def _looks_automatic(name):
    import re
    return bool(re.match(r"^(?:DMD |Imported SVG |Drawn )?(?:Reference|Room|Corridor|Solid|Void|Negative|Vertical Connector)(?: \d+)?$",str(name),re.I))

def _next_semantic_name(project,obj,kind):
    label=str(kind).replace("_"," ").title();prefix="Imported SVG" if obj.name.startswith("Imported SVG ") else "Drawn" if obj.name.startswith("Drawn ") else "DMD"
    stem=f"{prefix} {label}";used={item.name for item in project.semantic_world.objects if item.id!=obj.id};index=1
    while f"{stem} {index}" in used:index+=1
    return f"{stem} {index}"


class ProjectCommand(QUndoCommand):
    def __init__(self,project,text,on_change=None):super().__init__(text);self.project=project;self.on_change=on_change or (lambda:None)
    def changed(self):self.on_change()


class RenameObjectCommand(ProjectCommand):
    def __init__(self,project,object_id,name,on_change=None):
        if not isinstance(name,str) or not name.strip():raise ValueError("Object name must not be empty")
        obj=_object(project,object_id);super().__init__(project,f'Rename "{obj.name}"',on_change);self.object_id=object_id;self.old=obj.name;self.new=name.strip();self.old_properties=deepcopy(obj.properties)
    def redo(self):
        obj=_object(self.project,self.object_id);obj.rename(self.new);obj.properties["display_name_origin"]="USER";self.changed()
    def undo(self):
        obj=_object(self.project,self.object_id);obj.rename(self.old);obj.properties=deepcopy(self.old_properties);self.changed()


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
        obj=_object(self.project,self.object_id);obj.footprint=deepcopy(self.new_footprint);obj.base_z=self.new_z
        from dmd.project.boundary_connections import BoundaryConnectionService
        BoundaryConnectionService().refresh_project(self.project);self.changed();return True
    def redo(self):
        obj=_object(self.project,self.object_id);obj.footprint=deepcopy(self.new_footprint);obj.base_z=self.new_z
        from dmd.project.boundary_connections import BoundaryConnectionService
        BoundaryConnectionService().refresh_project(self.project);self.changed()
    def undo(self):
        obj=_object(self.project,self.object_id);obj.footprint=deepcopy(self.old_footprint);obj.base_z=self.old_z
        from dmd.project.boundary_connections import BoundaryConnectionService
        BoundaryConnectionService().refresh_project(self.project);self.changed()


class SvgAuthoringPropertyCommand(ProjectCommand):
    def __init__(self,project,object_id,property_name,value,on_change=None,text=None):
        obj=_object(project,object_id);ensure_authoring_editable(project,obj)
        if property_name not in {"kind","deck_id","construction","height","thickness","base_z"}:raise AttributeError(property_name)
        if property_name in {"height","thickness"} and (isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value) or value<=0):raise ValueError(f"{property_name} must be positive and finite")
        if property_name=="base_z" and (isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value)):raise ValueError("base_z must be finite")
        if property_name=="deck_id" and not any(deck.id==value for deck in project.decks):raise ValueError(f"Unknown Deck ID: {value}")
        if property_name=="construction" and value not in {"AUTO","HOLLOW","SOLID"}:raise ValueError(f"Unsupported construction: {value}")
        if property_name=="kind":
            error=semantic_assignment_error(obj,value)
            if error:raise ValueError(error)
            value=stored_kind(value)
        super().__init__(project,text or f"Change {property_name} for \"{obj.name}\"",on_change);self.object_id=object_id;self.property_name=property_name;self.old=deepcopy(getattr(obj,property_name));self.new=deepcopy(value);self.old_properties=deepcopy(obj.properties);self.old_name=obj.name
        updates={"user_overrides":deepcopy(obj.properties.get("user_overrides",{}))}
        updates["user_overrides"][property_name]=True
        if property_name=="kind":
            updates["semantic_resolved"]=True
            if obj.properties.get("display_name_origin")=="AUTO" or (obj.properties.get("display_name_origin") is None and _looks_automatic(obj.name)):
                updates["display_name_origin"]="AUTO";updates["automatic_display_name"]=_next_semantic_name(project,obj,value)
        if property_name=="deck_id":updates["deck_resolved"]=True
        self.new_properties=advance_authoring_properties(obj,f"CHANGE_{property_name.upper()}",**updates)
    def redo(self):
        obj=_object(self.project,self.object_id);setattr(obj,self.property_name,deepcopy(self.new));obj.properties=deepcopy(self.new_properties)
        if self.property_name=="kind" and obj.properties.get("display_name_origin")=="AUTO" and obj.properties.get("automatic_display_name"):obj.name=obj.properties["automatic_display_name"]
        self.changed()
    def undo(self):
        obj=_object(self.project,self.object_id);setattr(obj,self.property_name,deepcopy(self.old));obj.properties=deepcopy(self.old_properties);obj.name=self.old_name;self.changed()


class SetCurveApproximationCommand(ProjectCommand):
    """Explicitly approve an evaluated SVG curve for physical polygon output."""
    PROFILES={"COARSE":(16.0,8.0,64,128,12),"STANDARD":(4.0,8.0,64,128,12),"FINE":(2.0,8.0,64,128,12)}
    def __init__(self,project,object_ids,profile="STANDARD",on_change=None):
        ids=tuple(dict.fromkeys(object_ids));profile=str(profile).upper()
        if profile not in self.PROFILES:raise ValueError("CURVE_APPROXIMATION_PROFILE_INVALID")
        objects=[_object(project,value) for value in ids]
        if not objects or any(not obj.properties.get("curve_segments") for obj in objects):raise ValueError("CURVE_APPROXIMATION_REQUIRES_CURVE_SELECTION")
        for obj in objects:ensure_authoring_editable(project,obj)
        super().__init__(project,f"Approve {profile.title()} Curve Approximation",on_change);self.ids=ids;self.profile=profile;self.old={obj.id:deepcopy(obj.properties) for obj in objects}
    def redo(self):
        chord,minimum,max_curve,max_path,depth=self.PROFILES[self.profile]
        for object_id in self.ids:
            obj=_object(self.project,object_id);obj.properties=advance_authoring_properties(obj,"APPROVE_CURVE_PHYSICAL_APPROXIMATION",curve_physical_approximation_accepted=True,curve_approximation_profile=self.profile,curve_approximation_tolerance={"max_chord_error":chord,"min_segment_length":minimum,"max_segments_per_curve":max_curve,"max_segments_per_path":max_path,"max_subdivision_depth":depth},curve_approximation_original_footprint=[list(point) for point in obj.footprint])
        self.changed()
    def undo(self):
        for object_id,properties in self.old.items():_object(self.project,object_id).properties=deepcopy(properties)
        self.changed()


class MoveSvgObjectCommand(MoveObjectCommand):
    def __init__(self,project,object_id,dx,dy,dz=0,on_change=None,gesture_id=None):
        ensure_authoring_editable(project,_object(project,object_id));super().__init__(project,object_id,dx,dy,dz,on_change,gesture_id)


class SnapConnectionCommand(ProjectCommand):
    """Explicitly move one editable near boundary onto a fixed reference."""
    def __init__(self,project,moving_id,fixed_id,on_change=None):
        moving=_object(project,moving_id);fixed=_object(project,fixed_id);ensure_authoring_editable(project,moving)
        service=BoundaryConnectionService();mapping=service._mapping(project,moving,fixed);connection=service.analyze_pair(moving,fixed,mapping)
        if connection.state is not BoundaryConnectionState.NEAR or connection.snap_delta_source is None:raise ValueError("SNAP_CONNECTION_REQUIRES_NEAR_CONNECTION")
        super().__init__(project,f'Snap Connection "{moving.name}" to "{fixed.name}"',on_change);self.moving_id=moving_id;self.fixed_id=fixed_id;self.gap_mm=connection.gap_mm;self.delta=connection.snap_delta_source;self.old_footprint=deepcopy(moving.footprint);self.old_properties=deepcopy(moving.properties);self.old_relationships=deepcopy(project.semantic_world.relationships);self.new_footprint=tuple((x+self.delta[0],y+self.delta[1]) for x,y in moving.footprint);self.new_properties=advance_authoring_properties(moving,"SNAP_CONNECTION",connection_target_id=fixed_id,previous_gap_mm=self.gap_mm)
        probe=deepcopy(project);obj=_object(probe,moving_id);obj.footprint=deepcopy(self.new_footprint);obj.properties=deepcopy(self.new_properties);result=service.analyze_pair(obj,_object(probe,fixed_id),mapping)
        if result.state is not BoundaryConnectionState.EXACT or not result.opening_eligible:raise ValueError("SNAP_CONNECTION_DID_NOT_CREATE_SHARED_SEGMENT")
        service.refresh_project(probe);self.new_relationships=deepcopy(probe.semantic_world.relationships)
    def redo(self):
        obj=_object(self.project,self.moving_id);obj.footprint=deepcopy(self.new_footprint);obj.properties=deepcopy(self.new_properties);self.project.semantic_world.relationships=deepcopy(self.new_relationships);self.changed()
    def undo(self):
        obj=_object(self.project,self.moving_id);obj.footprint=deepcopy(self.old_footprint);obj.properties=deepcopy(self.old_properties);self.project.semantic_world.relationships=deepcopy(self.old_relationships);self.changed()


def push_compound_property(document,project,object_ids,property_name,value,on_change=None):
    ids=tuple(object_ids)
    if not ids:return
    document.begin_macro(f"Set {property_name.replace('_',' ').title()} for {len(ids)} Objects")
    try:
        for object_id in ids:document.push(SvgAuthoringPropertyCommand(project,object_id,property_name,value,on_change))
    finally:document.end_macro()
