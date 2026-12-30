"""Undoable transactional commands for direct Physical World editing."""

from copy import deepcopy
from math import isfinite
from PySide6.QtGui import QUndoCommand

from dmd.project.model import new_id
from dmd.project.physical_editing import PhysicalEditingService,PlaneSolidService,create_manual_block
from dmd.project.physical_operations import PhysicalOperationsService
from dmd.project.physical_authoring import AuthoringStatus,BrushAuthoringProposal,BrushAuthoringService,PhysicalCSGService,TECHNICAL_KEY
from dmd.core.decomposition import decompose_to_convex
from dmd.core.footprint import Footprint2D,Point2D
from dmd.core.geometry import Brush,profile_prism as _profile_prism
from dmd.project.editable_geometry import EditableGeometryService
from dmd.project.model import PhysicalObject,SemanticObject


class _BrushCommand(QUndoCommand):
    def __init__(self,project,text,on_change=None):super().__init__(text);self.project=project;self.on_change=on_change or (lambda:None)
    def changed(self):self.on_change()

class AssignSemanticToPhysicalCommand(_BrushCommand):
    """Explicitly gives manual physical groups one replaceable semantic owner."""
    VALID=frozenset({"REFERENCE","ROOM","CORRIDOR","SOLID","VOID","NEGATIVE","VERTICAL_CONNECTOR"})
    def __init__(self,project,physical_ids,kind,on_change=None):
        kind=str(kind).upper();ids=tuple(dict.fromkeys(physical_ids))
        if kind not in self.VALID:raise ValueError("UNSUPPORTED_SEMANTIC_TYPE")
        objects=[obj for obj in project.physical_world.objects if obj.id in ids]
        if not objects or len(objects)!=len(ids):raise ValueError("PHYSICAL_SELECTION_EMPTY")
        if any(o.properties.get("room_pair_edit") for o in objects):
            raise ValueError("Undo the room edit before changing its grouping or owner.")
        super().__init__(project,f"Assign {kind.title()} Semantic",on_change);self.old_semantic=deepcopy(project.semantic_world.objects);self.old_physical=deepcopy(project.physical_world.objects);self.kind=kind;self.ids=ids;self.new_semantic=None;self.new_physical=None
    @staticmethod
    def _footprint(obj):
        points=[];solid=PlaneSolidService()
        for brush in obj.brushes:
            report=solid.analyze(brush)
            if report.metrics:points.extend((point[0],point[1]) for point in report.metrics.vertices)
        points=sorted(set(points))
        if len(points)<3:raise ValueError("SEMANTIC_PHYSICAL_FOOTPRINT_INVALID")
        def cross(o,a,b):return (a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0])
        lower=[]
        for point in points:
            while len(lower)>=2 and cross(lower[-2],lower[-1],point)<=0:lower.pop()
            lower.append(point)
        upper=[]
        for point in reversed(points):
            while len(upper)>=2 and cross(upper[-2],upper[-1],point)<=0:upper.pop()
            upper.append(point)
        return tuple(lower[:-1]+upper[:-1])
    def _build(self):
        semantic=deepcopy(self.old_semantic);physical=deepcopy(self.old_physical);counts={}
        for item in semantic:counts[item.kind]=counts.get(item.kind,0)+1
        for obj in (item for item in physical if item.id in self.ids):
            owner=next((item for item in semantic if item.id==obj.semantic_object_id),None)
            if owner is None:
                reports=[PlaneSolidService().analyze(brush).metrics for brush in obj.brushes];reports=[value for value in reports if value]
                if not reports:raise ValueError("SEMANTIC_PHYSICAL_FOOTPRINT_INVALID")
                counts[self.kind]=counts.get(self.kind,0)+1;origin="Drawn" if obj.name.startswith("Drawn ") else "DMD";name=f"{origin} {self.kind.replace('_',' ').title()} {counts[self.kind]}";owner=SemanticObject(new_id("semantic"),name,self.kind,obj.properties.get("deck_id"),footprint=self._footprint(obj),base_z=min(value.bounds[2] for value in reports),height=max(value.bounds[5] for value in reports)-min(value.bounds[2] for value in reports),thickness=16,construction="AUTO",properties={"geometry_closed":True,"semantic_resolved":self.kind!="REFERENCE","geometry_origin":"PHYSICAL_AUTHORING","display_name_origin":"AUTO","automatic_display_name":name,"generated_object_ids":[obj.id]});semantic.append(owner)
            else:
                owner.kind=self.kind;owner.properties["semantic_resolved"]=self.kind!="REFERENCE"
                if owner.properties.get("display_name_origin")!="USER":
                    origin="Drawn" if owner.name.startswith("Drawn ") else "Imported SVG" if owner.name.startswith("Imported SVG ") else "DMD";counts[self.kind]=counts.get(self.kind,0)+1;owner.name=f"{origin} {self.kind.replace('_',' ').title()} {counts[self.kind]}";owner.properties["display_name_origin"]="AUTO";owner.properties["automatic_display_name"]=owner.name
            obj.semantic_object_id=owner.id;obj.properties["semantic_owner"]=owner.id;obj.properties["semantic_kind"]=self.kind;obj.properties["semantic_assignment_origin"]="EXPLICIT_USER";obj.properties["source_semantic_id"]=owner.id;obj.properties["generated_group_id"]=obj.id
            if obj.properties.get("display_name_origin")!="USER" and obj.name.startswith(("Drawn ","DMD ","Manual Brush","Imported SVG ")):obj.name=owner.name;obj.properties["display_name_origin"]="AUTO"
        self.new_semantic=semantic;self.new_physical=physical
    def redo(self):
        if self.new_semantic is None:self._build()
        self.project.semantic_world.objects=deepcopy(self.new_semantic);self.project.physical_world.objects=deepcopy(self.new_physical);self.changed()
    def undo(self):self.project.semantic_world.objects=deepcopy(self.old_semantic);self.project.physical_world.objects=deepcopy(self.old_physical);self.changed()

def _assert_opening_wall_safe(project,obj,brush_id):
    service=PhysicalEditingService();role=service.role(obj,brush_id)
    if (role.startswith("WALL_") or role=="WALL") and obj.id in PhysicalOperationsService().protected_owner_ids(project):raise ValueError("PHYSICAL_OPENING_WALL_PROTECTED")


def spatial_brush_transform_command(project,ids,operation,values,on_change=None,gesture_id=None):
    """One validated plan for 3D Brush preview and commit; constructors do not mutate."""
    ids=tuple(dict.fromkeys(ids));values=tuple(values)
    if operation=="ROTATE":
        active=[index for index,value in enumerate(values) if abs(value)>1e-9]
        if len(active)>1:raise ValueError("PHYSICAL_ROTATION_REQUIRES_ONE_AXIS")
        axis=active[0] if active else 2;values=(values[axis],"XYZ"[axis])
    owners={obj.id for obj in project.physical_world.objects}
    if ids and all(value in owners for value in ids):return TransformPhysicalGroupsCommand(project,ids,operation,values,on_change)
    if any(value in owners for value in ids):raise ValueError("PHYSICAL_MIXED_GROUP_COMPONENT_SELECTION")
    return TransformPhysicalBrushesCommand(project,ids,operation,values,on_change,gesture_id)


class TransformPhysicalBrushesCommand(_BrushCommand):
    COMMAND_ID=0x1440
    def __init__(self,project,brush_ids,operation,values,on_change=None,gesture_id=None):
        ids=tuple(sorted(set(brush_ids)));service=PhysicalEditingService();solid=PlaneSolidService();candidates={};old={};props={}
        if not ids:raise ValueError("PHYSICAL_SELECTION_EMPTY")
        for brush_id in ids:
            obj,index=service.find(project,brush_id)
            service.assert_component_editable(obj,brush_id)
            _assert_opening_wall_safe(project,obj,brush_id)
            old[brush_id]=deepcopy(obj.brushes[index]);props.setdefault(obj.id,deepcopy(obj.properties));brush=old[brush_id]
            if operation=="MOVE":candidate=solid.translated(brush,*values)
            elif operation=="ROTATE":candidate=solid.rotated(brush,values[0],values[1] if len(values)>1 else "Z")
            elif operation=="SCALE":candidate=solid.scaled(brush,*values[:3],values[3] if len(values)>3 else None)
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


class TransformPhysicalGroupsCommand(_BrushCommand):
    """Atomic multi-group transform using one shared world-space pivot."""
    def __init__(self,project,physical_ids,operation,values,on_change=None):
        requested=tuple(dict.fromkeys(physical_ids));known={item.id:item for item in project.physical_world.objects}
        if not requested or any(value not in known for value in requested):raise ValueError("PHYSICAL_GROUP_SELECTION_INVALID")
        selected=set(requested);semantic_to_owner={obj.semantic_object_id:obj.id for obj in project.physical_world.objects if obj.semantic_object_id};pairs=[]
        for opening in project.physical_world.openings:pairs.append({semantic_to_owner.get(opening.get("source_semantic_id")),semantic_to_owner.get(opening.get("target_semantic_id"))}-{None})
        changed=True
        while changed:
            changed=False
            for pair in pairs:
                if pair&selected and not pair<=selected:selected.update(pair);changed=True
        ids=tuple(obj.id for obj in project.physical_world.objects if obj.id in selected);objects=[known[value] for value in ids]
        if any(o.properties.get("room_pair_edit") for o in objects):
            raise ValueError("Undo the room edit before changing this group.")
        if any(obj.properties.get("physical_locked") for obj in objects):raise ValueError("PHYSICAL_GROUP_LOCKED")
        service=PlaneSolidService();reports=[service.analyze(brush) for obj in objects for brush in obj.brushes]
        if any(report.metrics is None for report in reports):raise ValueError("PHYSICAL_GROUP_INVALID")
        vertices=[point for report in reports for point in report.metrics.vertices];pivot=values[3] if operation=="SCALE" and len(values)>3 else ((min(p[0] for p in vertices)+max(p[0] for p in vertices))/2,(min(p[1] for p in vertices)+max(p[1] for p in vertices))/2,(min(p[2] for p in vertices)+max(p[2] for p in vertices))/2);new={}
        for obj in objects:
            values_out=[]
            for brush in obj.brushes:
                if operation=="MOVE":candidate=service.translated(brush,*values)
                elif operation=="ROTATE":candidate=service.rotated(brush,values[0],values[1] if len(values)>1 else "Z",pivot)
                elif operation=="SCALE":candidate=service.scaled(brush,*values[:3],pivot)
                else:raise ValueError(operation)
                values_out.append(candidate)
            new[obj.id]=tuple(values_out)
        self.moved_openings=[]
        if operation=="MOVE":
            owners={o.semantic_object_id for o in objects if o.semantic_object_id}
            for i,opening in enumerate(project.physical_world.openings):
                ends={opening.get("source_semantic_id"),opening.get("target_semantic_id")}
                if not ends.intersection(owners):continue
                if not ends<=owners:
                    raise ValueError("Select the entire connected layout before moving it.")
                old=opening["bounds"]
                moved=[v+values[j%3] for j,v in enumerate(old)]
                self.moved_openings.append((i,deepcopy(old),moved))
        super().__init__(project,f"{operation.title()} {len(ids)} Physical Group(s)",on_change);self.requested_ids=requested;self.ids=ids;self.auto_included_ids=tuple(value for value in ids if value not in requested);self.operation=operation;self.values=tuple(values);self.old={obj.id:(deepcopy(obj.brushes),deepcopy(obj.properties)) for obj in objects};self.new=new;self.pivot=pivot
    def redo(self):
        service=PhysicalEditingService()
        for i,_,bounds in self.moved_openings:
            self.project.physical_world.openings[i]["bounds"]=list(bounds)
        for object_id,brushes in self.new.items():obj=next(item for item in self.project.physical_world.objects if item.id==object_id);obj.brushes=deepcopy(brushes);obj.properties=service.mark_group_transformed(obj,self.operation)
        self.changed()
    def undo(self):
        for i,bounds,_ in self.moved_openings:
            self.project.physical_world.openings[i]["bounds"]=deepcopy(bounds)
        for object_id,(brushes,props) in self.old.items():obj=next(item for item in self.project.physical_world.objects if item.id==object_id);obj.brushes=deepcopy(brushes);obj.properties=deepcopy(props)
        self.changed()


class SetComponentUnlockCommand(_BrushCommand):
    def __init__(self,project,brush_ids,unlocked=True,advanced=False,on_change=None):
        service=PhysicalEditingService();pairs=[]
        for brush_id in tuple(dict.fromkeys(brush_ids)):obj,_=service.find(project,brush_id);pairs.append((obj.id,brush_id))
        if not pairs:raise ValueError("PHYSICAL_SELECTION_EMPTY")
        objects={object_id:next(item for item in project.physical_world.objects if item.id==object_id) for object_id,_ in pairs};super().__init__(project,"Unlock Physical Component" if unlocked else "Lock Physical Component",on_change);self.pairs=pairs;self.unlocked=bool(unlocked);self.advanced=bool(advanced);self.old={key:deepcopy(obj.properties) for key,obj in objects.items()}
    def redo(self):
        for object_id,brush_id in self.pairs:
            obj=next(item for item in self.project.physical_world.objects if item.id==object_id);values=set(obj.properties.get("component_unlocked_ids",()))
            if self.unlocked:values.add(brush_id)
            else:values.discard(brush_id)
            obj.properties["component_unlocked_ids"]=sorted(values);advanced=set(obj.properties.get("advanced_unlocked_ids",()))
            if self.unlocked and self.advanced:advanced.add(brush_id)
            if not self.unlocked:advanced.discard(brush_id)
            obj.properties["advanced_unlocked_ids"]=sorted(advanced)
        self.changed()
    def undo(self):
        for object_id,props in self.old.items():next(item for item in self.project.physical_world.objects if item.id==object_id).properties=deepcopy(props)
        self.changed()


class _ComponentCommand(_BrushCommand):
    COMMAND_IDS={"MOVE_FACE":0x1441,"MOVE_EDGE":0x1442,"MOVE_VERTEX":0x1443}
    def __init__(self,project,brush_id,operation,builder,on_change=None,gesture_id=None):
        service=PhysicalEditingService();obj,index=service.find(project,brush_id)
        service.assert_component_editable(obj,brush_id)
        _assert_opening_wall_safe(project,obj,brush_id)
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

class RadiusPhysicalEdgeCommand(_BrushCommand):
    """Replace one Brush inside its existing owner as one exact transaction."""
    def __init__(self,project,component,radius,segments=4,on_change=None):
        from dmd.gui.selection import ComponentRef
        from dmd.project.corner_radius import BrushCornerRadiusService
        if not isinstance(component,ComponentRef) or component.component_type!="EDGE":raise ValueError("CORNER_RADIUS_EDGE_UNSUPPORTED")
        service=PhysicalEditingService();obj,index=service.find(project,component.brush_id);service.assert_component_editable(obj,component.brush_id);_assert_opening_wall_safe(project,obj,component.brush_id)
        if obj.id!=component.physical_object_id:raise ValueError("CORNER_RADIUS_EDGE_UNSUPPORTED")
        proposal=BrushCornerRadiusService().propose(obj.brushes[index],component.topology_index,radius,segments)
        if not proposal.can_commit:raise ValueError(proposal.diagnostics[0].code)
        super().__init__(project,"Corner Radius",on_change);self.object_id=obj.id;self.brush_id=component.brush_id;self.old_brushes=deepcopy(obj.brushes);self.old_properties=deepcopy(obj.properties);values=list(deepcopy(obj.brushes));values[index]=deepcopy(proposal.brushes[0]);self.new_brushes=tuple(values);self.proposal=proposal
    def redo(self):
        obj=next(item for item in self.project.physical_world.objects if item.id==self.object_id);obj.brushes=deepcopy(self.new_brushes);obj.properties=PhysicalEditingService().mark_modified(obj,"CORNER_RADIUS");obj.properties["corner_radius"]={"brush_id":self.brush_id,**self.proposal.metadata};self.changed()
    def undo(self):
        obj=next(item for item in self.project.physical_world.objects if item.id==self.object_id);obj.brushes=deepcopy(self.old_brushes);obj.properties=deepcopy(self.old_properties);self.changed()


class CreateManualBrushCommand(_BrushCommand):
    def __init__(self,project,name,bounds,on_change=None,physical_id=None):super().__init__(project,"Create Manual Block",on_change);self.created=create_manual_block(name,bounds,physical_id);self.index=len(project.physical_world.objects);PlaneSolidService()._validated(self.created.brushes[0])
    def redo(self):
        if not any(item.id==self.created.id for item in self.project.physical_world.objects):self.project.physical_world.objects.insert(min(self.index,len(self.project.physical_world.objects)),deepcopy(self.created))
        self.changed()
    def undo(self):self.project.physical_world.objects[:]=[item for item in self.project.physical_world.objects if item.id!=self.created.id];self.changed()

class CreateBrushCommand(_BrushCommand):
    def __init__(self,project,start,end,base_z,height,grid=16,material="_emptyname",on_change=None):
        self.proposal=BrushAuthoringService().create(start,end,base_z,height,grid,material)
        if not self.proposal.can_commit:raise ValueError(self.proposal.diagnostics[0].code if self.proposal.diagnostics else "BRUSH_CREATE_REJECTED")
        self.created=BrushAuthoringService().physical_object(self.proposal);self.index=len(project.physical_world.objects);super().__init__(project,"Create Brush",on_change)
    def redo(self):
        if not any(item.id==self.created.id for item in self.project.physical_world.objects):self.project.physical_world.objects.insert(min(self.index,len(self.project.physical_world.objects)),deepcopy(self.created))
        self.changed()
    def undo(self):self.project.physical_world.objects[:]=[item for item in self.project.physical_world.objects if item.id!=self.created.id];self.changed()

class CreateAuthoredPathBrushCommand(_BrushCommand):
    """Commit one closed authored path and its safe physical extrusion atomically."""
    EXTENSION="org.doom-map-designer.brush-authored-paths-v1"
    def __init__(self,project,record,height=128,material="_emptyname",on_change=None,*,hollow_thickness=None):
        record=deepcopy(record);points=tuple(tuple(map(float,point)) for point in record.get("points",()))
        if not record.get("closed") or len(points)<3:raise ValueError("AUTHORED_PATH_MUST_BE_CLOSED")
        plane=record.get("working_plane");height=float(height)
        if not isfinite(height) or height<=0:raise ValueError("EXTRUDE_HEIGHT_INVALID")
        if plane=="XY":profile=[(x,y) for x,y,_z in points];base=sum(p[2] for p in points)/len(points);axis="Z"
        elif plane=="XZ":profile=[(x,z) for x,_y,z in points];base=sum(p[1] for p in points)/len(points);axis="Y"
        elif plane=="YZ":profile=[(y,z) for _x,y,z in points];base=sum(p[0] for p in points)/len(points);axis="X"
        else:raise ValueError("AUTHORED_PATH_WORKING_PLANE_INVALID")
        footprint=Footprint2D(points=[Point2D(*point) for point in profile])
        if hollow_thickness is not None:
            from dmd.project.svg_brush_candidate import SvgBrushCandidate, SvgBrushCandidateService
            t = float(hollow_thickness)
            if plane != "XY" or not 0 < 2*t < height:
                raise ValueError("Use XY and a height greater than twice the thickness.")
            shell = SvgBrushCandidateService().propose(SvgBrushCandidate(
                "", (tuple(profile),), base_z=base, height=height, construction="HOLLOW",
                wall_thickness=t, floor_thickness=t, ceiling_thickness=t, material=material))
            if not shell.can_commit:
                raise ValueError("Check the contour and reduce thickness. " + shell.diagnostics[0].code)
            brushes = shell.brushes
            roles = shell.metadata["brush_roles"]
        else:
            brushes=tuple(_profile_prism([(p.x,p.y) for p in part.normalized_vertices()],base,base+height,material,axis) for part in decompose_to_convex(footprint))
            roles=["EXTRUDED_AUTHORED_PATH"]*len(brushes)
        if not brushes:raise ValueError("EXTRUDE_UNSUPPORTED_COMPLEX_GEOMETRY")
        for brush in brushes:PlaneSolidService()._validated(brush)
        proposal=BrushAuthoringProposal("EXTRUDE_AUTHORED_PATH",AuthoringStatus.ACCEPTED,brushes,(record["id"],),metadata={"source_authored_path_id":record["id"],"working_plane":plane,"extrusion_axis":axis,"extrusion_amount":height,"brush_roles":roles, **({"construction":"HOLLOW","thickness":t} if hollow_thickness is not None else {})})
        self.record=record;self.created=BrushAuthoringService().physical_object(proposal,record.get("name","Authored Shape")+" Brush",provenance="MANUAL_PHYSICAL");self.index=len(project.physical_world.objects);super().__init__(project,"Create Shape and Brush",on_change)
    def redo(self):
        items=self.project.extensions.setdefault(self.EXTENSION,{"version":1,"items":[]}).setdefault("items",[])
        if not any(item.get("id")==self.record["id"] for item in items):items.append(deepcopy(self.record))
        if not any(item.id==self.created.id for item in self.project.physical_world.objects):self.project.physical_world.objects.insert(min(self.index,len(self.project.physical_world.objects)),deepcopy(self.created))
        self.changed()
    def undo(self):
        extension=self.project.extensions.get(self.EXTENSION,{"items":[]});extension["items"]=[item for item in extension.get("items",[]) if item.get("id")!=self.record["id"]];self.project.physical_world.objects[:]=[item for item in self.project.physical_world.objects if item.id!=self.created.id];self.changed()

class ExtrudeSemanticProfileCommand(_BrushCommand):
    """Keep a semantic profile and add idTech4-safe prism Brush geometry."""
    def __init__(self,project,semantic_id,amount,on_change=None,physical_id=None,axis="Z"):
        semantic=project.semantic_world.get(semantic_id);amount=float(amount);axis=str(axis).upper()
        if axis not in {"X","Y","Z"}:raise ValueError("EXTRUDE_AXIS_INVALID")
        if not semantic.properties.get("geometry_closed",True):raise ValueError("EXTRUDE_PROFILE_NOT_CLOSED")
        validation=EditableGeometryService().validate(semantic)
        if not validation.valid:raise ValueError("EXTRUDE_INVALID_PROFILE:"+(validation.diagnostics[0].code if validation.diagnostics else "INVALID_FOOTPRINT"))
        if not isfinite(amount) or abs(amount)<=1e-9:raise ValueError("EXTRUDE_HEIGHT_INVALID")
        footprint=Footprint2D(points=[Point2D(*point) for point in semantic.footprint]);z0,z1=sorted((float(semantic.base_z),float(semantic.base_z)+amount));material=semantic.properties.get("material","_emptyname");brushes=tuple(_profile_prism([(point.x,point.y) for point in part.normalized_vertices()],z0,z1,material,axis) for part in decompose_to_convex(footprint))
        if not brushes:raise ValueError("EXTRUDE_UNSUPPORTED_COMPLEX_GEOMETRY")
        solid=PlaneSolidService()
        for brush in brushes:solid._validated(brush)
        physical_id=physical_id or new_id("physical");properties={"provenance":"MANUAL_PHYSICAL","physical_group_state":"MANUALLY_CREATED","generator":"EXTRUDED_PROFILE","source_semantic_id":semantic.id,"semantic_owner":semantic.id,"deck_id":semantic.deck_id,"base_z":z0,"extrusion_amount":amount,"extrusion_axis":axis,"brush_ids":[f"brush:{physical_id}:{index}" for index in range(len(brushes))],"brush_roles":["EXTRUDED_PROFILE"]*len(brushes),"physical_override":True}
        self.created=PhysicalObject(physical_id,semantic.name+" Extrusion","BRUSH_GROUP",brushes,semantic.id,None,properties);self.index=len(project.physical_world.objects);self.semantic_id=semantic.id;super().__init__(project,"Extrude Semantic Profile",on_change)
    def redo(self):
        if not any(item.id==self.created.id for item in self.project.physical_world.objects):self.project.physical_world.objects.insert(min(self.index,len(self.project.physical_world.objects)),deepcopy(self.created))
        self.changed()
    def undo(self):self.project.physical_world.objects[:]=[item for item in self.project.physical_world.objects if item.id!=self.created.id];self.changed()

class PhysicalProposalCommand(_BrushCommand):
    """One undo transaction for CSG, split, clip, shell, or face extrusion."""
    def __init__(self,project,source_brush_ids,proposal,on_change=None):
        if not proposal.can_commit:raise ValueError(proposal.diagnostics[0].code if proposal.diagnostics else "PHYSICAL_PROPOSAL_REJECTED")
        service=PhysicalEditingService();objects=[]
        for brush_id in tuple(dict.fromkeys(source_brush_ids)):
            obj,_=service.find(project,brush_id)
            if obj not in objects:objects.append(obj)
        if not objects:raise ValueError("PHYSICAL_SELECTION_EMPTY")
        if any(o.properties.get("room_pair_edit") for o in objects):
            raise ValueError("Undo the room edit before changing this group.")
        self.old=deepcopy(project.physical_world.objects);self.source_ids=tuple(obj.id for obj in objects);self.proposal=proposal;self.created=BrushAuthoringService().physical_object(proposal,f"{proposal.operation.title()} Result",provenance="CSG_DERIVED" if proposal.operation!="EXTRUDE_FACE" else "EXTRUDED_FACE");self.index=min(project.physical_world.objects.index(obj) for obj in objects);super().__init__(project,proposal.operation.replace("_"," ").title(),on_change)
    def redo(self):self.project.physical_world.objects[:]=[obj for obj in self.project.physical_world.objects if obj.id not in self.source_ids];self.project.physical_world.objects.insert(min(self.index,len(self.project.physical_world.objects)),deepcopy(self.created));self.changed()
    def undo(self):self.project.physical_world.objects=deepcopy(self.old);self.changed()

class CreatePhysicalProposalCommand(_BrushCommand):
    def __init__(self,project,proposal,name,on_change=None,provenance="TECHNICAL"):
        if not proposal.can_commit:raise ValueError(proposal.diagnostics[0].code if proposal.diagnostics else "PHYSICAL_PROPOSAL_REJECTED")
        super().__init__(project,f"Create {name}",on_change);self.created=BrushAuthoringService().physical_object(proposal,name,provenance=provenance);self.index=len(project.physical_world.objects)
    def redo(self):
        if not any(item.id==self.created.id for item in self.project.physical_world.objects):self.project.physical_world.objects.insert(min(self.index,len(self.project.physical_world.objects)),deepcopy(self.created))
        self.changed()
    def undo(self):self.project.physical_world.objects[:]=[item for item in self.project.physical_world.objects if item.id!=self.created.id];self.changed()

class CSGSubtractCommand(PhysicalProposalCommand):
    def __init__(self,project,target_id,cutter_id,on_change=None):
        service=PhysicalEditingService();target=service.find(project,target_id)[0].brushes[service.find(project,target_id)[1]];cutter=service.find(project,cutter_id)[0].brushes[service.find(project,cutter_id)[1]];super().__init__(project,(target_id,cutter_id),PhysicalCSGService().subtract(target,cutter),on_change)
class CSGIntersectCommand(PhysicalProposalCommand):
    def __init__(self,project,first_id,second_id,on_change=None):
        service=PhysicalEditingService();a=service.find(project,first_id);b=service.find(project,second_id);super().__init__(project,(first_id,second_id),PhysicalCSGService().intersect(a[0].brushes[a[1]],b[0].brushes[b[1]]),on_change)
class CSGMergeCommand(PhysicalProposalCommand):
    def __init__(self,project,first_id,second_id,on_change=None):
        service=PhysicalEditingService();a=service.find(project,first_id);b=service.find(project,second_id);super().__init__(project,(first_id,second_id),PhysicalCSGService().merge(a[0].brushes[a[1]],b[0].brushes[b[1]]),on_change)
class CSGShellCommand(PhysicalProposalCommand):
    def __init__(self,project,brush_id,thickness,on_change=None):
        obj,index=PhysicalEditingService().find(project,brush_id);super().__init__(project,(brush_id,),PhysicalCSGService().shell(obj.brushes[index],thickness),on_change)
class SplitBrushCommand(PhysicalProposalCommand):
    def __init__(self,project,brush_id,axis,coordinate,on_change=None):obj,index=PhysicalEditingService().find(project,brush_id);super().__init__(project,(brush_id,),PhysicalCSGService().split(obj.brushes[index],axis,coordinate),on_change)
class ClipBrushCommand(PhysicalProposalCommand):
    def __init__(self,project,brush_id,axis,coordinate,keep="LOW",on_change=None):obj,index=PhysicalEditingService().find(project,brush_id);super().__init__(project,(brush_id,),PhysicalCSGService().clip(obj.brushes[index],axis,coordinate,keep),on_change)
class ClipPlaneBrushCommand(PhysicalProposalCommand):
    def __init__(self,project,brush_id,clip_plane,keep="KEEP_FRONT",on_change=None):obj,index=PhysicalEditingService().find(project,brush_id);super().__init__(project,(brush_id,),PhysicalCSGService().clip_plane(obj.brushes[index],clip_plane,keep),on_change)
class SplitClipPlaneCommand(PhysicalProposalCommand):
    def __init__(self,project,brush_id,clip_plane,on_change=None):obj,index=PhysicalEditingService().find(project,brush_id);super().__init__(project,(brush_id,),PhysicalCSGService().split_plane(obj.brushes[index],clip_plane),on_change)
class ExtrudeFaceCommand(PhysicalProposalCommand):
    def __init__(self,project,brush_id,face_index,distance,on_change=None,axis=None):
        obj,index=PhysicalEditingService().find(project,brush_id);face=obj.brushes[index].planes[face_index];normal=(face.a,face.b,face.c);dominant="XYZ"[max(range(3),key=lambda value:abs(normal[value]))];axis=str(axis).upper() if axis else dominant
        if axis not in {"X","Y","Z"}:raise ValueError("EXTRUDE_FACE_AXIS_INVALID")
        if axis!=dominant:raise ValueError("EXTRUDE_FACE_AXIS_INCOMPATIBLE")
        super().__init__(project,(brush_id,),PhysicalCSGService().extrude_face(obj.brushes[index],face_index,abs(float(distance))),on_change);self.axis=axis;self.source_ids=();self.index=len(project.physical_world.objects)

class CreateTechnicalEntityCommand(_BrushCommand):
    def __init__(self,project,entity,on_change=None,text="Create Technical Entity"):
        super().__init__(project,text,on_change);self.entity=deepcopy(entity);self.index=len(project.physical_world.extensions.setdefault(TECHNICAL_KEY,[]))
    def redo(self):
        values=self.project.physical_world.extensions.setdefault(TECHNICAL_KEY,[])
        if not any(item.get("id")==self.entity["id"] for item in values):values.insert(min(self.index,len(values)),deepcopy(self.entity))
        self.changed()
    def undo(self):self.project.physical_world.extensions[TECHNICAL_KEY][:]=[item for item in self.project.physical_world.extensions[TECHNICAL_KEY] if item.get("id")!=self.entity["id"]];self.changed()

class TransformTechnicalEntityCommand(_BrushCommand):
    def __init__(self,project,entity_id,origin,on_change=None):
        from dmd.project.technical_authoring import find_technical
        super().__init__(project,"Move Technical Entity",on_change);self.entity_id=entity_id;entity=find_technical(project,entity_id);self.old=tuple(entity["origin"]);self.new=tuple(float(value) for value in origin)
        if len(self.new)!=3 or not all(isfinite(value) for value in self.new):raise ValueError("TECHNICAL_ORIGIN_INVALID")
        if entity.get("locked"):raise ValueError("TECHNICAL_ENTITY_LOCKED")
    def _apply(self,value):
        from dmd.project.technical_authoring import find_technical
        find_technical(self.project,self.entity_id)["origin"]=list(value);self.changed()
    def redo(self):self._apply(self.new)
    def undo(self):self._apply(self.old)

class SetTechnicalPropertiesCommand(_BrushCommand):
    def __init__(self,project,entity_id,changes,on_change=None,text="Edit Technical Entity"):
        from dmd.project.technical_authoring import find_technical,validate_technical
        super().__init__(project,text,on_change);self.entity_id=entity_id;entity=find_technical(project,entity_id);self.old={key:deepcopy(entity.get(key)) for key in changes};self.new=deepcopy(changes);candidate=deepcopy(entity);candidate.update(self.new);diagnostics=validate_technical(candidate)
        if diagnostics:raise ValueError(diagnostics[0])
    def _apply(self,values):
        from dmd.project.technical_authoring import find_technical
        entity=find_technical(self.project,self.entity_id)
        for key,value in values.items():
            if value is None:entity.pop(key,None)
            else:entity[key]=deepcopy(value)
        self.changed()
    def redo(self):self._apply(self.new)
    def undo(self):self._apply(self.old)

class RotateTechnicalEntityCommand(SetTechnicalPropertiesCommand):
    def __init__(self,project,entity_id,degrees_value,on_change=None):
        from dmd.project.technical_authoring import find_technical,rotated_projected_vectors
        entity=find_technical(project,entity_id);kind=entity.get("kind")
        if kind=="PLAYER_SPAWN":changes={"angle":float(entity.get("angle",0))+float(degrees_value)}
        elif kind=="LIGHT" and entity.get("light_type")=="PROJECTED":changes=rotated_projected_vectors(entity,degrees_value)
        else:raise ValueError("TECHNICAL_OPERATION_NOT_SUPPORTED")
        super().__init__(project,entity_id,changes,on_change,"Rotate Technical Entity")

class CreateVisportalTechnicalCommand(_BrushCommand):
    def __init__(self,project,entity,physical,on_change=None):
        if physical.properties.get("technical_owner_id")!=entity.get("id"):raise ValueError("VISPORTAL_INVALID_OWNER")
        super().__init__(project,"Create Visportal",on_change);self.entity=deepcopy(entity);self.physical=deepcopy(physical);self.entity_index=len(project.physical_world.extensions.setdefault(TECHNICAL_KEY,[]));self.physical_index=len(project.physical_world.objects)
    def redo(self):
        values=self.project.physical_world.extensions.setdefault(TECHNICAL_KEY,[])
        if not any(item.get("id")==self.entity["id"] for item in values):values.insert(min(self.entity_index,len(values)),deepcopy(self.entity))
        if not any(item.id==self.physical.id for item in self.project.physical_world.objects):self.project.physical_world.objects.insert(min(self.physical_index,len(self.project.physical_world.objects)),deepcopy(self.physical))
        self.changed()
    def undo(self):
        self.project.physical_world.extensions[TECHNICAL_KEY][:]=[item for item in self.project.physical_world.extensions[TECHNICAL_KEY] if item.get("id")!=self.entity["id"]];self.project.physical_world.objects[:]=[item for item in self.project.physical_world.objects if not (item.id==self.physical.id and item.properties.get("technical_owner_id")==self.entity["id"])];self.changed()

class MoveVisportalTechnicalCommand(_BrushCommand):
    def __init__(self,project,entity_id,origin,on_change=None):
        from dmd.project.technical_authoring import find_technical
        entity=find_technical(project,entity_id);new=tuple(float(value) for value in origin)
        if entity.get("kind")!="VISPORTAL" or len(new)!=3 or not all(isfinite(value) for value in new):raise ValueError("VISPORTAL_INVALID_PLANE")
        owned=set(entity.get("owned_physical_ids",()));objects=tuple(obj for obj in project.physical_world.objects if obj.id in owned and obj.properties.get("technical_owner_id")==entity_id)
        if not owned or {obj.id for obj in objects}!=owned:raise ValueError("VISPORTAL_INVALID_OWNER")
        super().__init__(project,"Move Visportal",on_change);self.entity_id=entity_id;self.old_entity=deepcopy(entity);self.new_entity=deepcopy(entity);delta=tuple(new[i]-entity["origin"][i] for i in range(3));self.new_entity["origin"]=list(new);self.new_entity["bounds"]=[value+delta[index%3] for index,value in enumerate(entity["bounds"])];self.old_objects=tuple(deepcopy(obj) for obj in objects);self.new_objects=tuple(deepcopy(obj) for obj in objects)
        for obj in self.new_objects:obj.brushes=tuple(PlaneSolidService().translated(brush,*delta) for brush in obj.brushes)
        from dmd.project.physical_authoring import PortalSealValidator,VisportalValidator
        bounds=tuple(self.new_entity["bounds"]);seal=PortalSealValidator().validate(project,bounds)
        diagnostics=seal.diagnostics+VisportalValidator()._portal_conflicts(project,bounds,8,entity_id)
        errors=[item.code for item in diagnostics if item.severity=="ERROR"]
        if errors:raise ValueError("; ".join(errors))
        self.diagnostics=diagnostics
        for obj in self.new_objects:obj.properties["portal_seal"]={"LEFT":seal.left,"RIGHT":seal.right,"TOP":seal.top,"BOTTOM":seal.bottom,"overall":seal.overall}
    def _apply(self,entity_value,objects):
        from dmd.project.technical_authoring import find_technical
        entity=find_technical(self.project,self.entity_id);entity.clear();entity.update(deepcopy(entity_value))
        by_id={obj.id:obj for obj in objects}
        for index,obj in enumerate(self.project.physical_world.objects):
            if obj.id in by_id:self.project.physical_world.objects[index]=deepcopy(by_id[obj.id])
        self.changed()
    def redo(self):self._apply(self.new_entity,self.new_objects)
    def undo(self):self._apply(self.old_entity,self.old_objects)

class DeleteVisportalTechnicalCommand(_BrushCommand):
    def __init__(self,project,entity_id,on_change=None):
        from dmd.project.technical_authoring import find_technical
        entity=find_technical(project,entity_id)
        if entity.get("kind")!="VISPORTAL":raise ValueError("VISPORTAL_INVALID_OWNER")
        owned=set(entity.get("owned_physical_ids",()));physical=tuple((index,deepcopy(obj)) for index,obj in enumerate(project.physical_world.objects) if obj.id in owned and obj.properties.get("technical_owner_id")==entity_id)
        if {obj.id for _index,obj in physical}!=owned:raise ValueError("VISPORTAL_INVALID_OWNER")
        super().__init__(project,"Delete Visportal",on_change);self.entity_id=entity_id;self.entity=deepcopy(entity);self.entity_index=project.physical_world.extensions[TECHNICAL_KEY].index(entity);self.physical=physical
    def redo(self):
        self.project.physical_world.extensions[TECHNICAL_KEY][:]=[item for item in self.project.physical_world.extensions[TECHNICAL_KEY] if item.get("id")!=self.entity_id];owned={obj.id for _index,obj in self.physical};self.project.physical_world.objects[:]=[obj for obj in self.project.physical_world.objects if obj.id not in owned];self.changed()
    def undo(self):
        self.project.physical_world.extensions[TECHNICAL_KEY].insert(min(self.entity_index,len(self.project.physical_world.extensions[TECHNICAL_KEY])),deepcopy(self.entity))
        for index,obj in self.physical:self.project.physical_world.objects.insert(min(index,len(self.project.physical_world.objects)),deepcopy(obj))
        self.changed()

class DeleteTechnicalEntitiesCommand(_BrushCommand):
    def __init__(self,project,entity_ids,on_change=None):
        super().__init__(project,"Delete Technical Entities",on_change);ids=set(entity_ids);values=project.physical_world.extensions.setdefault(TECHNICAL_KEY,[]);self.removed=tuple((index,deepcopy(item)) for index,item in enumerate(values) if item.get("id") in ids)
        if not self.removed:raise ValueError("TECHNICAL_ENTITY_NOT_FOUND")
    def redo(self):
        ids={item["id"] for _index,item in self.removed};self.project.physical_world.extensions[TECHNICAL_KEY][:]=[item for item in self.project.physical_world.extensions[TECHNICAL_KEY] if item.get("id") not in ids];self.changed()
    def undo(self):
        values=self.project.physical_world.extensions.setdefault(TECHNICAL_KEY,[])
        for index,item in self.removed:
            if not any(value.get("id")==item["id"] for value in values):values.insert(min(index,len(values)),deepcopy(item))
        self.changed()

class SetLightRadiusCommand(_BrushCommand):
    def __init__(self,project,entity_id,radius,on_change=None):
        from dmd.project.technical_authoring import find_technical
        super().__init__(project,"Set Light Radius",on_change);self.entity_id=entity_id;entity=find_technical(project,entity_id);self.old=tuple(entity.get("light_radius",()));self.new=tuple(float(value) for value in radius)
        if len(self.new)!=3 or min(self.new)<=0 or not all(isfinite(value) for value in self.new):raise ValueError("LIGHT_RADIUS_INVALID")
    def _apply(self,value):
        from dmd.project.technical_authoring import find_technical
        find_technical(self.project,self.entity_id)["light_radius"]=list(value);self.changed()
    def redo(self):self._apply(self.new)
    def undo(self):self._apply(self.old)

class CreateAutoLightSetCommand(_BrushCommand):
    def __init__(self,project,proposal,on_change=None):
        from dmd.project.technical_authoring import AutoLightSetService
        super().__init__(project,"Create Auto Light Set",on_change);self.proposal=proposal;self.entities=AutoLightSetService().entities(project,proposal);self.indices=range(len(project.physical_world.extensions.setdefault(TECHNICAL_KEY,[])),len(project.physical_world.extensions.setdefault(TECHNICAL_KEY,[]))+len(self.entities))
    def redo(self):
        values=self.project.physical_world.extensions.setdefault(TECHNICAL_KEY,[]);existing={item.get("id") for item in values};values.extend(deepcopy(item) for item in self.entities if item["id"] not in existing);self.changed()
    def undo(self):
        ids={item["id"] for item in self.entities};self.project.physical_world.extensions[TECHNICAL_KEY][:]=[item for item in self.project.physical_world.extensions[TECHNICAL_KEY] if item.get("id") not in ids];self.changed()


class DuplicatePhysicalBrushCommand(_BrushCommand):
    def __init__(self,project,brush_id,offset=(16,16,0),on_change=None,physical_id=None):
        service=PhysicalEditingService();source,index=service.find(project,brush_id);brush=PlaneSolidService().translated(source.brushes[index],*offset);physical_id=physical_id or new_id("physical");self.created=deepcopy(source);self.created.id=physical_id;self.created.name=source.name+" Copy";self.created.brushes=(brush,);self.created.semantic_object_id=None;self.created.import_session_id=None;self.created.properties={"provenance":"MANUAL_PHYSICAL","duplicated_from":brush_id,"physical_edit_revision":1,"brush_ids":[f"brush:{physical_id}:0"]};self.index=len(project.physical_world.objects);super().__init__(project,"Duplicate Physical Brush",on_change)
    def redo(self):
        if not any(item.id==self.created.id for item in self.project.physical_world.objects):self.project.physical_world.objects.insert(min(self.index,len(self.project.physical_world.objects)),deepcopy(self.created))
        self.changed()
    def undo(self):self.project.physical_world.objects[:]=[item for item in self.project.physical_world.objects if item.id!=self.created.id];self.changed()


class DeletePhysicalBrushCommand(_BrushCommand):
    def __init__(self,project,brush_id,on_change=None):
        service=PhysicalEditingService();obj,index=service.find(project,brush_id);service.assert_component_editable(obj,brush_id);_assert_opening_wall_safe(project,obj,brush_id);super().__init__(project,"Delete Physical Brush",on_change);self.object_id=obj.id;self.brush_id=brush_id;self.index=index;self.old_brush=deepcopy(obj.brushes[index]);self.old_properties=deepcopy(obj.properties);self.remove_object=len(obj.brushes)==1;self.object=deepcopy(obj);self.object_index=project.physical_world.objects.index(obj);self.override={"semantic_object_id":obj.semantic_object_id,"physical_object_id":obj.id,"state":"MANUALLY_DELETED"} if obj.semantic_object_id else None
    def redo(self):
        obj=next(item for item in self.project.physical_world.objects if item.id==self.object_id)
        if self.remove_object:
            self.project.physical_world.objects.remove(obj)
            if self.override:self.project.physical_world.extensions.setdefault("org.doom-map-designer.physical-overrides-v1",[]).append(deepcopy(self.override))
        else:
            values=list(obj.brushes);del values[self.index];obj.brushes=tuple(values);props=PhysicalEditingService().mark_modified(obj,"DELETE_BRUSH");props["structural_status"]="WARNING";props["leak_risk"]="DELETED_GENERATED_BRUSH";obj.properties=props
        self.changed()
    def undo(self):
        if self.remove_object:
            self.project.physical_world.objects.insert(min(self.object_index,len(self.project.physical_world.objects)),deepcopy(self.object))
            if self.override:self.project.physical_world.extensions["org.doom-map-designer.physical-overrides-v1"][:]=[item for item in self.project.physical_world.extensions["org.doom-map-designer.physical-overrides-v1"] if item!=self.override]
        else:
            obj=next(item for item in self.project.physical_world.objects if item.id==self.object_id);values=list(obj.brushes);values.insert(self.index,deepcopy(self.old_brush));obj.brushes=tuple(values);obj.properties=deepcopy(self.old_properties)
        self.changed()


class DeletePhysicalGroupsCommand(_BrushCommand):
    def __init__(self,project,physical_ids,on_change=None):
        ids=tuple(dict.fromkeys(physical_ids));objects=[next((obj for obj in project.physical_world.objects if obj.id==value),None) for value in ids]
        if not ids or any(obj is None for obj in objects):raise ValueError("PHYSICAL_GROUP_SELECTION_INVALID")
        if any(o.properties.get("room_pair_edit") for o in objects):
            raise ValueError("Undo the room edit before deleting this group.")
        super().__init__(project,f"Delete {len(ids)} Physical Group(s)",on_change);self.ids=ids;self.old=[(project.physical_world.objects.index(obj),deepcopy(obj)) for obj in objects]
    def redo(self):self.project.physical_world.objects[:]=[obj for obj in self.project.physical_world.objects if obj.id not in self.ids];self.changed()
    def undo(self):
        for index,obj in sorted(self.old,key=lambda item:item[0]):self.project.physical_world.objects.insert(min(index,len(self.project.physical_world.objects)),deepcopy(obj))
        self.changed()

class UngroupPhysicalBrushesCommand(_BrushCommand):
    """Split generated brush groups into independently editable physical objects."""
    def __init__(self,project,physical_ids,on_change=None):
        ids=tuple(dict.fromkeys(physical_ids));objects=[next((obj for obj in project.physical_world.objects if obj.id==value),None) for value in ids]
        if not ids or any(obj is None for obj in objects):raise ValueError("PHYSICAL_GROUP_SELECTION_INVALID")
        if any(len(obj.brushes)<2 for obj in objects):raise ValueError("PHYSICAL_GROUP_ALREADY_UNGROUPED")
        if any(o.properties.get("room_pair_edit") for o in objects):
            raise ValueError("Undo the room edit before changing its grouping or owner.")
        super().__init__(project,f"Ungroup {len(ids)} Physical Group(s)",on_change);self.ids=ids;self.old_objects=[(project.physical_world.objects.index(obj),deepcopy(obj)) for obj in objects];self.old_semantic={obj.id:deepcopy(obj.generated_object_ids) for obj in project.semantic_world.objects};self.old_imports={item.id:deepcopy(item.generated_object_ids) for item in project.imports};self.children=[];self.brush_ids=[]
        for _,obj in self.old_objects:
            brush_ids=PhysicalEditingService().brush_ids(obj);roles=list(obj.properties.get("brush_roles",()))
            values=[]
            for index,brush in enumerate(obj.brushes):
                physical_id=new_id("physical");brush_id=brush_ids[index];role=roles[index] if index<len(roles) else "BRUSH";child=deepcopy(obj);child.id=physical_id;child.name=f"{obj.name} · {role}";child.brushes=(deepcopy(brush),);props=deepcopy(obj.properties);props.update({"physical_group_state":"UNGROUPED","internal_edit_locked":False,"brush_ids":[brush_id],"brush_roles":[role],"component_unlocked_ids":[brush_id],"advanced_unlocked_ids":[],"ungrouped_from":obj.id});child.properties=props;values.append(child);self.brush_ids.append(brush_id)
            self.children.append((obj.id,values))
    def redo(self):
        replacements={key:values for key,values in self.children};output=[]
        for obj in self.project.physical_world.objects:output.extend(deepcopy(replacements[obj.id]) if obj.id in replacements else (obj,))
        self.project.physical_world.objects[:]=output
        for semantic in self.project.semantic_world.objects:
            expanded=[]
            for value in semantic.generated_object_ids:expanded.extend(child.id for child in replacements[value]) if value in replacements else expanded.append(value)
            semantic.generated_object_ids=expanded
        for session in self.project.imports:
            expanded=[]
            for value in session.generated_object_ids:expanded.extend(child.id for child in replacements[value]) if value in replacements else expanded.append(value)
            session.generated_object_ids=expanded
        self.changed()
    def undo(self):
        child_ids={child.id for _,values in self.children for child in values};self.project.physical_world.objects[:]=[obj for obj in self.project.physical_world.objects if obj.id not in child_ids]
        for index,obj in sorted(self.old_objects):self.project.physical_world.objects.insert(min(index,len(self.project.physical_world.objects)),deepcopy(obj))
        for semantic in self.project.semantic_world.objects:semantic.generated_object_ids=deepcopy(self.old_semantic[semantic.id])
        for session in self.project.imports:session.generated_object_ids=deepcopy(self.old_imports[session.id])
        self.changed()

class GroupPhysicalObjectsCommand(_BrushCommand):
    """Contextual grouping of independent physical objects without unlocking them."""
    def __init__(self,project,physical_ids,on_change=None):
        ids=tuple(dict.fromkeys(physical_ids));objects=[next((obj for obj in project.physical_world.objects if obj.id==value),None) for value in ids]
        if len(ids)<2 or any(obj is None for obj in objects):raise ValueError("GROUP_REQUIRES_INDEPENDENT_OBJECTS")
        if any(o.properties.get("room_pair_edit") for o in objects):
            raise ValueError("Undo the room edit before changing its grouping or owner.")
        super().__init__(project,"Group Physical Selection",on_change);self.old=deepcopy(project.physical_world.objects);self.ids=ids;self.index=min(project.physical_world.objects.index(obj) for obj in objects);group_id=new_id("physical");brushes=tuple(deepcopy(brush) for obj in objects for brush in obj.brushes);roles=tuple(role for obj in objects for role in obj.properties.get("brush_roles",["BRUSH"]*len(obj.brushes)));self.group=deepcopy(objects[0]);self.group.id=group_id;self.group.name="Physical Group";self.group.brushes=brushes;self.group.semantic_object_id=None;self.group.import_session_id=None;self.group.properties={"provenance":"MANUAL_PHYSICAL","physical_group_state":"MANUAL_GROUP","grouped_from":list(ids),"brush_ids":[f"brush:{group_id}:{i}" for i in range(len(brushes))],"brush_roles":list(roles),"internal_edit_locked":False}
    def redo(self):self.project.physical_world.objects[:]=[obj for obj in self.project.physical_world.objects if obj.id not in self.ids];self.project.physical_world.objects.insert(min(self.index,len(self.project.physical_world.objects)),deepcopy(self.group));self.changed()
    def undo(self):self.project.physical_world.objects[:]=deepcopy(self.old);self.changed()

class CleanupWallJunctionsCommand(_BrushCommand):
    def __init__(self,project,on_change=None):
        self.plan=PhysicalOperationsService().cleanup_wall_junctions(project);super().__init__(project,"Cleanup Wall Junctions",on_change);self.old=deepcopy(project.physical_world.objects);self.new=self._build(project)
    def _build(self,project):
        staged=deepcopy(project.physical_world.objects);remove=set(self.plan.remove_ids);service=PhysicalEditingService()
        for obj in staged:
            ids=service.brush_ids(obj);keep=[index for index,value in enumerate(ids) if value not in remove]
            if len(keep)==len(ids):continue
            obj.brushes=tuple(obj.brushes[index] for index in keep);roles=list(obj.properties.get("brush_roles",()));props=service.mark_modified(obj,"CLEANUP_WALL_JUNCTIONS");props["brush_ids"]=[ids[index] for index in keep];props["brush_roles"]=[roles[index] if index<len(roles) else "WALL" for index in keep];props["component_unlocked_ids"]=[value for value in props.get("component_unlocked_ids",()) if value in props["brush_ids"]];props["advanced_unlocked_ids"]=[value for value in props.get("advanced_unlocked_ids",()) if value in props["brush_ids"]];props["cleanup_provenance"]={"operation":"CONSERVATIVE_WALL_CLEANUP","removed":sorted(remove&set(ids))};obj.properties=props
        return [obj for obj in staged if obj.brushes or obj.kind=="VOID_RESERVATION"]
    def redo(self):self.project.physical_world.objects[:]=deepcopy(self.new);self.changed()
    def undo(self):self.project.physical_world.objects[:]=deepcopy(self.old);self.changed()

class MergePhysicalBrushesCommand(_BrushCommand):
    def __init__(self,project,brush_ids,on_change=None):
        self.plan=PhysicalOperationsService().merge_brushes(project,brush_ids)
        if not self.plan.accepted:raise ValueError(self.plan.record.code)
        super().__init__(project,"Merge Two Physical Walls",on_change);self.old=deepcopy(project.physical_world.objects);self.new=self._build(project)
    def _build(self,project):
        staged=deepcopy(project.physical_world.objects);editing=PhysicalEditingService();obj=next(value for value in staged if value.id==self.plan.owner_id);ids=editing.brush_ids(obj);indices=sorted(ids.index(value) for value in self.plan.brush_ids);first=indices[0];keep=[index for index in range(len(ids)) if index not in indices];brushes=[obj.brushes[index] for index in keep];brushes.insert(first,deepcopy(self.plan.replacement));new_id=f"brush:{obj.id}:merge:{int(obj.properties.get('physical_edit_revision',0))+1}";new_ids=[ids[index] for index in keep];new_ids.insert(first,new_id);roles=list(obj.properties.get("brush_roles",()));new_roles=[roles[index] if index<len(roles) else "WALL" for index in keep];new_roles.insert(first,"WALL_MERGED");obj.brushes=tuple(brushes);props=editing.mark_modified(obj,"MERGE_BRUSHES");props["brush_ids"]=new_ids;props["brush_roles"]=new_roles;props["merge_provenance"]={"sources":list(self.plan.brush_ids),"result":new_id,"method":"SAFE_CONVEX_UNION"};obj.properties=props;return staged
    def redo(self):self.project.physical_world.objects[:]=deepcopy(self.new);self.changed()
    def undo(self):self.project.physical_world.objects[:]=deepcopy(self.old);self.changed()


class SetPhysicalStateCommand(_BrushCommand):
    def __init__(self,project,physical_ids,key,value,on_change=None):
        ids=tuple(sorted(set(physical_ids)));objects=[next(item for item in project.physical_world.objects if item.id==value_id) for value_id in ids];super().__init__(project,f"Set Physical {key}",on_change);self.ids=ids;self.key=key;self.value=bool(value);self.old={item.id:deepcopy(item.properties) for item in objects}
    def redo(self):
        for object_id in self.ids:next(item for item in self.project.physical_world.objects if item.id==object_id).properties[self.key]=self.value
        self.changed()
    def undo(self):
        for object_id,props in self.old.items():next(item for item in self.project.physical_world.objects if item.id==object_id).properties=deepcopy(props)
        self.changed()
