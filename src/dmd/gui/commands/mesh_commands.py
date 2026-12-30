from copy import deepcopy
from math import cos,isfinite,radians,sin
from PySide6.QtGui import QUndoCommand
from dmd.project.model import Transform3D
from dmd.project.model import new_id

class AcceptObjImportCommand(QUndoCommand):
    def __init__(self,project,source,session,mesh,on_change=None):super().__init__(f"Import OBJ {mesh.name}");self.project=project;self.source=deepcopy(source);self.session=deepcopy(session);self.mesh=deepcopy(mesh);self.changed=on_change or (lambda:None)
    def redo(self):self.project.sources.append(deepcopy(self.source));self.project.imports.append(deepcopy(self.session));self.project.imported_meshes.append(deepcopy(self.mesh));self.changed()
    def undo(self):self.project.imported_meshes[:]=[value for value in self.project.imported_meshes if value.id!=self.mesh.id];self.project.imports[:]=[value for value in self.project.imports if value.id!=self.session.id];self.project.sources[:]=[value for value in self.project.sources if value.id!=self.source.id];self.changed()

class TransformImportedMeshesCommand(QUndoCommand):
    def __init__(self,project,mesh_ids,operation,values,on_change=None,gesture_id=None,orientation="WORLD"):
        super().__init__(f"{operation.title()} {len(tuple(mesh_ids))} Imported Mesh(es)");self.project=project;self.ids=tuple(dict.fromkeys(mesh_ids));self.operation=operation.upper();self.values=tuple(float(v) for v in values);self.changed=on_change or (lambda:None);self.gesture_id=gesture_id;self.orientation=str(orientation).upper();known={value.id:value for value in project.imported_meshes};self.old={value:deepcopy(known[value].transform) for value in self.ids};self.new={value:self._apply(self.old[value]) for value in self.ids}
    def _apply(self,t):
        return self.transformed(t,self.operation,self.values,self.orientation)
    @classmethod
    def transformed(cls,t,operation,values,orientation="WORLD"):
        if not all(isfinite(float(value)) for value in values):raise ValueError("MESH_TRANSFORM_NONFINITE")
        if operation=="MOVE":
            delta=cls._local_vector(values,t.rotation) if orientation=="LOCAL" else values
            return Transform3D(tuple(t.position[i]+delta[i] for i in range(3)),t.rotation,t.scale)
        if operation=="ROTATE":
            from math import atan2,asin,degrees
            def matrix(rotation):
                columns=[cls._local_vector(tuple(1 if i==j else 0 for i in range(3)),rotation) for j in range(3)]
                return tuple(tuple(columns[j][i] for j in range(3)) for i in range(3))
            a,b=(matrix(t.rotation),matrix(values)) if orientation=="LOCAL" else (matrix(values),matrix(t.rotation))
            m=tuple(tuple(sum(a[i][k]*b[k][j] for k in range(3)) for j in range(3)) for i in range(3));ry=asin(max(-1,min(1,-m[2][0])))
            rx,rz=(atan2(m[2][1],m[2][2]),atan2(m[1][0],m[0][0])) if abs(cos(ry))>1e-8 else (0,atan2(-m[0][1],m[1][1]))
            return Transform3D(t.position,tuple(degrees(v) for v in (rx,ry,rz)),t.scale)
        if operation=="SCALE":
            if min(values)<=0:raise ValueError("MESH_SCALE_MUST_BE_POSITIVE")
            if orientation=="WORLD" and max(values)-min(values)>1e-9 and any(abs(v)>1e-9 for v in t.rotation):raise ValueError("World axis scale of a rotated mesh may shear it; use Local scale")
            return Transform3D(t.position,t.rotation,tuple(t.scale[i]*values[i] for i in range(3)))
        raise ValueError("MESH_TRANSFORM_UNSUPPORTED")
    @staticmethod
    def _local_vector(value,rotation):
        x,y,z=value;rx,ry,rz=(radians(v) for v in rotation);y,z=y*cos(rx)-z*sin(rx),y*sin(rx)+z*cos(rx);x,z=x*cos(ry)+z*sin(ry),-x*sin(ry)+z*cos(ry);return (x*cos(rz)-y*sin(rz),x*sin(rz)+y*cos(rz),z)
    def _set(self,values):
        known={value.id:value for value in self.project.imported_meshes}
        for key,value in values.items():known[key].transform=deepcopy(value)
        self.changed()
    def redo(self):self._set(self.new)
    def undo(self):self._set(self.old)

class SetImportedMeshTransformCommand(QUndoCommand):
    """Commit one absolute placement edit without touching import metadata."""
    def __init__(self,project,mesh_id,transform,on_change=None,text="Set Imported Mesh Transform"):
        super().__init__(text);self.project=project;self.mesh_id=mesh_id;self.changed=on_change or (lambda:None);mesh=next(value for value in project.imported_meshes if value.id==mesh_id);self.old=deepcopy(mesh.transform);self.new=deepcopy(transform)
        values=(*self.new.position,*self.new.rotation,*self.new.scale)
        if not all(isfinite(float(value)) for value in values):raise ValueError("MESH_TRANSFORM_NONFINITE")
        if any(float(value)<=0 for value in self.new.scale):raise ValueError("MESH_SCALE_MUST_BE_POSITIVE")
    def _set(self,value):
        next(mesh for mesh in self.project.imported_meshes if mesh.id==self.mesh_id).transform=deepcopy(value);self.changed()
    def redo(self):self._set(self.new)
    def undo(self):self._set(self.old)

class SetImportedMeshVisibilityCommand(QUndoCommand):
    def __init__(self,project,mesh_ids,visible,on_change=None):super().__init__("Show Imported Mesh" if visible else "Hide Imported Mesh");self.project=project;self.ids=tuple(mesh_ids);self.visible=bool(visible);self.changed=on_change or (lambda:None);self.old={value.id:value.visible for value in project.imported_meshes if value.id in self.ids}
    def _set(self,value):
        for mesh in self.project.imported_meshes:
            if mesh.id in self.ids:mesh.visible=value if isinstance(value,bool) else value[mesh.id]
        self.changed()
    def redo(self):self._set(self.visible)
    def undo(self):self._set(self.old)

class AssignImportedMeshMaterialCommand(QUndoCommand):
    """Assign one authoritative editor material to complete imported meshes."""
    def __init__(self,project,mesh_ids,material,on_change=None):
        self.project=project;self.ids=tuple(dict.fromkeys(mesh_ids));self.material=str(material).strip();self.changed=on_change or (lambda:None);known={value.id:value for value in project.imported_meshes};self.old={value:known[value].material_override for value in self.ids};super().__init__(f"Assign Material to {len(self.ids)} Imported Mesh(es)")
    def _set(self,values):
        known={value.id:value for value in self.project.imported_meshes}
        for mesh_id in self.ids:known[mesh_id].material_override=values[mesh_id] if isinstance(values,dict) else values
        self.changed()
    def redo(self):self._set(self.material)
    def undo(self):self._set(self.old)

class DeleteImportedMeshesCommand(QUndoCommand):
    def __init__(self,project,mesh_ids,on_change=None):super().__init__("Delete Imported Mesh");self.project=project;ids=set(mesh_ids);self.old=[(index,deepcopy(value)) for index,value in enumerate(project.imported_meshes) if value.id in ids];self.changed=on_change or (lambda:None)
    def redo(self):
        ids={value.id for _,value in self.old};self.project.imported_meshes[:]=[value for value in self.project.imported_meshes if value.id not in ids];self.changed()
    def undo(self):
        for index,value in self.old:self.project.imported_meshes.insert(min(index,len(self.project.imported_meshes)),deepcopy(value))
        self.changed()

class DuplicateImportedMeshCommand(QUndoCommand):
    def __init__(self,project,mesh_id,offset=(0,0,0),on_change=None):
        source=next(value for value in project.imported_meshes if value.id==mesh_id);self.project=project;self.created=deepcopy(source);self.created.id=new_id("mesh");self.created.name=source.name+" Copy";t=source.transform;self.created.transform=Transform3D(tuple(t.position[i]+float(offset[i]) for i in range(3)),t.rotation,t.scale);self.changed=on_change or (lambda:None);super().__init__("Duplicate Imported Mesh")
    def redo(self):
        if not any(value.id==self.created.id for value in self.project.imported_meshes):self.project.imported_meshes.append(deepcopy(self.created))
        self.changed()
    def undo(self):self.project.imported_meshes[:]=[value for value in self.project.imported_meshes if value.id!=self.created.id];self.changed()
