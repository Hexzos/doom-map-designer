"""Undoable controlled vector mutations for the SVG workspace."""

from __future__ import annotations

from copy import deepcopy
from math import hypot, isfinite

from PySide6.QtGui import QUndoCommand

from dmd.core.config import DEFAULT_WALL_THICKNESS
from dmd.gui.transforms import TransformService
from dmd.project import EditableGeometryService, SemanticObject, dmd_created_properties, edited_properties, ensure_authoring_editable, stored_kind
from dmd.project.model import new_id


def _object(project, object_id): return project.semantic_world.get(object_id)


class VectorCommand(QUndoCommand):
    def __init__(self, project, text, on_change=None):
        super().__init__(text);self.project=project;self.on_change=on_change or (lambda:None)
    def changed(self): self.on_change()


class ReplaceFootprintCommand(VectorCommand):
    COMMAND_IDS={"MOVE":0x1411,"RESIZE":0x1412,"ROTATE":0x1413,"SCALE":0x1414,"VERTEX":0x1415,"EDGE":0x1416}
    def __init__(self,project,object_id,footprint,operation,on_change=None,gesture_id=None,text=None,extra_properties=None):
        obj=_object(project,object_id);ensure_authoring_editable(project,obj);_finite_points(footprint);super().__init__(project,text or f"{operation.title()} {obj.name}",on_change);self.object_id=object_id;self.old=deepcopy(obj.footprint);self.new=tuple(tuple(point) for point in footprint);self.old_properties=deepcopy(obj.properties);self.new_properties=edited_properties(obj,operation,**(extra_properties or {}));self.operation=operation;self.gesture_id=gesture_id
    def id(self):return self.COMMAND_IDS.get(self.operation,-1) if self.gesture_id is not None else -1
    def mergeWith(self,other):
        if not isinstance(other,ReplaceFootprintCommand) or other.object_id!=self.object_id or other.operation!=self.operation or other.gesture_id!=self.gesture_id:return False
        self.new=deepcopy(other.new);self.new_properties=deepcopy(other.new_properties);self._apply(self.new,self.new_properties);return True
    def _apply(self,footprint,properties):
        obj=_object(self.project,self.object_id);obj.footprint=deepcopy(footprint);obj.properties=deepcopy(properties);self.changed()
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
        _finite_values(degrees_value);obj=_object(project,object_id);x1,y1,x2,y2=EditableGeometryService().bounds(obj.footprint);new=TransformService().rotated_footprint(obj.footprint,degrees_value,((x1+x2)/2,(y1+y2)/2));total=float(obj.properties.get("rotation_degrees",0))+degrees_value;super().__init__(project,object_id,new,"ROTATE",on_change,gesture_id,f"Rotate {obj.name}",{"rotation_degrees":total})


class ScaleVectorObjectCommand(ReplaceFootprintCommand):
    def __init__(self,project,object_id,scale_x,scale_y,on_change=None,gesture_id=None):
        _finite_values(scale_x,scale_y)
        if scale_x==0 or scale_y==0:raise ValueError("Scale must not be zero")
        obj=_object(project,object_id);x1,y1,x2,y2=EditableGeometryService().bounds(obj.footprint);new=TransformService().scaled_footprint(obj.footprint,scale_x,scale_y,((x1+x2)/2,(y1+y2)/2));super().__init__(project,object_id,new,"SCALE",on_change,gesture_id,f"Scale {obj.name}",{"scale_x":float(obj.properties.get("scale_x",1))*scale_x,"scale_y":float(obj.properties.get("scale_y",1))*scale_y})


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


class ChamferCornerCommand(ReplaceFootprintCommand):
    def __init__(self,project,object_id,vertex_index,distance,on_change=None):
        if not isfinite(distance) or distance<=0:raise ValueError("Chamfer distance must be positive and finite")
        obj=_object(project,object_id);points=list(obj.footprint)
        if not 0<=vertex_index<len(points):raise IndexError(vertex_index)
        previous,corner,following=points[vertex_index-1],points[vertex_index],points[(vertex_index+1)%len(points)];first=_toward(corner,previous,distance);second=_toward(corner,following,distance);result=points[:vertex_index]+[first,second]+points[vertex_index+1:];_require_valid(obj,result);super().__init__(project,object_id,result,"CHAMFER",on_change,None,f"Chamfer Corner of {obj.name}",{"chamfer_distance":distance})


class RadiusCornerCommand(VectorCommand):
    def __init__(self,project,object_id,vertex_index,radius,on_change=None):
        obj=_object(project,object_id);ensure_authoring_editable(project,obj)
        if not isfinite(radius) or radius<=0:raise ValueError("Radius must be positive and finite")
        if not 0<=vertex_index<len(obj.footprint):raise IndexError(vertex_index)
        previous,corner,following=obj.footprint[vertex_index-1],obj.footprint[vertex_index],obj.footprint[(vertex_index+1)%len(obj.footprint)]
        if radius>=min(hypot(previous[0]-corner[0],previous[1]-corner[1]),hypot(following[0]-corner[0],following[1]-corner[1])):raise ValueError("Radius exceeds adjacent edge length")
        super().__init__(project,f"Radius Corner of {obj.name}",on_change);self.object_id=object_id;self.old=deepcopy(obj.properties);radii=dict(obj.properties.get("corner_radii",{}));radii[str(vertex_index)]=radius;self.new=edited_properties(obj,"RADIUS",corner_radii=radii,curve_representation="PARAMETRIC_RADIUS")
    def _apply(self,value):_object(self.project,self.object_id).properties=deepcopy(value);self.changed()
    def redo(self):self._apply(self.new)
    def undo(self):self._apply(self.old)


class DuplicateSemanticObjectCommand(VectorCommand):
    def __init__(self,project,object_id,offset=(16,16),on_change=None):
        source=_object(project,object_id);super().__init__(project,f"Duplicate {source.name}",on_change);self.source_id=object_id;self.duplicate=deepcopy(source);self.duplicate.id=new_id("semantic");self.duplicate.name=f"{source.name} Copy";self.duplicate.source_id=None;self.duplicate.source_object_id=None;self.duplicate.generated_object_ids=[];self.duplicate.footprint=TransformService().translated_footprint(source.footprint,*offset);self.duplicate.properties=dmd_created_properties("DUPLICATE");self.index=len(project.semantic_world.objects)
    def redo(self):
        if not any(obj.id==self.duplicate.id for obj in self.project.semantic_world.objects):self.project.semantic_world.objects.insert(min(self.index,len(self.project.semantic_world.objects)),self.duplicate)
        self.changed()
    def undo(self):self.project.semantic_world.objects[:]=[obj for obj in self.project.semantic_world.objects if obj.id!=self.duplicate.id];self.changed()


class CreateSemanticShapeCommand(VectorCommand):
    def __init__(self,project,kind,deck_id,footprint,name=None,on_change=None,height=None,thickness=None):
        if not any(deck.id==deck_id for deck in project.decks):raise ValueError(f"Unknown Deck ID: {deck_id}")
        kind=kind.upper();stored=stored_kind(kind);_finite_points(footprint);construction="SOLID" if kind=="SOLID" else "AUTO";height=160 if height is None else height;thickness=DEFAULT_WALL_THICKNESS if thickness is None else thickness
        if kind in {"VOID","REFERENCE"}:height=0;thickness=0
        self.created=SemanticObject(new_id("semantic"),name or f"DMD {kind.title().replace('_',' ')}",stored,deck_id,None,None,tuple(footprint),getattr(next(deck for deck in project.decks if deck.id==deck_id),"base_z",0) or 0,height,thickness,construction,properties=dmd_created_properties())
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
