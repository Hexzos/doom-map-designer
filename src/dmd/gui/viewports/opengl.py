from dataclasses import dataclass

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor,QPainter,QPen,QBrush
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from dmd.project import AssemblyPreviewService


@dataclass
class CameraState:
    target:tuple[float,float,float]=(0,0,0);distance:float=512;yaw:float=45;pitch:float=-35


class OpenGLViewport(QOpenGLWidget):
    selection_requested=Signal(str,bool)
    def __init__(self,selection_service,parent=None,assembly=False):
        super().__init__(parent);self.selection_service=selection_service;self.camera=CameraState();self.project=None;self.highlighted=();self.assembly=assembly;self.preview_service=AssemblyPreviewService();self.preview_scene=None;self.brush_proposal=None;self.proposal_mode=False;self.visible_decks=None;self.setMinimumSize(320,240);selection_service.changed.connect(self._selection_changed)
    def set_project(self,project):self.project=project;self.regenerate_preview();self.update()
    def regenerate_preview(self):
        self.preview_scene=self.preview_service.build(self.project,self.visible_decks) if self.assembly and self.project is not None else None
    def isolate_deck(self,deck_id=None):self.visible_decks=None if deck_id is None else {deck_id};self.regenerate_preview();self.update()
    def set_deck_visible(self,deck_id,visible):
        if self.project is None:return
        if self.visible_decks is None:self.visible_decks={deck.id for deck in self.project.decks}
        self.visible_decks.add(deck_id) if visible else self.visible_decks.discard(deck_id);self.regenerate_preview();self.update()
    def initializeGL(self):pass
    def resizeGL(self,width,height):self.viewport_size=(width,height)
    def paintGL(self):
        painter=QPainter(self);painter.fillRect(self.rect(),QColor("#181b1f"));painter.setPen(QColor("#90a4ae"))
        if not self.assembly:
            count=0 if self.project is None else len(self.project.physical_world.objects);painter.drawText(20,30,f"Physical World — {count} objects")
        elif self.proposal_mode and self.brush_proposal is not None:
            painter.drawText(20,24,f"Brush Proposal · {self.brush_proposal.proposed_brush_count} brushes · Physical World unchanged")
            for index,unit in enumerate(self.brush_proposal.units):
                painter.setPen(QColor("#ef5350") if unit.state.value=="BLOCKED" else QColor("#ffca28") if unit.state.value=="WARNING" else QColor("#66bb6a"));painter.drawText(30,52+index*22,f"{unit.state.value} · {unit.semantic_object_id} · {unit.brush_count} brushes · {unit.rebuild_unit_id}")
            for index,value in enumerate(self.brush_proposal.preserved_physical_ids):painter.setPen(QColor("#90a4ae"));painter.drawText(460,52+index*18,f"PRESERVED · {value}")
        elif self.preview_scene is None:painter.drawText(20,30,"Assembly Preview — no project")
        else:
            scene=self.preview_scene;painter.drawText(20,24,f"Derived Assembly Preview · {len(scene.deck_ids)} Decks · {scene.ready_count} Ready · {scene.blocked_count} Blocked")
            for index,volume in enumerate(scene.volumes):
                x1,y1,z1,x2,y2,z2=volume.bounds;scale=.12;offset_x=40+(x1-y1)*scale;offset_y=80+(x1+y1)*scale*.35-z2*.18;width=max(8,(x2-x1)*scale);height=max(6,(y2-y1)*scale*.5+(z2-z1)*.12);color=QColor("#42a5f5" if volume.representation=="HOLLOW_SHELL" else "#9e9e9e" if volume.representation=="SOLID_VOLUME" else "#ef5350");color.setAlpha(70 if volume.representation=="HOLLOW_SHELL" else 150);painter.setBrush(QBrush(color));painter.setPen(QPen(QColor("#ffca28") if volume.object_id in self.highlighted else color.lighter(),3 if volume.object_id in self.highlighted else 1));painter.drawRect(int(offset_x),int(offset_y),int(width),int(height));painter.setPen(QColor("#cfd8dc"));painter.drawText(int(offset_x),int(offset_y)-3,f"{volume.name} · {volume.deck_id} · {volume.representation}")
        painter.end()
    def pick(self,object_id,additive=False):self.selection_requested.emit(object_id,additive)
    def set_brush_proposal(self,proposal):self.brush_proposal=proposal;self.update()
    def _selection_changed(self,ids):self.highlighted=tuple(ids);self.update()
    def navigate(self,*,yaw_delta=0,pitch_delta=0,distance_delta=0):
        self.camera.yaw+=yaw_delta;self.camera.pitch+=pitch_delta;self.camera.distance=max(1,self.camera.distance+distance_delta);self.update()
    def frame_project(self):self.camera=CameraState();self.update()
    def frame_selection(self):self.update()
