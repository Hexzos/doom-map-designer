"""Undoable controlled vector mutations for the SVG workspace."""

from __future__ import annotations

from copy import deepcopy
from math import hypot, isfinite

from PySide6.QtGui import QUndoCommand

from dmd.core.config import DEFAULT_WALL_THICKNESS
from dmd.core.world_coordinates import DMD_MIN_SCALE,normalize_degrees,require_world_points
from dmd.gui.transforms import TransformService
from dmd.project import EditableGeometryService, SemanticObject, dmd_created_properties, edited_properties, ensure_authoring_editable, stored_kind
from dmd.project.model import new_id


def _object(project, object_id): return project.semantic_world.get(object_id)


class VectorCommand(QUndoCommand):
    def __init__(self, project, text, on_change=None):
        super().__init__(text);self.project=project;self.on_change=on_change or (lambda:None)
    def changed(self): self.on_change()


class CreateBrushAuthoredPathCommand(VectorCommand):
    EXTENSION="org.doom-map-designer.brush-authored-paths-v1"
    def __init__(self,project,points,closed,working_plane,grid_size,grid_snap,on_change=None):
        points=tuple(tuple(float(value) for value in point) for point in points)
        if len(points)<(3 if closed else 2) or any(len(point)!=3 for point in points):raise ValueError("AUTHORED_PATH_INSUFFICIENT_NODES")
        kind="POLYGON" if closed else "POLYLINE";items=project.extensions.get(self.EXTENSION,{}).get("items",());index=1+sum(item.get("kind")==kind for item in items);identifier=new_id("brush-authored")
        self.record={"id":identifier,"name":f"Brush Authored {kind.title()} {index}","kind":kind,"points":[list(point) for point in points],"closed":bool(closed),"working_plane":str(working_plane),"source_type":"BRUSH_AUTHORED_GEOMETRY","grid":{"enabled":bool(grid_snap),"size":float(grid_size)},"semantic":"REFERENCE","future_roles":["DECORATION_REGION" if closed else "DECORATION_PATH","PLACEMENT_GUIDE"]}
        super().__init__(project,f"Create Brush Authored {kind.title()}",on_change)
    def redo(self):
        extension=self.project.extensions.setdefault(self.EXTENSION,{"version":1,"items":[]});extension.setdefault("items",[]).append(deepcopy(self.record));self.changed()
    def undo(self):
        extension=self.project.extensions.get(self.EXTENSION,{"items":[]});extension["items"]=[item for item in extension.get("items",[]) if item.get("id")!=self.record["id"]];self.changed()


class DeleteBrushAuthoredPathsCommand(VectorCommand):
    def __init__(self,project,ids,on_change=None):
        super().__init__(project,"Delete Authored Paths",on_change)
        self.key=CreateBrushAuthoredPathCommand.EXTENSION
        self.before=deepcopy(project.extensions.get(self.key,{"version":1,"items":[]}))
        self.after=deepcopy(self.before)
        self.after["items"]=[item for item in self.after["items"] if item["id"] not in set(ids)]
    def redo(self):self.project.extensions[self.key]=deepcopy(self.after);self.changed()
    def undo(self):self.project.extensions[self.key]=deepcopy(self.before);self.changed()


class ReplaceFootprintCommand(VectorCommand):
    COMMAND_IDS={"MOVE":0x1411,"RESIZE":0x1412,"ROTATE":0x1413,"SCALE":0x1414,"VERTEX":0x1415,"EDGE":0x1416}
    def __init__(self,project,object_id,footprint,operation,on_change=None,gesture_id=None,text=None,extra_properties=None):
        obj=_object(project,object_id);ensure_authoring_editable(project,obj);_finite_points(footprint);require_world_points(footprint);super().__init__(project,text or f"{operation.title()} {obj.name}",on_change);self.object_id=object_id;self.old=deepcopy(obj.footprint);self.new=tuple(tuple(point) for point in footprint);self.old_properties=deepcopy(obj.properties);self.new_properties=edited_properties(obj,operation,**(extra_properties or {}));self.operation=operation;self.gesture_id=gesture_id
    def id(self):return self.COMMAND_IDS.get(self.operation,-1) if self.gesture_id is not None else -1
    def mergeWith(self,other):
        if not isinstance(other,ReplaceFootprintCommand) or other.object_id!=self.object_id or other.operation!=self.operation or other.gesture_id!=self.gesture_id:return False
        self.new=deepcopy(other.new);self.new_properties=deepcopy(other.new_properties);self._apply(self.new,self.new_properties);return True
    def _apply(self,footprint,properties):
        obj=_object(self.project,self.object_id);obj.footprint=deepcopy(footprint);obj.properties=deepcopy(properties)
        from dmd.project.boundary_connections import BoundaryConnectionService
        BoundaryConnectionService().refresh_project(self.project);self.changed()
    def redo(self):self._apply(self.new,self.new_properties)
    def undo(self):self._apply(self.old,self.old_properties)


class MoveVectorObjectCommand(ReplaceFootprintCommand):
    def __init__(self,project,object_id,dx,dy,on_change=None,gesture_id=None):
        _finite_values(dx,dy);obj=_object(project,object_id);self.delta=(dx,dy);new=TransformService().translated_footprint(obj.footprint,dx,dy);super().__init__(project,object_id,new,"MOVE",on_change,gesture_id,f"Move {obj.name}")
    def mergeWith(self,other):
        if not isinstance(other,MoveVectorObjectCommand) or other.object_id!=self.object_id or other.gesture_id!=self.gesture_id:return False
        self.delta=other.delta;self.new=TransformService().translated_footprint(self.old,*self.delta);self.new_properties=deepcopy(other.new_properties);self._apply(self.new,self.new_properties);return True


class ResizeVectorObjectCommand(ReplaceFootprintCommand):
    def __init__(self,project,object_id,width,height,on_change=None,gesture_id=None):
        obj=_object(project,object_id);new=EditableGeometryService().resized(obj.footprint,width,height);super().__init__(project,object_id,new,"RESIZE",on_change,gesture_id,f"Resize {obj.name}",{"transform_width":width,"transform_height":height})


class PositionVectorObjectCommand(ReplaceFootprintCommand):
    def __init__(self,project,object_id,x,y,on_change=None):
        obj=_object(project,object_id);new=EditableGeometryService().positioned(obj.footprint,x,y);super().__init__(project,object_id,new,"MOVE",on_change,None,f"Position {obj.name}")


class RotateVectorObjectCommand(ReplaceFootprintCommand):
    def __init__(self,project,object_id,degrees_value,on_change=None,gesture_id=None):
        _finite_values(degrees_value);obj=_object(project,object_id);x1,y1,x2,y2=EditableGeometryService().bounds(obj.footprint);new=TransformService().rotated_footprint(obj.footprint,degrees_value,((x1+x2)/2,(y1+y2)/2));total=normalize_degrees(float(obj.properties.get("rotation_degrees",0))+degrees_value);super().__init__(project,object_id,new,"ROTATE",on_change,gesture_id,f"Rotate {obj.name}",{"rotation_degrees":total})


class ScaleVectorObjectCommand(ReplaceFootprintCommand):
    def __init__(self,project,object_id,scale_x,scale_y,on_change=None,gesture_id=None):
        _finite_values(scale_x,scale_y)
        if scale_x<=0 or scale_y<=0:raise ValueError("Scale must be positive")
        obj=_object(project,object_id);total_x=float(obj.properties.get("scale_x",1))*scale_x;total_y=float(obj.properties.get("scale_y",1))*scale_y
        if total_x<DMD_MIN_SCALE-1e-9 or total_y<DMD_MIN_SCALE-1e-9:raise ValueError("SCALE_BELOW_SAFE_MINIMUM")
        total_x=max(DMD_MIN_SCALE,total_x);total_y=max(DMD_MIN_SCALE,total_y)
        x1,y1,x2,y2=EditableGeometryService().bounds(obj.footprint);new=TransformService().scaled_footprint(obj.footprint,scale_x,scale_y,((x1+x2)/2,(y1+y2)/2));super().__init__(project,object_id,new,"SCALE",on_change,gesture_id,f"Scale {obj.name}",{"scale_x":total_x,"scale_y":total_y})


class MirrorVectorObjectCommand(ReplaceFootprintCommand):
    def __init__(self,project,object_id,axis,on_change=None):
        if axis not in {"X","Y"}:raise ValueError("Mirror axis must be X or Y")
        obj=_object(project,object_id);x1,y1,x2,y2=EditableGeometryService().bounds(obj.footprint);sx,sy=(-1,1) if axis=="X" else (1,-1);new=TransformService().scaled_footprint(obj.footprint,sx,sy,((x1+x2)/2,(y1+y2)/2));new=tuple(reversed(new));super().__init__(project,object_id,new,"MIRROR",on_change,None,f"Mirror {obj.name} {axis}",{"mirror_axis":axis})


class MoveVertexCommand(ReplaceFootprintCommand):
    def __init__(self,project,object_id,vertex_index,x,y,on_change=None,gesture_id=None):
        _finite_values(x,y);obj=_object(project,object_id)
        if not 0<=vertex_index<len(obj.footprint):raise IndexError(vertex_index)
        points=list(obj.footprint);points[vertex_index]=(x,y);super().__init__(project,object_id,points,"VERTEX",on_change,gesture_id,f"Move Vertex {vertex_index} of {obj.name}",{"selected_vertex":vertex_index})


class MoveVerticesCommand(ReplaceFootprintCommand):
    def __init__(self,project,object_id,indices,dx,dy,on_change=None):
        _finite_values(dx,dy);obj=_object(project,object_id);indices=tuple(sorted(set(indices)))
        if not indices or any(not 0<=index<len(obj.footprint) for index in indices):raise IndexError("Invalid vertex selection")
        points=list(obj.footprint)
        for index in indices:points[index]=(points[index][0]+dx,points[index][1]+dy)
        super().__init__(project,object_id,points,"VERTEX",on_change,None,f"Move {len(indices)} Vertices of {obj.name}",{"selected_vertices":list(indices)})


class MoveEdgeCommand(MoveVerticesCommand):
    def __init__(self,project,object_id,edge_index,dx,dy,on_change=None,gesture_id=None):
        obj=_object(project,object_id)
        if not 0<=edge_index<len(obj.footprint):raise IndexError(edge_index)
        ReplaceFootprintCommand.__init__(self,project,object_id,_move_indices(obj.footprint,(edge_index,(edge_index+1)%len(obj.footprint)),dx,dy),"EDGE",on_change,gesture_id,f"Move Edge {edge_index} of {obj.name}",{"selected_edge":edge_index})


class AddVertexCommand(ReplaceFootprintCommand):
    def __init__(self,project,object_id,edge_index,x=None,y=None,on_change=None):
        obj=_object(project,object_id)
        if not 0<=edge_index<len(obj.footprint):raise IndexError(edge_index)
        start=obj.footprint[edge_index];end=obj.footprint[(edge_index+1)%len(obj.footprint)];point=((start[0]+end[0])/2,(start[1]+end[1])/2) if x is None or y is None else (x,y);_finite_points((point,));points=list(obj.footprint);points.insert(edge_index+1,point);_require_valid(obj,points);super().__init__(project,object_id,points,"ADD_VERTEX",on_change,None,f"Add Vertex to {obj.name}")


class DeleteVertexCommand(ReplaceFootprintCommand):
    def __init__(self,project,object_id,vertex_index,on_change=None):
        obj=_object(project,object_id)
        if not 0<=vertex_index<len(obj.footprint):raise IndexError(vertex_index)
        points=list(obj.footprint);del points[vertex_index];_require_valid(obj,points);super().__init__(project,object_id,points,"DELETE_VERTEX",on_change,None,f"Delete Vertex from {obj.name}")


class DeleteVerticesCommand(ReplaceFootprintCommand):
    def __init__(self,project,object_id,indices,on_change=None):
        obj=_object(project,object_id);indices=tuple(sorted(set(indices)))
        if not indices or any(not 0<=index<len(obj.footprint) for index in indices):raise IndexError("Invalid vertex selection")
        points=[point for index,point in enumerate(obj.footprint) if index not in indices];_require_valid(obj,points);super().__init__(project,object_id,points,"DELETE_VERTICES",on_change,None,f"Delete {len(indices)} Vertices from {obj.name}",{"deleted_vertices":list(indices)})


class ChamferCornerCommand(ReplaceFootprintCommand):
    def __init__(self,project,object_id,vertex_index,distance,on_change=None):
        if not isfinite(distance) or distance<=0:raise ValueError("Chamfer distance must be positive and finite")
        obj=_object(project,object_id);points=list(obj.footprint)
        if not 0<=vertex_index<len(points):raise IndexError(vertex_index)
        previous,corner,following=points[vertex_index-1],points[vertex_index],points[(vertex_index+1)%len(points)];first=_toward(corner,previous,distance);second=_toward(corner,following,distance);result=points[:vertex_index]+[first,second]+points[vertex_index+1:];_require_valid(obj,result);super().__init__(project,object_id,result,"CHAMFER",on_change,None,f"Chamfer Corner of {obj.name}",{"chamfer_distance":distance})


class RadiusCornerCommand(ReplaceFootprintCommand):
    def __init__(self,project,object_id,vertex_index,radius,on_change=None,segments=4,grid_size=16):
        from dmd.project.corner_radius import SVGCornerRadiusService
        indices=(vertex_index,) if isinstance(vertex_index,int) else tuple(vertex_index);obj=_object(project,object_id)
        try:candidate=SVGCornerRadiusService().propose(obj,indices,radius,segments)
        except ValueError as error:
            if str(error)=="CORNER_RADIUS_TOO_LARGE":raise ValueError("CORNER_RADIUS_TOO_LARGE: Radius exceeds adjacent edge length") from error
            raise
        radii=dict(obj.properties.get("corner_radii",{}))
        for index in indices:radii[str(index)]=float(candidate.radius)
        super().__init__(project,object_id,candidate.footprint,"RADIUS",on_change,None,f"Radius {len(indices)} Corner(s) of {obj.name}",{"corner_radii":radii,"corner_radius_requested":float(radius),"corner_radius_effective":float(candidate.radius),"curve_representation":"PARAMETRIC_RADIUS","corner_radius_approximation":"SEGMENTED_CIRCULAR_ARC","corner_radius_segments":candidate.segments,"corner_radius_grid_size":float(grid_size)})


class DuplicateSemanticObjectCommand(VectorCommand):
    def __init__(self,project,object_id,offset=(16,16),on_change=None):
        source=_object(project,object_id);super().__init__(project,f"Duplicate {source.name}",on_change);self.source_id=object_id;self.duplicate=deepcopy(source);self.duplicate.id=new_id("semantic");self.duplicate.name=f"{source.name} Copy";self.duplicate.source_id=None;self.duplicate.source_object_id=None;self.duplicate.generated_object_ids=[];self.duplicate.footprint=TransformService().translated_footprint(source.footprint,*offset);self.duplicate.properties=dmd_created_properties("DUPLICATE");self.index=len(project.semantic_world.objects)
    def redo(self):
        if not any(obj.id==self.duplicate.id for obj in self.project.semantic_world.objects):self.project.semantic_world.objects.insert(min(self.index,len(self.project.semantic_world.objects)),self.duplicate)
        self.changed()
    def undo(self):self.project.semantic_world.objects[:]=[obj for obj in self.project.semantic_world.objects if obj.id!=self.duplicate.id];self.changed()


class CreateSemanticShapeCommand(VectorCommand):
    def __init__(self,project,kind,deck_id,footprint,name=None,on_change=None,height=None,thickness=None):
        if deck_id is not None and not any(deck.id==deck_id for deck in project.decks):raise ValueError(f"Unknown Deck ID: {deck_id}")
        # Create owns geometry only; semantic intent is assigned afterwards.
        kind="REFERENCE";stored=stored_kind(kind);_finite_points(footprint);require_world_points(footprint);construction="AUTO";height=0;thickness=0
        properties=dmd_created_properties();properties.update({"geometry_closed":True,"semantic_resolved":False,"display_name_origin":"AUTO"})
        deck=next((deck for deck in project.decks if deck.id==deck_id),None);base_z=(getattr(deck,"base_z",getattr(deck,"reference_z",0)) or 0) if deck else 0
        if name is None:
            used={obj.name for obj in project.semantic_world.objects};index=1
            while f"DMD Reference {index}" in used:index+=1
            name=f"DMD Reference {index}"
        else:properties["display_name_origin"]="USER"
        properties["automatic_display_name"]=name
        self.created=SemanticObject(new_id("semantic"),name,stored,deck_id,None,None,tuple(footprint),base_z,height,thickness,construction,properties=properties)
        _require_valid(self.created,self.created.footprint);super().__init__(project,f"Create {kind.title()}",on_change);self.index=len(project.semantic_world.objects)
    def redo(self):
        if not any(obj.id==self.created.id for obj in self.project.semantic_world.objects):self.project.semantic_world.objects.insert(min(self.index,len(self.project.semantic_world.objects)),self.created)
        self.changed()
    def undo(self):self.project.semantic_world.objects[:]=[obj for obj in self.project.semantic_world.objects if obj.id!=self.created.id];self.changed()


class DeleteSemanticShapeCommand(VectorCommand):
    def __init__(self,project,object_id,on_change=None):
        obj=_object(project,object_id);ensure_authoring_editable(project,obj);super().__init__(project,f"Delete {obj.name}",on_change);self.object=deepcopy(obj);self.index=project.semantic_world.objects.index(obj);self.memberships={session.id:session.semantic_object_ids.index(object_id) for session in project.imports if object_id in session.semantic_object_ids}
    def redo(self):
        self.project.semantic_world.objects[:]=[obj for obj in self.project.semantic_world.objects if obj.id!=self.object.id]
        for session in self.project.imports:session.semantic_object_ids[:]=[value for value in session.semantic_object_ids if value!=self.object.id]
        self.changed()
    def undo(self):
        self.project.semantic_world.objects.insert(min(self.index,len(self.project.semantic_world.objects)),deepcopy(self.object))
        for session in self.project.imports:
            if session.id in self.memberships:session.semantic_object_ids.insert(min(self.memberships[session.id],len(session.semantic_object_ids)),self.object.id)
        self.changed()


class DeleteSemanticShapesCommand(VectorCommand):
    """Delete SVG sources as one exact, undoable authoring mutation."""
    def __init__(self,project,object_ids,on_change=None):
        ids=tuple(dict.fromkeys(object_ids))
        if not ids:raise ValueError("DELETE_REQUIRES_SELECTION")
        objects=[_object(project,value) for value in ids]
        for obj in objects:ensure_authoring_editable(project,obj)
        super().__init__(project,f"Delete {len(ids)} Vector(s)",on_change);self.ids=ids;self.objects=[(project.semantic_world.objects.index(obj),deepcopy(obj)) for obj in objects];self.memberships={session.id:[(index,value) for index,value in enumerate(session.semantic_object_ids) if value in ids] for session in project.imports};self.relationships=[(index,deepcopy(value)) for index,value in enumerate(project.semantic_world.relationships) if value.get("source_id") in ids or value.get("target_id") in ids];self.location_extension=deepcopy(project.extensions.get("org.doom-map-designer.locations-v1"))
    def redo(self):
        selected=set(self.ids);self.project.semantic_world.objects[:]=[obj for obj in self.project.semantic_world.objects if obj.id not in selected];self.project.semantic_world.relationships[:]=[value for value in self.project.semantic_world.relationships if value.get("source_id") not in selected and value.get("target_id") not in selected]
        for session in self.project.imports:session.semantic_object_ids[:]=[value for value in session.semantic_object_ids if value not in selected]
        locations=self.project.extensions.get("org.doom-map-designer.locations-v1",{}).get("locations",[])
        for location in locations:location["member_object_ids"]=[value for value in location.get("member_object_ids",[]) if value not in selected]
        self.changed()
    def undo(self):
        for index,obj in sorted(self.objects):self.project.semantic_world.objects.insert(min(index,len(self.project.semantic_world.objects)),deepcopy(obj))
        for index,value in sorted(self.relationships):self.project.semantic_world.relationships.insert(min(index,len(self.project.semantic_world.relationships)),deepcopy(value))
        for session in self.project.imports:
            for index,value in self.memberships.get(session.id,[]):session.semantic_object_ids.insert(min(index,len(session.semantic_object_ids)),value)
        if self.location_extension is not None:self.project.extensions["org.doom-map-designer.locations-v1"]=deepcopy(self.location_extension)
        self.changed()


def align_objects(document,project,object_ids,alignment,on_change=None):
    ids=tuple(object_ids)
    if len(ids)<2:raise ValueError("Alignment requires multiple objects")
    bounds={object_id:EditableGeometryService().bounds(_object(project,object_id).footprint) for object_id in ids};valid={"LEFT","RIGHT","TOP","BOTTOM","CENTER_X","CENTER_Y"}
    if alignment not in valid:raise ValueError(alignment)
    values={"LEFT":min(item[0] for item in bounds.values()),"RIGHT":max(item[2] for item in bounds.values()),"TOP":min(item[1] for item in bounds.values()),"BOTTOM":max(item[3] for item in bounds.values()),"CENTER_X":sum((item[0]+item[2])/2 for item in bounds.values())/len(ids),"CENTER_Y":sum((item[1]+item[3])/2 for item in bounds.values())/len(ids)};target=values[alignment];document.begin_macro(f"Align {len(ids)} Objects {alignment.title()}")
    try:
        for object_id in ids:
            x1,y1,x2,y2=bounds[object_id];dx={"LEFT":target-x1,"RIGHT":target-x2,"CENTER_X":target-(x1+x2)/2}.get(alignment,0);dy={"TOP":target-y1,"BOTTOM":target-y2,"CENTER_Y":target-(y1+y2)/2}.get(alignment,0);document.push(MoveVectorObjectCommand(project,object_id,dx,dy,on_change))
    finally:document.end_macro()


def _move_indices(points,indices,dx,dy):
    _finite_values(dx,dy);output=list(points)
    for index in indices:output[index]=(output[index][0]+dx,output[index][1]+dy)
    return output


def _require_valid(obj,points):
    candidate=deepcopy(obj);candidate.footprint=tuple(points);result=EditableGeometryService().validate(candidate)
    if not result.valid:raise ValueError(result.diagnostics[0].code)


def _toward(start,end,distance):
    length=hypot(end[0]-start[0],end[1]-start[1])
    if distance>=length:raise ValueError("Corner distance exceeds adjacent edge length")
    return start[0]+(end[0]-start[0])*distance/length,start[1]+(end[1]-start[1])*distance/length


def _finite_points(points):
    if not points:raise ValueError("Footprint must not be empty")
    for point in points:
        if len(point)!=2:_finite_values(float("nan"))
        _finite_values(*point)


def _finite_values(*values):
    if not all(isinstance(value,(int,float)) and not isinstance(value,bool) and isfinite(value) for value in values):raise ValueError("Geometry values must be finite")
