from enum import Enum
from math import atan2,cos,radians,sin

from PySide6.QtCore import QPointF,QRectF,Qt,QTimer,Signal
from PySide6.QtGui import QBrush,QColor,QPainter,QPen,QPolygonF
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QMenu,QToolTip

from dmd.project import AssemblyPreviewService,CommitScope,PhysicalCommitService,PlaneSolidService
from dmd.gui.viewports.spatial_navigation import CAMERA_TICK_MS,CameraState,ORTHOGRAPHIC_VIEWS,SpatialNavigationService,SpatialView
from dmd.gui.viewports.first_person_noclip import project_point


class LabelMode(str,Enum):OFF="OFF";SELECTED_ONLY="SELECTED_ONLY";ALL="ALL"


class OpenGLViewport(QOpenGLWidget):
    """Spatial preview whose polygons come from authoritative brush planes."""
    selection_requested=Signal(str,bool)
    delete_requested=Signal()
    def __init__(self,selection_service,parent=None,assembly=False,grid=None):
        super().__init__(parent);self.selection_service=selection_service;self.navigation=SpatialNavigationService();self.project=None;self.highlighted=();self.assembly=assembly;self.preview_service=AssemblyPreviewService();self.preview_scene=None;self.brush_proposal=None;self.proposal_mode=False;self.visible_decks=None;self.selection_mode="SOURCE" if assembly else "OBJECT";self.label_mode=LabelMode.SELECTED_ONLY;self.show_uuids=False;self._drag=None;self._pick_signature=None;self._pick_index=0;self.navigation_timer=QTimer(self);self.navigation_timer.setInterval(CAMERA_TICK_MS);self.navigation_timer.timeout.connect(self._navigation_tick);self.setFocusPolicy(Qt.FocusPolicy.StrongFocus);self.setMouseTracking(True);self.setMinimumSize(320,240);selection_service.changed.connect(self._selection_changed)
        self.grid=grid;self.free_zoom=1.0
    @property
    def camera(self):return self.navigation.state
    @property
    def view_mode(self):return self.navigation.mode
    def set_project(self,project,regenerate_proposal=True):
        changed=self.project is not project;self.project=project
        if changed:self.navigation.free.framed=False
        self.regenerate_preview(regenerate_proposal);self._ensure_free_framed();self.update()
    def regenerate_preview(self,regenerate_proposal=True):
        self.preview_scene=self.preview_service.build(self.project,self.visible_decks) if self.assembly and self.project is not None else None
        if self.assembly and self.project is not None and regenerate_proposal:
            try:self.brush_proposal=PhysicalCommitService().propose(self.project,[o.id for o in self.project.semantic_world.objects],CommitScope.ALL)
            except (ValueError,RuntimeError):self.brush_proposal=None
        elif self.assembly:self.brush_proposal=None
    def isolate_deck(self,deck_id=None):self.visible_decks=None if deck_id is None else {deck_id};self.regenerate_preview();self.update()
    def set_deck_visible(self,deck_id,visible):
        if self.project is None:return
        if self.visible_decks is None:self.visible_decks={deck.id for deck in self.project.decks}
        self.visible_decks.add(deck_id) if visible else self.visible_decks.discard(deck_id);self.regenerate_preview();self.update()
    def set_label_mode(self,mode):self.label_mode=LabelMode(mode);self.update()
    def set_selection_mode(self,mode):self.selection_mode=str(mode).upper();self._pick_signature=None
    def set_view(self,value):self.navigation.set_mode(value);self._ensure_free_framed();self.update()
    def set_free_fov(self,value):
        value=max(20.0,min(120.0,float(value)));self.navigation.free.state.fov_y=value;self.navigation.states[SpatialView.PERSPECTIVE].fov_y=value;self.update()
    def initializeGL(self):pass
    def resizeGL(self,width,height):self.viewport_size=(width,height)
    def _objects(self):
        if self.project is None:return ()
        if self.assembly and self.brush_proposal:return tuple((u.semantic_object_id,u.physical_object) for u in self.brush_proposal.units if u.physical_object and (self.visible_decks is None or u.deck_id in self.visible_decks))
        return tuple((o.semantic_object_id or o.id,o) for o in self.project.physical_world.objects)
    @staticmethod
    def _vertices(physical):
        result=[]
        for brush in physical.brushes:
            report=PlaneSolidService().analyze(brush)
            if report.metrics:result.append(tuple(report.metrics.vertices))
        return result
    def _scene_bounds(self,selection_only=False):
        selected=set(self.highlighted);vertices=[point for object_id,physical in self._objects() if not selection_only or object_id in selected for brush_vertices in self._vertices(physical) for point in brush_vertices]
        if not vertices:return None
        return tuple(min(point[index] for point in vertices) for index in range(3))+tuple(max(point[index] for point in vertices) for index in range(3))
    def _ensure_free_framed(self):
        if self.view_mode is SpatialView.FREE and not self.navigation.free.framed:self.navigation.free.frame_bounds(self._scene_bounds())
    def _project(self,p):
        x,y,z=p;view=self.view_mode
        if view in {SpatialView.FREE,SpatialView.PERSPECTIVE}:
            projected=project_point(p,self.camera,self.width(),self.height());return QPointF(projected[0],projected[1]) if projected else None
        if view is SpatialView.TOP:a,b=x,-y
        elif view is SpatialView.BOTTOM:a,b=x,y
        elif view is SpatialView.FRONT:a,b=x,-z
        elif view is SpatialView.BACK:a,b=-x,-z
        elif view is SpatialView.LEFT:a,b=y,-z
        elif view is SpatialView.RIGHT:a,b=-y,-z
        else:yaw=radians(self.camera.yaw);pitch=radians(self.camera.pitch);a=x*cos(yaw)-y*sin(yaw);depth=x*sin(yaw)+y*cos(yaw);b=-(z*cos(pitch)-depth*sin(pitch))
        scale=max(.03,min(4,420/self.camera.distance));return QPointF(self.width()/2+self.camera.pan_x+(a-self.camera.target[0])*scale,self.height()/2+self.camera.pan_y+(b-self.camera.target[1])*scale)
    def paintGL(self):
        painter=QPainter(self);painter.fillRect(self.rect(),QColor("#181b1f"));painter.setRenderHint(QPainter.RenderHint.Antialiasing);self._draw_world_grid(painter);items=self._objects();self._screen_items=[]
        if self.view_mode in {SpatialView.FRONT,SpatialView.BACK,SpatialView.LEFT,SpatialView.RIGHT}:
            origin=self._project((0,0,0))
            if origin is not None:painter.setPen(QPen(QColor("#546e7a"),1,Qt.PenStyle.DashLine));painter.drawLine(0,int(origin.y()),self.width(),int(origin.y()));painter.drawText(6,int(origin.y())-3,"Z = 0")
        painter.setPen(QColor("#90a4ae"));painter.drawText(16,22,f"{self.view_mode.value} · {'Extrusion Preview' if self.assembly else 'Brushes'} · {sum(len(p.brushes) for _,p in items)} brushes")
        for object_id,physical in items:
            selected=object_id in self.highlighted;construction=physical.properties.get("construction");color=QColor("#ffca28" if selected else "#8d6e63" if construction=="SOLID" else "#42a5f5" if self.assembly else "#b0bec5");fill=QColor(color);fill.setAlpha(95 if construction=="SOLID" else 18);painter.setBrush(QBrush(fill));painter.setPen(QPen(color,3 if selected else 1));points=[]
            for vertices in self._vertices(physical):
                projected=[self._project(v) for v in vertices]
                if self.view_mode in {SpatialView.FREE,SpatialView.PERSPECTIVE} and any(value is None for value in projected):continue
                projected=[value for value in projected if value is not None];points.extend(projected)
                if projected:
                    center=QPointF(sum(p.x() for p in projected)/len(projected),sum(p.y() for p in projected)/len(projected));painter.drawPolygon(QPolygonF(sorted(projected,key=lambda p:atan2(p.y()-center.y(),p.x()-center.x()))))
            if points:
                left,right=min(p.x() for p in points),max(p.x() for p in points);top,bottom=min(p.y() for p in points),max(p.y() for p in points);semantic=next((o for o in self.project.semantic_world.objects if o.id==object_id),None)
                if semantic:
                    zs=[vertex[2] for vertices in self._vertices(physical) for vertex in vertices];physical_range=f"{min(zs):g}..{max(zs):g}" if zs else "—";metadata=f"{physical.name}\n{semantic.kind} · {semantic.deck_id}\nBase Z {semantic.base_z:g} · Offset {semantic.properties.get('z_offset',0):g} · Top Z {semantic.base_z+semantic.height:g}\nPhysical Z {physical_range}"
                else:metadata=physical.name
                self._screen_items.append((QRectF(left,top,right-left,bottom-top),object_id,metadata))
                if self.label_mode is not LabelMode.OFF and (self.label_mode is LabelMode.ALL or selected):painter.drawText(left,top-4,physical.name+(f" · {object_id}" if self.show_uuids else ""))
        painter.end()
    def _draw_world_grid(self,painter):
        if self.grid is None or not self.grid.visible:return
        step=float(self.grid.value)
        if self.view_mode not in {SpatialView.FREE,SpatialView.PERSPECTIVE}:
            scale=max(.03,min(4,420/self.camera.distance));pixel_step=step*scale
            if pixel_step<=0:return
            origin=self._project((0,0,0));lines=[]
            x=origin.x()%pixel_step
            while x<=self.width():lines.append((QPointF(x,0),QPointF(x,self.height())));x+=pixel_step
            y=origin.y()%pixel_step
            while y<=self.height():lines.append((QPointF(0,y),QPointF(self.width(),y)));y+=pixel_step
            painter.setPen(QPen(QColor("#30363c"),1));
            for start,end in lines:painter.drawLine(start,end)
            return
        tx,ty,tz=self.camera.target;cx,cy,cz=round(tx/step),round(ty/step),round(tz/step);scale=max(.03,min(4,420/self.camera.distance));radius=max(32,int(max(self.width(),self.height())/(max(scale*step,1e-9)))+4);segments=[]
        for offset in range(-radius,radius+1):
            if self.view_mode in {SpatialView.FRONT,SpatialView.BACK}:segments.extend(((((cx-radius)*step,0,(cz+offset)*step),((cx+radius)*step,0,(cz+offset)*step)),(((cx+offset)*step,0,(cz-radius)*step),((cx+offset)*step,0,(cz+radius)*step))))
            elif self.view_mode in {SpatialView.LEFT,SpatialView.RIGHT}:segments.extend((((0,(cy-radius)*step,(cz+offset)*step),(0,(cy+radius)*step,(cz+offset)*step)),((0,(cy+offset)*step,(cz-radius)*step),(0,(cy+offset)*step,(cz+radius)*step))))
            else:segments.extend(((((cx-radius)*step,(cy+offset)*step,0),((cx+radius)*step,(cy+offset)*step,0)),(((cx+offset)*step,(cy-radius)*step,0),((cx+offset)*step,(cy+radius)*step,0))))
        painter.setPen(QPen(QColor("#30363c"),1))
        for start,end in segments:
            a,b=self._project(start),self._project(end)
            if a is not None and b is not None:painter.drawLine(a,b)
    def mousePressEvent(self,event):
        self.setFocus()
        if event.button()==Qt.MouseButton.LeftButton:
            candidates=[object_id for rect,object_id,_text in reversed(getattr(self,"_screen_items",())) if rect.contains(event.position())];shift=bool(event.modifiers()&Qt.KeyboardModifier.ShiftModifier)
            if candidates:self.selection_service.select(candidates[0],toggle=shift)
            elif not shift:self.selection_service.clear()
            event.accept();return
        self._drag=(event.position(),event.button());super().mousePressEvent(event)
    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            candidates=tuple(object_id for rect,object_id,_text in reversed(getattr(self,"_screen_items",())) if rect.contains(event.position()));signature=(round(event.position().x()/4),round(event.position().y()/4),candidates)
            if candidates:self._pick_index=(self._pick_index+1)%len(candidates) if signature==self._pick_signature else min(1,len(candidates)-1);self._pick_signature=signature;self.selection_service.select(candidates[self._pick_index],toggle=bool(event.modifiers()&Qt.KeyboardModifier.ShiftModifier));event.accept();return
        super().mouseDoubleClickEvent(event)
    def mouseMoveEvent(self,event):
        if self._drag:
            old,button=self._drag;delta=event.position()-old;self._drag=(event.position(),button)
            if button==Qt.MouseButton.MiddleButton and self.view_mode is SpatialView.FREE:self.navigation.look(delta.x()*.35,-delta.y()*.35)
            elif button==Qt.MouseButton.MiddleButton and self.view_mode is not SpatialView.FREE:self.camera.pan_x+=delta.x();self.camera.pan_y+=delta.y()
            self.update()
        elif hasattr(self,"_screen_items"):
            text=next((text for rect,_object_id,text in reversed(self._screen_items) if rect.contains(event.position())),"")
            if text:QToolTip.showText(event.globalPosition().toPoint(),text,self)
            else:QToolTip.hideText()
        super().mouseMoveEvent(event)
    def mouseReleaseEvent(self,event):self._drag=None;super().mouseReleaseEvent(event)
    def contextMenuEvent(self,event):
        menu=QMenu(self);delete=menu.addAction("Delete Selected Source" if self.assembly else "Delete Physical Selection");action=menu.exec(event.globalPos())
        if action is delete:self.delete_requested.emit()
    def wheelEvent(self,event):
        if self.view_mode is SpatialView.FREE:self.navigation.move("forward" if event.angleDelta().y()>0 else "backward",.12);self.update()
        else:self.camera.distance=max(32,self.camera.distance*(.88 if event.angleDelta().y()>0 else 1.14))
        self.update();event.accept()
    def keyPressEvent(self,event):
        if event.isAutoRepeat():event.accept();return
        if self.view_mode is SpatialView.PERSPECTIVE and event.modifiers()&Qt.KeyboardModifier.AltModifier and event.key() in {Qt.Key.Key_Left,Qt.Key.Key_Right}:
            self.navigation.rotate_perspective_quarter(1 if event.key()==Qt.Key.Key_Right else -1);self.update();event.accept();return
        if event.key() in {Qt.Key.Key_Delete,Qt.Key.Key_Backspace}:self.delete_requested.emit();event.accept();return
        direction=SpatialNavigationService.direction_for_key(event.key(),event.modifiers())
        if direction and self.navigation.press(direction,SpatialNavigationService.speed_multiplier(event.modifiers())):self.navigation_timer.start();self.update();event.accept();return
        super().keyPressEvent(event)
    def keyReleaseEvent(self,event):
        if event.isAutoRepeat():event.accept();return
        direction=SpatialNavigationService.direction_for_key(event.key(),event.modifiers())
        if direction:self.navigation.release(direction);event.accept();return
        super().keyReleaseEvent(event)
    def focusOutEvent(self,event):self.navigation.clear_input();self.navigation_timer.stop();super().focusOutEvent(event)
    def _navigation_tick(self):
        if self.navigation.tick():self.update()
        if not self.navigation.held:self.navigation_timer.stop()
    def pick(self,object_id,additive=False):self.selection_requested.emit(object_id,additive)
    def set_brush_proposal(self,proposal):self.brush_proposal=proposal;self.update()
    def _selection_changed(self,ids):self.highlighted=tuple(ids);self.update()
    def navigate(self,*,yaw_delta=0,pitch_delta=0,distance_delta=0):
        if self.view_mode is SpatialView.FREE:self.navigation.look(yaw_delta,pitch_delta)
        else:self.camera.yaw+=yaw_delta;self.camera.pitch+=pitch_delta;self.camera.distance=max(1,self.camera.distance+distance_delta)
        self.update()
    def reset_camera(self):self.navigation.reset_current();self.frame_project()
    def reset_all_views(self):self.navigation.reset_all();self.frame_project()
    def frame_project(self):
        if self.view_mode is SpatialView.FREE:self.navigation.free.frame_bounds(self._scene_bounds())
        else:self.camera.target=(0,0,64);self.camera.pan_x=0;self.camera.pan_y=0;self.camera.distance=768
        self.update()
    def frame_selection(self):
        if self.view_mode is SpatialView.FREE:self.navigation.free.frame_bounds(self._scene_bounds(True))
        self.update()
