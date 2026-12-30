from math import sqrt
from PySide6.QtCore import QEvent,Qt,QPointF
from PySide6.QtGui import QPen,QColor
from .edit_connection import LocalEditor
from dmd.project.physical_editing import PlaneSolidService
from dmd.project.generative_preview import PreviewWireframe


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


class SpatialEditor(LocalEditor):
    design=False

    @staticmethod
    def fingerprint(project):
        from copy import copy
        from dmd.project.xyz import revision
        snapshot=copy(project)
        snapshot.editor_state=dict(project.editor_state)
        snapshot.editor_state.pop('spatial_camera_3d_v1',None)
        return revision(snapshot)

    def __init__(self,w,ids):
        super().__init__(w,ids)
        self.view=w.workspace.views['3D']
        self.wires=()

    def start(self):
        self.view.connection_editor=self
        self.view.installEventFilter(self)
        self.w.selection.changed.connect(self.selection_changed)
        self.w.grid.changed.connect(self.grid_changed)
        self.w.document.content_changed.connect(self.stale)
        self.w.document.project_changed.connect(self.reject)
        self.load(self.initial[2])

    def cleanup(self,*_):
        self.stale()
        self.view.connection_editor=None
        self.view.removeEventFilter(self)
        self.w.selection.changed.disconnect(self.selection_changed)
        self.w.grid.changed.disconnect(self.grid_changed)
        self.w.document.content_changed.disconnect(self.stale)
        self.w.document.project_changed.disconnect(self.reject)

    def refresh_overlay(self):
        self.view.update()

    def focus_preview(self):
        if self.sender() is not None and self.sender().inherits('QPushButton'):
            self.frame_target()

    def preview(self,*_):
        super().preview()
        if not self.token:return
        _,e,q,_,keys=self.token
        if not self.origin.semantic_world.get(e.corridor).generated_object_ids:
            self.stale()
            self.status.setText('Extrude first or use Design.')
            return
        service=PlaneSolidService()
        wires=[]
        for obj in q.physical_world.objects:
            if obj.semantic_object_id in keys:
                for brush in obj.brushes:
                    m=service.analyze(brush).metrics
                    wires.append(PreviewWireframe(obj.id,m.vertices,m.edges))
        self.wires=tuple(wires)

    def controls(self):
        if not self.op.count():return
        c=self.origin.semantic_world.get(self.cid)
        if not c.generated_object_ids:return
        e=self.spec()
        if e.operation=='Height' and self.frame:
            yield (*self.frame.at(self.frame.length/2,self.frame.width/2),c.base_z+e.amount),(0,0,1),self.amount,'Height'
            return
        handle=self.handle()
        if not handle:return
        pt,axis=handle
        if e.operation=='Opening':
            z=c.base_z+e.opening_height/2
            yield (*pt,z),(*axis,0),self.offset,'Slide'
            yield (*(x+t*e.amount/2 for x,t in zip(pt,axis)),z),(*(2*t for t in axis),0),self.amount,'Width'
            yield (*pt,c.base_z+e.opening_height),(0,0,1),self.height_field,'Height'
        else:
            yield (*pt,c.base_z+c.height/2),(*axis,0),self.amount,e.operation

    def paint_spatial(self,painter):
        painter.save()
        project=self.view._project
        if self.token:
            painter.setPen(QPen(QColor('#fb75cf'),1))
            for wire in self.wires:
                pts=[project(p) for p in wire.vertices]
                for i,j in wire.edges:
                    if pts[i] is not None and pts[j] is not None:
                        painter.drawLine(pts[i],pts[j])
        for point,axis,field,label in self.controls():
            p=project(point)
            if p is None:continue
            painter.setPen(QPen(QColor('#182532'),2))
            painter.setBrush(QColor('#ffbb52'))
            painter.drawEllipse(p,8,8)
            painter.setPen(QColor('#ffcd83'))
            painter.drawText(p+QPointF(11,-8),f'{label} {field.value()}u')
        painter.restore()

    def coordinate(self,pt,axis,pos):
        # Solve the local parameter on a projected line. Perspective
        # depth changes with displacement, unlike orthographic scale.
        view=self.view
        length=sqrt(dot(axis,axis))
        unit=tuple(x/length for x in axis)
        p=view._project(pt)
        if p is None:return
        ratio=0
        if view.view_mode.name in ('PERSPECTIVE','FREE'):
            camera=view.camera
            depth=dot(tuple(x-y for x,y in zip(pt,camera.position)),camera.look_forward)
            if depth<=0:return
            ratio=dot(unit,camera.look_forward)/depth
        step=16 if ratio>=0 else -16
        end=view._project(tuple(x+step*t for x,t in zip(pt,unit)))
        if end is None:return
        delta=end-p
        if delta.manhattanLength()<1:return
        u=QPointF.dotProduct(pos-p,delta)/QPointF.dotProduct(delta,delta)
        denom=1+step*ratio*(1-u)
        if denom>0.001:return length*step*u/denom

    def eventFilter(self,obj,event):
        kind=event.type()
        if kind==QEvent.Type.KeyPress and event.key()==Qt.Key.Key_Escape:
            self.reject()
            return True
        if kind==QEvent.Type.MouseButtonPress and event.button()==Qt.MouseButton.LeftButton:
            for point,axis,field,label in self.controls():
                p=self.view._project(point)
                if p is None or (event.position()-p).manhattanLength()>14:continue
                initial=self.coordinate(point,axis,event.position())
                if initial is None:
                    self.status.setText('Rotate the camera to see this axis or enter a value.')
                    return True
                self.timer.stop()
                self.drag=point,axis,field,field.value(),initial
                return True
        if self.drag and kind==QEvent.Type.MouseMove:
            point,axis,field,value,initial=self.drag
            cur=self.coordinate(point,axis,event.position())
            if cur is not None:
                grid=self.w.grid.value
                centered=self.op.currentText()=='Width' and self.anchor.currentText()=='Center'
                step=2*grid if centered else grid
                base=self.frame.width if centered else 0
                n=base+round((value+cur-initial-base)/step)*step
                if field.value()!=n:
                    drag=self.drag
                    field.setValue(round(n))
                    self.preview()
                    self.drag=drag
            return True
        if self.drag and kind==QEvent.Type.MouseButtonRelease:
            self.preview()
            return True
        return False

    def frame_target(self):
        v=self.view
        if v.view_mode.name in ('PERSPECTIVE','FREE','ORBITAL'):
            v.frame_selection()
            return
        if not self.token:return
        pts=[v._project(x) for wire in self.wires for x in wire.vertices]
        if not pts:return
        xs=[p.x() for p in pts]
        ys=[p.y() for p in pts]
        v.camera.pan_x+=v.width()/2-(max(xs)+min(xs))/2
        v.camera.pan_y+=v.height()/2-(max(ys)+min(ys))/2
        scale=1.2*max((max(xs)-min(xs))/max(1,v.width()),(max(ys)-min(ys))/max(1,v.height()))
        previous=v._ortho_scale()
        v.camera.distance=max(1,v.camera.distance*scale)
        v.camera.pan_x*=v._ortho_scale()/previous
        v.camera.pan_y*=v._ortho_scale()/previous
        v.update()
