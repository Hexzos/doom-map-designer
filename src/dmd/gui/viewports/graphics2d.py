from enum import Enum
from copy import deepcopy
from math import atan2,degrees,hypot

from PySide6.QtCore import QLineF,QPointF,QRectF,Qt,Signal
from PySide6.QtGui import QColor,QKeySequence,QPainter,QPen,QBrush,QPolygonF,QTransform
from PySide6.QtWidgets import QApplication,QGraphicsEllipseItem,QGraphicsItem,QGraphicsPolygonItem,QGraphicsRectItem,QGraphicsScene,QGraphicsSimpleTextItem,QGraphicsView,QMenu
import shiboken6

from dmd.gui.commands import AddVertexCommand,ChamferCornerCommand,CreateSemanticShapeCommand,DeleteSemanticShapeCommand,DeleteVertexCommand,DeleteVerticesCommand,DuplicateSemanticObjectCommand,MirrorVectorObjectCommand,MoveEdgeCommand,MoveVectorObjectCommand,MoveVertexCommand,MoveVerticesCommand,RadiusCornerCommand,ResizeVectorObjectCommand,RotateVectorObjectCommand,ScaleVectorObjectCommand
from dmd.gui.commands.vector_commands import ReplaceFootprintCommand
from dmd.gui.snapping import AutoSnapService,SnapMode,SnapService
from dmd.gui.transforms import TransformService
from dmd.project import AuthoringReadinessService,EditableGeometryService,display_kind,effective_authoring_locked,object_is_committed
from dmd.gui.picking import CYCLE_POSITION_TOLERANCE_PX,LayeredPickingService,PickEntry
from dmd.gui.drop_router import CallbackDropHandler,DmdDropRouter,MIME_SEMANTIC,MIME_SVG_PRIMITIVE
from dmd.gui.primitives import PrimitiveShape,primitive_footprint
from dmd.core.world_coordinates import DMD_MIN_SCALE,normalize_degrees
from dmd.gui.provisional_draw import DrawPhase,ProvisionalDrawController


class VectorEditMode(str,Enum):OBJECT="OBJECT";NODE="NODE"


class Graphics2DViewport(QGraphicsView):
    _context_menu=None
    coordinates_changed=Signal(float,float,float)
    selection_requested=Signal(tuple)
    interaction_status=Signal(str)
    primitive_dropped=Signal(str,str,int,float,float)
    delete_requested=Signal()
    duplicate_requested=Signal()
    copy_requested=Signal()
    cut_requested=Signal()
    paste_requested=Signal()
    semantic_dropped=Signal(str,str)
    draw_candidate_changed=Signal(bool)
    radius_preview_changed=Signal(bool)

    def __init__(self,grid_service,selection_service,parent=None,snap_service=None):
        self.last_move_observation={};self.last_anchor_observation={};self._gesture_sequence=0;self._active_gesture_id=None
        self.draw_state=ProvisionalDrawController("SVG");self._draw_shape_enabled=False;self._draw_shape_item=None;self._draw_shape_measure=None;self._draw_shape_candidate=None;self._draw_grid_step=None;self._draw_grid_snap=False
        self.scene_model=QGraphicsScene();super().__init__(self.scene_model,parent);self.grid_service=grid_service;self.snap_service=snap_service or SnapService(grid_service);self.autosnap=AutoSnapService();self.selection_service=selection_service;self.project=None;self.document=None;self.items_by_id={};self.labels_by_id={};self.label_mode="SELECTED_ONLY";self.node_items={};self.edit_mode=VectorEditMode.OBJECT;self.style_mode="Outline + Tint";self.selected_vertices=set();self.primary_vertex=None;self.hovered_vertex=None;self.selected_edge=None;self._drag=None;self._drag_preview_delta=None;self._drag_autosnap_acquired=False;self._drag_autosnap_candidate=None;self.last_snap_diagnostic={};self._modal_axis=None;self._transform=None;self._radius_operation=None;self._radius_item=None;self._polyline_points=None;self._polyline_item=None;self._pan=None;self._box=None;self._box_item=None;self._transform_items=[];self._snap_items=[];self.show_dimensions=True;self.picking=LayeredPickingService();self._cycle_position=None;self._cycle_ids=();self._cycle_index=-1;self.setTransform(QTransform.fromScale(1,-1));self.setMouseTracking(True);self.setAcceptDrops(True);self.viewport().setAcceptDrops(True);self.setRenderHint(QPainter.RenderHint.Antialiasing);self.setDragMode(QGraphicsView.DragMode.NoDrag);self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor);self.scene_model.selectionChanged.connect(self._scene_selection);self.selection_service.changed.connect(self._selection_changed);self.grid_service.changed.connect(lambda _value:self.viewport().update());self.grid_service.visibility_changed.connect(lambda _value:self.viewport().update());self.drop_router=DmdDropRouter(self);self.drop_router.register(CallbackDropHandler(MIME_SVG_PRIMITIVE,accept=lambda p,c:p.kind=="REFERENCE" and p.data.get("shape") in PrimitiveShape._value2member_map_,drop=self._drop_primitive));self.drop_router.register(CallbackDropHandler(MIME_SEMANTIC,accept=lambda p,c:p.kind in {"ROOM","CORRIDOR","VERTICAL_CONNECTOR","SOLID","VOID","REFERENCE"},drop=self._drop_semantic))

    def set_document(self,document):self.document=document
    def dragEnterEvent(self,event):
        if not self.drop_router.drag_enter(event):super().dragEnterEvent(event)
    def dragMoveEvent(self,event):
        if not self.drop_router.drag_move(event):super().dragMoveEvent(event)
    def dragLeaveEvent(self,event):self.drop_router.drag_leave(event);super().dragLeaveEvent(event)
    def dropEvent(self,event):
        if self.drop_router.recognizes(event.mimeData()):self.drop_router.drop(event);return
        super().dropEvent(event)
    def _drop_primitive(self,payload,context):
        point=self.mapToScene(context.event.position().toPoint());self.primitive_dropped.emit(payload.kind,payload.data["shape"],int(payload.data.get("sides",0)),point.x(),point.y());return True
    def _drop_semantic(self,payload,context):
        candidate=self.pick_best(context.event.position().toPoint())
        if candidate:self.semantic_dropped.emit(payload.kind,candidate.object_id);return True
        return False
    def set_edit_mode(self,mode):self.edit_mode=VectorEditMode(mode);self.selected_vertices.clear();self.primary_vertex=None;self.hovered_vertex=None;self.selected_edge=None;self.reset_pick_cycle();self._refresh_nodes();self._refresh_transform_handles();self.viewport().update()

    def set_project(self,project):
        self.project=project;selected=self.selection_service.selected_ids;self.reset_pick_cycle();self._drag=None;self._transform=None;self._pan=None;self._box=None;self._box_item=None;self._transform_items=[];self._snap_items=[];self.scene_model.blockSignals(True);self.scene_model.clear();self.items_by_id={};self.labels_by_id={};self.node_items={}
        if project is None:self.scene_model.blockSignals(False);return
        colors={"ROOM":"#6fe6cd","CORRIDOR":"#76beef","VERTICAL_CONNECTOR":"#fdd835","SOLID":"#9e9e9e","OPENING":"#ffc56e","DOOR":"#ff9800","STAIR":"#ab47bc","LIFT":"#7e57c2","MOVING_PLATFORM":"#26a69a","CRAWLSPACE":"#8bc34a","SHAFT":"#5c6bc0","VOID":"#ef5350","REFERENCE":"#78909c"};readiness=AuthoringReadinessService();focus_deck=project.editor_state.get("svg_focus_deck_id")
        for obj in project.semantic_world.objects:
            if not obj.footprint or obj.properties.get("authoring_hidden"):continue
            kind=display_kind(obj.kind);result=readiness.evaluate(project,obj);polygon=QPolygonF([QPointF(x,y) for x,y in obj.footprint]);item=QGraphicsPolygonItem(polygon);item.setData(0,obj.id);state="COMMITTED" if object_is_committed(project,obj) else result.status.value;item.setToolTip(f"{obj.name}\n{kind} · {state} · {obj.deck_id or 'No Deck'}");item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable);source=obj.properties.get("source_style",{});source_mode=self.style_mode=="Source Styling";stroke=QColor(str(source.get("stroke") or colors.get(kind,"#b0bec5"))) if source_mode else QColor(colors.get(kind,"#b0bec5"));stroke=stroke if stroke.isValid() else QColor(colors.get(kind,"#b0bec5"));width=min(8,max(1,float(source.get("stroke_width") or 2))) if source_mode else 2;pen=QPen(stroke,width);pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin);pen.setCapStyle(Qt.PenCapStyle.FlatCap);pen.setMiterLimit(4);pen.setStyle(Qt.PenStyle.DashLine if kind in {"OPENING","DOOR","REFERENCE"} or not result.ready else Qt.PenStyle.SolidLine);item.setPen(pen);fill=QColor(str(source.get("fill") or "")) if source_mode else QColor(colors.get(kind,"#b0bec5"));show_tint=self.style_mode in {"Semantic Tint","Outline + Tint"};fill_none=str(source.get("fill") or "").strip().lower() in {"","none"};fill.setAlpha(0 if (source_mode and fill_none) or self.style_mode=="Semantic Outline" else 20 if kind in {"REFERENCE","VOID"} else 55 if show_tint else fill.alpha());item.setBrush(QBrush(fill) if fill.alpha()>0 else QBrush(Qt.BrushStyle.NoBrush));item.setOpacity(1.0 if not focus_deck or obj.deck_id==focus_deck else .16);self.scene_model.addItem(item);self.items_by_id[obj.id]=item
            item.setData(4,item.brush());item.setData(2,stroke.name());item.setData(3,width);bounds=item.boundingRect();label=QGraphicsSimpleTextItem(f"{kind} · {obj.name}");label.setBrush(QBrush(QColor("#e0e0e0")));label.setPos(bounds.left(),bounds.top());label.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations);label.setVisible(self.label_mode=="ALL" or obj.id in selected);self.scene_model.addItem(label);self.labels_by_id[obj.id]=label
        for relation in project.semantic_world.relationships:
            if relation.get("contract")!="SVG_AUTHORING_V2":continue
            segment=relation.get("marker_segment") or relation.get("shared_segment")
            if not segment:continue
            (sx,sy),(tx,ty)=segment;state=relation.get("relationship");pen=QPen(QColor("#66bb6a" if state=="EXACT" else "#ffc56e" if state=="NEAR" else "#ef5350"),4,Qt.PenStyle.SolidLine);pen.setCosmetic(True);marker=self.scene_model.addLine(sx,sy,tx,ty,pen);marker.setZValue(50);gap=relation.get("gap_mm");marker.setToolTip(f"Boundary connection · {state}"+(f" · {gap:g} mm · not physically connected" if state=="NEAR" and gap is not None else ""))
        self.scene_model.blockSignals(False);self._selection_changed(selected);self._refresh_nodes()

    def set_style_mode(self,mode):
        if mode not in {"Source Styling","Semantic Outline","Semantic Tint","Outline + Tint"}:raise ValueError(mode)
        self.style_mode=mode
        if self.project is not None:self.set_project(self.project)
    def set_label_mode(self,mode):self.label_mode=getattr(mode,"value",str(mode));self._selection_changed(self.selection_service.selected_ids)
    def set_show_dimensions(self,value):self.show_dimensions=bool(value);self._refresh_transform_handles()

    def _scene_selection(self):
        if not shiboken6.isValid(self.scene_model):return
        ids=tuple(sorted(item.data(0) for item in self.scene_model.selectedItems() if item.data(0)))
        if ids!=tuple(sorted(self.selection_service.selected_ids)):self.selection_service.set_selection(ids)

    def _selection_changed(self,ids):
        if not shiboken6.isValid(self.scene_model):return
        selected=set(ids);self.scene_model.blockSignals(True)
        try:
            for object_id,item in self.items_by_id.items():
                if not shiboken6.isValid(item):continue
                chosen=object_id in selected
                item.setSelected(chosen)
                pen=item.pen()
                pen.setWidth(2 if chosen else int(item.data(3) or 2))
                pen.setColor(QColor("#ffc56e" if chosen else str(item.data(2))))
                item.setPen(pen)
                if self.style_mode=="Outline + Tint" and item.data(4) is not None:
                    item.setBrush(QBrush(QColor("#53432d")) if chosen else item.data(4))
                if object_id in self.labels_by_id:self.labels_by_id[object_id].setVisible(self.label_mode=="ALL" or (self.label_mode=="SELECTED_ONLY" and object_id in selected))
        finally:self.scene_model.blockSignals(False)
        self._refresh_nodes()
        self._refresh_transform_handles()
        self.viewport().update()

    def _refresh_nodes(self):
        for item in tuple(self.node_items.values()):
            if shiboken6.isValid(item):self.scene_model.removeItem(item)
        self.node_items={}
        if self.edit_mode is not VectorEditMode.NODE or self.project is None:return
        valid=set()
        for object_id in self.selection_service.selected_ids:
            try:obj=self.project.semantic_world.get(object_id)
            except ValueError:continue
            for index,(x,y) in enumerate(obj.footprint):
                key=(object_id,index);valid.add(key);item=QGraphicsEllipseItem(-6 if key==self.primary_vertex else -5,-6 if key==self.primary_vertex else -5,12 if key==self.primary_vertex else 10,12 if key==self.primary_vertex else 10);item.setPos(x,y);item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations);item.setData(0,object_id);item.setData(1,index);item.setZValue(102 if key==self.primary_vertex else 101 if key in self.selected_vertices else 100);item.setPen(QPen(QColor("#ffc56e") if key==self.primary_vertex else QColor("#101010"),2 if key in self.selected_vertices else 1));color="#ffc56e" if key==self.primary_vertex else "#ffc56e" if key in self.selected_vertices else "#90caf9" if key==self.hovered_vertex else "#eceff1";item.setBrush(QBrush(QColor(color)));self.scene_model.addItem(item);self.node_items[key]=item
        self.selected_vertices.intersection_update(valid)
        if self.primary_vertex not in valid:self.primary_vertex=next(iter(self.selected_vertices),None)

    def wheelEvent(self,event):
        self._ensure_navigation_extent();before=self.mapToScene(event.position().toPoint());current=abs(self.transform().m11());factor=1.2 if event.angleDelta().y()>0 else 1/1.2
        if .02<=current*factor<=100:
            self.scale(factor,factor);after=self.mapToScene(event.position().toPoint());delta=after-before;self.translate(delta.x(),delta.y())
        self._refresh_transform_handles();self.viewport().update();event.accept()
    def mouseMoveEvent(self,event):
        if self._radius_operation is not None:
            state=self._radius_operation;delta=(event.position().x()-state["start_x"])/max(abs(self.transform().m11()),.01);self._update_corner_radius(max(.01,state["initial"]+delta));event.accept();return
        point=self.mapToScene(event.position().toPoint());self.coordinates_changed.emit(point.x(),point.y(),0)
        if self.draw_state.phase is DrawPhase.DRAGGING:
            self.draw_state.update(self._draw_creation_point(point));self._render_draw_shape();self.interaction_status.emit("DRAW SVG · Box · XY working plane · release creates provisional vector");event.accept();return
        if self._polyline_points is not None:
            grid=SnapMode.GRID in self.snap_service.enabled and not event.modifiers()&Qt.KeyboardModifier.AltModifier;target=self.snap_service.snap_point(point.x(),point.y()) if grid else (point.x(),point.y());self._render_polyline(target);event.accept();return
        if self._cycle_position is not None and (event.position().toPoint()-self._cycle_position).manhattanLength()>CYCLE_POSITION_TOLERANCE_PX:self.reset_pick_cycle()
        if self._pan is not None:
            delta=event.position().toPoint()-self._pan;self._pan=event.position().toPoint();scale=max(abs(self.transform().m11()),1e-9);self.translate(delta.x()/scale,delta.y()/scale);return
        if self._transform is not None:self._preview_visual_transform(point,event.modifiers());return
        if self._box is not None:
            start_scene,start_screen,_shift=self._box
            if (event.position().toPoint()-start_screen).manhattanLength()>=QApplication.startDragDistance():
                rect=QRectF(start_scene,point).normalized()
                if self._box_item is None:
                    self._box_item=QGraphicsRectItem();self._box_item.setZValue(1000);pen=QPen(QColor("#90caf9"),1,Qt.PenStyle.DashLine);pen.setCosmetic(True);self._box_item.setPen(pen);self._box_item.setBrush(QBrush(QColor(33,150,243,35)));self.scene_model.addItem(self._box_item)
                self._box_item.setRect(rect)
            return
        if self._drag and self._drag[0]=="OBJECT":
            start,anchor,anchor_id=self._drag[1:4];raw=(point.x()-start.x(),point.y()-start.y());raw=(raw[0],0) if self._modal_axis=="X" else (0,raw[1]) if self._modal_axis=="Y" else (raw[0],0) if event.modifiers()&Qt.KeyboardModifier.ShiftModifier and abs(raw[0])>=abs(raw[1]) else (0,raw[1]) if event.modifiers()&Qt.KeyboardModifier.ShiftModifier else raw;grid_active=SnapMode.GRID in self.snap_service.enabled and not event.modifiers()&Qt.KeyboardModifier.AltModifier;moved_anchor=(anchor[0]+raw[0],anchor[1]+raw[1]);resolved_anchor=self.snap_service.snap_point(*moved_anchor) if grid_active else moved_anchor;delta=QPointF(resolved_anchor[0]-anchor[0],resolved_anchor[1]-anchor[1]);candidate=None;auto=None;self._clear_snap_marker()
            self._drag_preview_delta=(delta.x(),delta.y())
            self._drag_autosnap_acquired=bool(auto)
            self._drag_autosnap_candidate=auto
            grid_applied=bool(not auto and SnapMode.GRID in self.snap_service.enabled and not event.modifiers()&Qt.KeyboardModifier.AltModifier);grid_source={"spacing":self.grid_service.value,"moved_anchor":moved_anchor,"resolved_anchor":resolved_anchor} if not auto and grid_applied else None;mouse_local=self.items_by_id[anchor_id].mapFromScene(point) if anchor_id in self.items_by_id else point;preview=self._geometry_snapshot((delta.x(),delta.y()));winner=None if auto is None else {"type":auto.kind,"object_id":auto.target_id,"world":auto.point};source={"type":"AUTHORED_FEATURE" if self.last_anchor_observation.get("authoritative_feature") else "INTERIOR_GRAB_POINT","object_id":anchor_id,"world":tuple(anchor)};observation={"phase":"PREVIEW","mouse_world":(point.x(),point.y()),"mouse_local":(mouse_local.x(),mouse_local.y()),"drag_start_mouse_world":(start.x(),start.y()),"drag_grab_offset":self.last_anchor_observation.get("grab_offset"),"anchor":dict(self.last_anchor_observation),"source":source,"authored_vertices_edges":self.autosnap.last_observation.get("authored_moving_features",()),"raw_translation":tuple(raw),"generated_snap_candidates":self.autosnap.last_observation.get("generated_snap_candidates",()),"winning_candidate":self.autosnap.last_observation.get("winning_candidate"),"winner":winner,"grid_candidate_source":grid_source,"grid_applied":grid_applied,"smart_guide_applied":bool(auto and auto.kind=="EDGE_EDGE"),"applied_translation":(delta.x(),delta.y()),"delta":(delta.x(),delta.y()),"final_transform":(delta.x(),delta.y()),"preview_geometry":preview,"final_committed_geometry":None,"post_snap_correction":(delta.x()-raw[0],delta.y()-raw[1])};self.last_move_observation=observation;self.last_snap_diagnostic=observation
            for object_id in self.selection_service.selected_ids:
                item=self.items_by_id.get(object_id)
                if item:item.setPos(delta)
            self.interaction_status.emit(f"Move: X {delta.x():g}  Y {delta.y():g}"+(" · Grid" if grid_applied else ""))
            return
        if self._drag and self._drag[0]=="VERTICES":
            _,start,active,originals,_shift=self._drag;candidate=None;resolved=self.snap_service.snap_point(point.x(),point.y()) if SnapMode.GRID in self.snap_service.enabled and not event.modifiers()&Qt.KeyboardModifier.AltModifier else (point.x(),point.y());active_origin=originals[active];delta=(resolved[0]-active_origin[0],resolved[1]-active_origin[1]);self._drag_preview_delta=delta
            for key,origin in originals.items():
                item=self.node_items.get(key)
                if item:item.setPos(origin[0]+delta[0],origin[1]+delta[1])
            self.interaction_status.emit(f"Move {len(originals)} nodes: X {delta[0]:g}  Y {delta[1]:g}"+(f" · Snap: {candidate.mode.value.title()}" if candidate else ""))
            return
        if self.edit_mode is VectorEditMode.NODE:
            item=self.itemAt(event.position().toPoint());key=(item.data(0),int(item.data(1))) if item and item.data(0) and item.data(1) is not None else None
            if key!=self.hovered_vertex:self.hovered_vertex=key;self._refresh_nodes()
        super().mouseMoveEvent(event)
    def mousePressEvent(self,event):
        if self.draw_state.phase is DrawPhase.PROVISIONAL:
            if event.button()==Qt.MouseButton.RightButton:self.cancel_draw_shape();event.accept();return
            event.accept();return
        if event.button()==Qt.MouseButton.LeftButton and self._draw_shape_enabled:
            point=self.mapToScene(event.position().toPoint());self._draw_grid_step=float(self.grid_service.value);self._draw_grid_snap=SnapMode.GRID in self.snap_service.enabled and not event.modifiers()&Qt.KeyboardModifier.AltModifier;self.draw_state.begin(self._draw_creation_point(point),"XY");self._render_draw_shape();event.accept();return
        if self._polyline_points is not None:
            if event.button()==Qt.MouseButton.RightButton:self.cancel_polyline();event.accept();return
            if event.button()==Qt.MouseButton.LeftButton:
                point=self.mapToScene(event.position().toPoint());grid=SnapMode.GRID in self.snap_service.enabled and not event.modifiers()&Qt.KeyboardModifier.AltModifier;target=self.snap_service.snap_point(point.x(),point.y()) if grid else (point.x(),point.y())
                close_tolerance=8/max(abs(self.transform().m11()),1e-9)
                if len(self._polyline_points)>=3 and hypot(target[0]-self._polyline_points[0][0],target[1]-self._polyline_points[0][1])<=close_tolerance:self.finish_polyline()
                elif not self._polyline_points or target!=self._polyline_points[-1]:self._polyline_points.append(tuple(target));self._render_polyline(target)
                event.accept();return
        if self._radius_operation is not None:
            if event.button()==Qt.MouseButton.RightButton:self.cancel_corner_radius();event.accept();return
            if event.button()==Qt.MouseButton.LeftButton:self.confirm_corner_radius();event.accept();return
        if self._context_menu is not None and event.button()==Qt.MouseButton.RightButton:self._context_menu.close();self._context_menu=None;event.accept();return
        if self._context_menu is not None and event.button()==Qt.MouseButton.LeftButton and not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):self._context_menu.close();self._context_menu=None
        if event.button()==Qt.MouseButton.MiddleButton:
            self._drag=None;self._pan=event.position().toPoint();self.setCursor(Qt.CursorShape.ClosedHandCursor);event.accept();return
        if event.button()==Qt.MouseButton.LeftButton and self.document is not None:
            point=self.mapToScene(event.position().toPoint());item=self.itemAt(event.position().toPoint())
            handle=item.data(10) if item else None
            if handle and self.edit_mode is VectorEditMode.OBJECT:
                if not self._selection_editable():self.interaction_status.emit("Transform blocked — selection contains locked or committed geometry");return
                self._begin_visual_transform(str(handle),point);return
            if self.edit_mode is VectorEditMode.NODE and item and item.data(1) is not None:
                key=(item.data(0),int(item.data(1)));shift=bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                if shift:
                    if key in self.selected_vertices:self.selected_vertices.remove(key);self.primary_vertex=next(iter(self.selected_vertices),None);self._refresh_nodes();return
                    self.selected_vertices.add(key)
                elif key not in self.selected_vertices:self.selected_vertices={key}
                self.primary_vertex=key;originals={value:tuple(self.project.semantic_world.get(value[0]).footprint[value[1]]) for value in self.selected_vertices};self._drag=("VERTICES",point,key,originals,shift);self._drag_preview_delta=(0,0);self._refresh_nodes();return
            if self.edit_mode is VectorEditMode.NODE:
                if not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:self.selected_vertices.clear();self.primary_vertex=None;self._refresh_nodes()
                event.accept();return
            best=self.pick_best(event.position().toPoint());object_id=best.object_id if best else None
            if object_id:
                shift=bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier);self.selection_service.select(object_id,toggle=shift)
                if not shift and object_id in self.selection_service.selected_ids:
                    bounds=self._selected_bounds();anchor=(bounds.left(),bounds.top());self._active_gesture_id=self._new_gesture_id("viewport-object-drag");self._drag=("OBJECT",point,anchor,object_id);self.last_anchor_observation={"mouse_world":(point.x(),point.y()),"anchor_world":anchor,"anchor_kind":"SELECTION_BOUNDS_ORIGIN","authoritative_feature":True,"grab_offset":(point.x()-anchor[0],point.y()-anchor[1])};self._drag_preview_delta=(0,0);self._drag_autosnap_acquired=False;self._drag_autosnap_candidate=None
                return
            self._box=(point,event.position().toPoint(),bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier));return
        super().mousePressEvent(event)
    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.draw_state.phase is DrawPhase.DRAGGING:
            point=self.mapToScene(event.position().toPoint());self.draw_state.make_provisional(self._draw_creation_point(point));self._draw_shape_enabled=False;self._draw_shape_candidate=self._draw_rectangle_footprint();self._render_draw_shape();self.draw_candidate_changed.emit(True);self.interaction_status.emit("Draw Vector provisional · handles/Transform available after Accept · Enter accepts · Esc cancels");event.accept();return
        if self._pan is not None and event.button()==Qt.MouseButton.MiddleButton:
            self._pan=None;self.unsetCursor();event.accept();return
        if self._transform is not None and event.button()==Qt.MouseButton.LeftButton:self._commit_visual_transform();event.accept();return
        if self._box is not None and event.button()==Qt.MouseButton.LeftButton:
            _start_scene,_start_screen,shift=self._box;rect=self._box_item.rect() if self._box_item is not None else QRectF()
            if self._box_item is not None:self.scene_model.removeItem(self._box_item)
            self._box=None;self._box_item=None
            if rect.isValid() and not rect.isEmpty():
                ids=tuple(object_id for object_id,item in self.items_by_id.items() if item.sceneBoundingRect().intersects(rect))
                if shift:
                    values=list(self.selection_service.selected_ids)
                    for object_id in ids:values.remove(object_id) if object_id in values else values.append(object_id)
                    self.selection_service.set_selection(values)
                else:self.selection_service.set_selection(ids)
            elif not shift:self.selection_service.clear()
            self.reset_pick_cycle();event.accept();return
        if self._drag and self.document is not None:
            point=self.mapToScene(event.position().toPoint());kind=self._drag[0]
            if kind=="OBJECT":
                start=self._drag[1]
                for item in self.items_by_id.values():item.setPos(0,0)
                delta=QPointF(*(self._drag_preview_delta or (point.x()-start.x(),point.y()-start.y())));world_threshold=QApplication.startDragDistance()/max(abs(self.transform().m11()),1e-9)
                if hypot(delta.x(),delta.y())>=world_threshold:
                    if not self._selection_editable():self.interaction_status.emit("Move blocked — selection contains locked or committed geometry")
                    else:
                        self.move_selected(delta.x(),delta.y(),self.document,gesture_id=self._active_gesture_id,snap_to_grid=False)
                        self.last_move_observation={**self.last_move_observation,"phase":"COMMITTED","final_committed_geometry":self._geometry_snapshot(),"commit_requested_translation":(delta.x(),delta.y()),"commit_grid_enabled":bool(SnapMode.GRID in self.snap_service.enabled and not self._drag_autosnap_acquired)};self.last_snap_diagnostic=self.last_move_observation
            else:
                _,start,active,originals,shift=self._drag;delta=self._drag_preview_delta or (0,0);world_threshold=QApplication.startDragDistance()/max(abs(self.transform().m11()),1e-9)
                if hypot(*delta)>=world_threshold:self.move_selected_vertices(originals,delta,self.document)
                elif not shift:self.selected_vertices={active};self.primary_vertex=active;self._refresh_nodes()
            self._drag=None;self._drag_preview_delta=None;self._drag_autosnap_acquired=False;self._drag_autosnap_candidate=None;self._active_gesture_id=None;self._modal_axis=None;self._clear_snap_marker();return
        super().mouseReleaseEvent(event)
    def contextMenuEvent(self,event):
        if self._context_menu is not None:self._context_menu.close();self._context_menu=None;event.accept();return
        menu=QMenu(None);menu.setWindowFlags(Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint);object_mode=self.edit_mode is VectorEditMode.OBJECT;has_selection=bool(self.selection_service.selected_ids);copy=menu.addAction("Copy\tCtrl+C");cut=menu.addAction("Cut\tCtrl+X");paste=menu.addAction("Paste\tCtrl+V");menu.addSeparator();duplicate=menu.addAction("Duplicate\tShift+D");delete=menu.addAction("Delete Vector\tDelete" if object_mode else "Delete Selected Node(s)\tDelete")
        if object_mode and has_selection and hasattr(self,"edit_connection_action"):
            if hasattr(self,"type_review_action"):menu.addAction(self.type_review_action)
            menu.addAction(self.edit_connection_action)
        copy.setEnabled(object_mode and has_selection);cut.setEnabled(object_mode and has_selection);duplicate.setEnabled(object_mode and has_selection);delete.setEnabled(has_selection if object_mode else bool(self.selected_vertices));copy.triggered.connect(self.copy_requested.emit);cut.triggered.connect(self.cut_requested.emit);paste.triggered.connect(self.paste_requested.emit);duplicate.triggered.connect(self.duplicate_requested.emit);delete.triggered.connect(self.delete_requested.emit);menu.aboutToHide.connect(lambda:self._clear_context_menu(menu));self._context_menu=menu;menu.move(event.globalPos());menu.show();event.accept()
    def _clear_context_menu(self,menu):
        if self._context_menu is menu:self._context_menu=None
    def mouseDoubleClickEvent(self,event):
        if event.button()!=Qt.MouseButton.LeftButton or self.edit_mode is not VectorEditMode.OBJECT:return super().mouseDoubleClickEvent(event)
        self.cycle_under_cursor(event.position().toPoint())
        event.accept()
    def keyPressEvent(self,event):
        if self.draw_state.phase is DrawPhase.PROVISIONAL:
            if event.key()==Qt.Key.Key_Escape:self.cancel_draw_shape();event.accept();return
            if event.key() in {Qt.Key.Key_Return,Qt.Key.Key_Enter}:self.accept_draw_shape();event.accept();return
        if self._polyline_points is not None:
            if event.key()==Qt.Key.Key_Escape:self.cancel_polyline();event.accept();return
            if event.key() in {Qt.Key.Key_Return,Qt.Key.Key_Enter}:self.finish_polyline();event.accept();return
        if self._radius_operation is not None:
            if event.key()==Qt.Key.Key_Escape:self.cancel_corner_radius();event.accept();return
            if event.key() in {Qt.Key.Key_Return,Qt.Key.Key_Enter}:self.confirm_corner_radius();event.accept();return
        if event.key() in {Qt.Key.Key_Delete,Qt.Key.Key_Backspace}:self.delete_requested.emit();event.accept();return
        if event.matches(QKeySequence.StandardKey.SelectAll):self.select_all();event.accept();return
        if event.key() in {Qt.Key.Key_X,Qt.Key.Key_Y,Qt.Key.Key_Z} and (self._drag is not None or self._transform is not None):
            axis={Qt.Key.Key_X:"X",Qt.Key.Key_Y:"Y",Qt.Key.Key_Z:"Z"}[event.key()]
            rotating=bool(self._transform and self._transform["kind"]=="rotate")
            if (rotating and axis!="Z") or (not rotating and axis=="Z"):self.interaction_status.emit(f"SVG planar constraint · {axis} not available for this operation");event.accept();return
            if self._transform:self._transform["axis"]=axis
            else:self._modal_axis=axis
            operation="ROTATE" if self._transform and self._transform["kind"]=="rotate" else "SCALE" if self._transform else "MOVE";self.interaction_status.emit(f"{operation} · {axis}");event.accept();return
        if event.key() in {Qt.Key.Key_G,Qt.Key.Key_R,Qt.Key.Key_S} and self.edit_mode is VectorEditMode.OBJECT:
            if not self.selection_service.selected_ids:self.interaction_status.emit("Transform requires a selection");event.accept();return
            if not self._selection_editable():self.interaction_status.emit("Transform blocked — selection contains locked or committed geometry");event.accept();return
            point=self.mapToScene(self.mapFromGlobal(self.cursor().pos()));key=event.key()
            if key==Qt.Key.Key_G:
                object_id=self.selection_service.primary_id;bounds=self._selected_bounds();anchor=(bounds.left(),bounds.top());self._active_gesture_id=self._new_gesture_id("viewport-object-move");self._drag=("OBJECT",point,anchor,object_id);self.last_anchor_observation={"mouse_world":(point.x(),point.y()),"anchor_world":anchor,"anchor_kind":"SELECTION_BOUNDS_ORIGIN","authoritative_feature":True,"grab_offset":(point.x()-anchor[0],point.y()-anchor[1])};self._drag_preview_delta=(0,0);self._drag_autosnap_acquired=False;self._drag_autosnap_candidate=None;self._modal_axis=None;self.interaction_status.emit("MOVE · FREE · X/Y constrain · click confirms · Esc cancels")
            else:
                self._begin_visual_transform("rotate" if key==Qt.Key.Key_R else "resize:se",point);self.interaction_status.emit(("Rotate" if key==Qt.Key.Key_R else "Scale")+" · move pointer · click/Enter confirms · Esc cancels")
            event.accept();return
        if event.key() in {Qt.Key.Key_Return,Qt.Key.Key_Enter} and self._transform is not None:self._commit_visual_transform();event.accept();return
        if event.key()==Qt.Key.Key_Escape:self._cancel_interaction_or_clear();event.accept();return
        arrows={Qt.Key.Key_Left:(-1,0),Qt.Key.Key_Right:(1,0),Qt.Key.Key_Up:(0,1),Qt.Key.Key_Down:(0,-1)}
        if event.key() in arrows and self.document is not None:
            multiplier=10 if event.modifiers()&Qt.KeyboardModifier.ShiftModifier else 1;step=self.grid_service.value if SnapMode.GRID in self.snap_service.enabled else 1;dx,dy=arrows[event.key()];dx*=step*multiplier;dy*=step*multiplier
            if self.edit_mode is VectorEditMode.NODE and self.selected_vertices:
                originals={key:tuple(self.project.semantic_world.get(key[0]).footprint[key[1]]) for key in self.selected_vertices};self.move_selected_vertices(originals,(dx,dy),self.document)
            elif self.selection_service.selected_ids:self.move_selected(dx,dy,self.document,"keyboard-nudge",snap_to_grid=False)
            event.accept();return
        super().keyPressEvent(event)

    def begin_polyline(self):
        self._polyline_points=[];self._polyline_item=None;self.interaction_status.emit("DRAW POLYGON · click nodes · Enter/first node closes · Esc cancels")

    def begin_draw_shape(self):
        if self.draw_state.phase is not DrawPhase.IDLE or self._polyline_points is not None:raise ValueError("DRAW_OPERATION_ALREADY_ACTIVE")
        self._draw_shape_enabled=True;self.interaction_status.emit("DRAW SHAPE · Box · LMB drag in XY · Esc cancels")
    def _draw_rectangle_footprint(self):
        a,b=self.draw_state.start,self.draw_state.current;x0,x1=sorted((a[0],b[0]));y0,y1=sorted((a[1],b[1]));return ((x0,y0),(x1,y0),(x1,y1),(x0,y1))
    def _draw_creation_point(self,point):
        raw=(point.x(),point.y())
        if not self._draw_grid_snap:return raw
        return tuple(self.snap_service.snap_value(value,self._draw_grid_step) for value in raw)
    def _render_draw_shape(self):
        if self._draw_shape_item is not None and shiboken6.isValid(self._draw_shape_item):self.scene_model.removeItem(self._draw_shape_item)
        if self._draw_shape_measure is not None and shiboken6.isValid(self._draw_shape_measure):self.scene_model.removeItem(self._draw_shape_measure)
        points=self._draw_rectangle_footprint();self._draw_shape_item=QGraphicsPolygonItem(QPolygonF([QPointF(*point) for point in points]));self._draw_shape_item.setPen(QPen(QColor("#80cbc4"),3,Qt.PenStyle.DashLine));self._draw_shape_item.setBrush(QBrush(QColor(38,166,154,35)));self._draw_shape_item.setAcceptedMouseButtons(Qt.MouseButton.NoButton);self._draw_shape_item.setZValue(1600);self.scene_model.addItem(self._draw_shape_item);x0,y0=points[0];x1,y1=points[2];self._draw_shape_measure=QGraphicsSimpleTextItem(f"{x1-x0:g} × {y1-y0:g} u · XY");self._draw_shape_measure.setPos(x0,y1);self._draw_shape_measure.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations);self._draw_shape_measure.setBrush(QBrush(QColor("#ffc56e")));self._draw_shape_measure.setZValue(1601);self.scene_model.addItem(self._draw_shape_measure)
    def accept_draw_shape(self):
        if self.draw_state.phase is not DrawPhase.PROVISIONAL or self._draw_shape_candidate is None:raise ValueError("DRAW_SVG_CANDIDATE_NOT_READY")
        x0,y0=self._draw_shape_candidate[0];x1,y1=self._draw_shape_candidate[2]
        if x1-x0<=1e-7 or y1-y0<=1e-7:raise ValueError("DRAW_SVG_ZERO_AREA")
        from dmd.project.deck_authoring import DeckAuthoringService
        service=DeckAuthoringService();deck_id=service.active_id(self.project);deck_id=deck_id if deck_id and service.editable(self.project,deck_id) else service.ensure_active_editable(self.project) if deck_id else None;command=CreateSemanticShapeCommand(self.project,"REFERENCE",deck_id,self._draw_shape_candidate,on_change=self.document.notify_content_changed);command.created.properties.update({"primitive_shape":"RECTANGLE","drawing_tool":"DRAW","deck_resolved":deck_id is not None});self.document.push(command);created=command.created;self._clear_draw_shape();self.selection_service.select(created.id);self.interaction_status.emit("Draw Vector accepted · one Undo step");return created
    def cancel_draw_shape(self):
        self._clear_draw_shape();self.interaction_status.emit("Draw Vector cancelled · Project unchanged")
    def _clear_draw_shape(self):
        if self._draw_shape_item is not None and shiboken6.isValid(self._draw_shape_item):self.scene_model.removeItem(self._draw_shape_item)
        if self._draw_shape_measure is not None and shiboken6.isValid(self._draw_shape_measure):self.scene_model.removeItem(self._draw_shape_measure)
        self._draw_shape_item=None;self._draw_shape_measure=None;self._draw_shape_candidate=None;self._draw_shape_enabled=False;self._draw_grid_step=None;self._draw_grid_snap=False;self.draw_state.clear();self.draw_candidate_changed.emit(False)
    def _render_polyline(self,cursor=None):
        if self._polyline_item is not None and shiboken6.isValid(self._polyline_item):self.scene_model.removeItem(self._polyline_item)
        points=list(self._polyline_points or [])
        if cursor is not None and points:points.append(tuple(cursor))
        self._polyline_item=QGraphicsPolygonItem(QPolygonF([QPointF(*point) for point in points]));self._polyline_item.setPen(QPen(QColor("#80cbc4"),2,Qt.PenStyle.DashLine));self._polyline_item.setBrush(QBrush(Qt.BrushStyle.NoBrush));self._polyline_item.setZValue(1600);self.scene_model.addItem(self._polyline_item)
    def finish_polyline(self):
        if self._polyline_points is None:return None
        if len(self._polyline_points)<3:self.interaction_status.emit("Polygon requires at least 3 nodes");return None
        from dmd.project.deck_authoring import DeckAuthoringService
        service=DeckAuthoringService();deck_id=service.active_id(self.project);deck_id=deck_id if deck_id and service.editable(self.project,deck_id) else service.ensure_active_editable(self.project) if deck_id else None;command=CreateSemanticShapeCommand(self.project,"REFERENCE",deck_id,tuple(self._polyline_points),on_change=self.document.notify_content_changed);command.created.properties.update({"primitive_shape":"POLYGON","drawing_tool":"POLYLINE","deck_resolved":deck_id is not None});self.document.push(command);created=command.created;self._polyline_points=None;self._polyline_item=None;self.selection_service.select(created.id);self.interaction_status.emit("Polygon committed · one Undo step");return created
    def cancel_polyline(self):
        if self._polyline_item is not None and shiboken6.isValid(self._polyline_item):self.scene_model.removeItem(self._polyline_item)
        self._polyline_points=None;self._polyline_item=None;self._clear_snap_marker();self.interaction_status.emit("Polyline cancelled · Project unchanged")

    def begin_corner_radius(self,radius=16,segments=None,grid_size=None):
        from dmd.project.corner_radius import SVGCornerRadiusService
        selected_nodes=self.edit_mode is VectorEditMode.NODE and len(self.selected_vertices)==1;owners={value[0] for value in self.selected_vertices} if selected_nodes else set()
        if len(owners)!=1:raise ValueError("CORNER_RADIUS_REQUIRES_ONE_SELECTED_NODE")
        object_id=next(iter(owners));obj=self.project.semantic_world.get(object_id)
        if obj is None or len(obj.footprint)<3 or obj.properties.get("geometry_closed") is False:raise ValueError("CORNER_RADIUS_REQUIRES_CLOSED_SVG")
        grid_size=float(self.grid_service.value if grid_size is None else grid_size);indices=tuple(value[1] for value in self.selected_vertices);maximum,_theta=SVGCornerRadiusService().safe_limit(obj.footprint,indices[0],grid_size);candidate=SVGCornerRadiusService().propose(obj,indices,radius,segments,grid_size);self._radius_operation={"object_id":object_id,"indices":indices,"radius":candidate.radius,"requested_radius":float(radius),"max_radius":maximum,"initial":candidate.radius,"segments":candidate.segments,"grid_size":grid_size,"candidate":candidate,"start_x":self.mapFromGlobal(self.cursor().pos()).x()};self._render_corner_radius();self.radius_preview_changed.emit(True);return candidate
    def _update_corner_radius(self,radius):
        from dmd.project.corner_radius import SVGCornerRadiusService
        state=self._radius_operation
        try:state["candidate"]=SVGCornerRadiusService().propose(self.project.semantic_world.get(state["object_id"]),state["indices"],radius,None,state["grid_size"]);state["radius"]=state["candidate"].radius;state["segments"]=state["candidate"].segments;self._render_corner_radius()
        except ValueError as error:self.interaction_status.emit(str(error))
    def _render_corner_radius(self):
        if self._radius_item is not None and shiboken6.isValid(self._radius_item):self.scene_model.removeItem(self._radius_item)
        state=self._radius_operation;self._radius_item=QGraphicsPolygonItem(QPolygonF([QPointF(*p) for p in state["candidate"].footprint]));self._radius_item.setPen(QPen(QColor("#80cbc4"),3,Qt.PenStyle.DashLine));self._radius_item.setBrush(QBrush(QColor(38,166,154,35)));self._radius_item.setZValue(1600);self.scene_model.addItem(self._radius_item);self.interaction_status.emit(f"CORNER RADIUS · {state['radius']:.2f}u effective · max {state['max_radius']:.2f}u · {state['segments']} segments · Enter/LMB confirms · Esc/RMB cancels")
    def confirm_corner_radius(self):
        state=self._radius_operation
        if state is None:return None
        self.document.push(RadiusCornerCommand(self.project,state["object_id"],state["indices"],state["radius"],self.document.notify_content_changed,segments=state["segments"],grid_size=state["grid_size"]));self._radius_operation=None;self._radius_item=None;self.radius_preview_changed.emit(False);self.interaction_status.emit("Corner Radius committed · one Undo step")
    def cancel_corner_radius(self):
        if self._radius_operation is None:return None
        if self._radius_item is not None and shiboken6.isValid(self._radius_item):self.scene_model.removeItem(self._radius_item)
        self._radius_operation=None;self._radius_item=None;self.radius_preview_changed.emit(False);self.interaction_status.emit("Corner Radius cancelled · Project unchanged")
    def drawBackground(self,painter,rect):
        painter.fillRect(rect,QColor("#141b23"));zoom=abs(self.transform().m11())
        if not self.grid_service.visible:return
        levels=self.grid_service.visible_levels(zoom);spacing=float(self.grid_service.value)
        left=int(rect.left()//spacing)*spacing;top=int(rect.top()//spacing)*spacing
        lines=[]
        x=left
        while x<rect.right():lines.append(QLineF(x,rect.top(),x,rect.bottom()));x+=spacing
        y=top
        while y<rect.bottom():lines.append(QLineF(rect.left(),y,rect.right(),y));y+=spacing
        painter.setPen(QPen(QColor("#202b35"),0));painter.drawLines(lines)
    def drawForeground(self,painter,rect):
        super().drawForeground(painter,rect)
        if getattr(self,"draft",None): self.draft.paint(painter)
        if getattr(getattr(self,"draft",None),"local_edit",False) or not self.has_frozen_authoring():return
        painter.save();painter.resetTransform();painter.setPen(QColor("#fff3e0"));painter.setBrush(QColor(183,28,28,225));painter.drawRoundedRect(QRectF(12,12,540,32),5,5);painter.drawText(QRectF(24,12,516,32),Qt.AlignmentFlag.AlignVCenter,"SVG LOCKED AFTER EXTRUSION · Edit Physical World or unlock authoring");painter.restore()
    def has_frozen_authoring(self):return self.project is not None and any(object_is_committed(self.project,obj) or obj.generated_object_ids or effective_authoring_locked(self.project,obj) for obj in self.project.semantic_world.objects)
    def frame_project(self):
        rect=self._content_bounds()
        if rect.isValid() and not rect.isEmpty():self._fit_rect(rect.adjusted(-32,-32,32,32));self._ensure_navigation_extent()
    def frame_selection(self):
        rect=QRectF()
        for item in self.scene_model.selectedItems():rect=rect.united(item.sceneBoundingRect())
        if rect.isValid() and not rect.isEmpty():self._fit_rect(rect.adjusted(-16,-16,16,16))
        else:self.frame_project()
    def _fit_rect(self,rect):
        if not rect.isValid() or rect.isEmpty():return
        viewport=self.viewport().size();scale=max(.02,min(100,min(max(1,viewport.width()-4)/rect.width(),max(1,viewport.height()-4)/rect.height())));self.setTransform(QTransform.fromScale(scale,-scale));self.centerOn(rect.center())
    def _content_bounds(self):
        rect=QRectF()
        for item in self.items_by_id.values():rect=rect.united(item.sceneBoundingRect())
        return rect
    def _ensure_navigation_extent(self):
        rect=self._content_bounds()
        if not rect.isValid() or rect.isEmpty():return
        visible=self.mapToScene(self.viewport().rect()).boundingRect();margin_x=max(rect.width(),visible.width());margin_y=max(rect.height(),visible.height());self.setSceneRect(rect.adjusted(-margin_x,-margin_y,margin_x,margin_y))
    def _pick_entries(self):
        if self.project is None or self.edit_mode is not VectorEditMode.OBJECT:return ()
        return tuple(PickEntry(obj.id,tuple(obj.footprint),index,not bool(obj.properties.get("authoring_hidden")),True) for index,obj in enumerate(self.project.semantic_world.objects) if obj.id in self.items_by_id)
    def _screen_point(self,point):
        value=self.mapFromScene(QPointF(*point));return value.x(),value.y()
    def pick_stack(self,screen_point):return self.picking.pick_stack((screen_point.x(),screen_point.y()),self._pick_entries(),self._screen_point)
    def pick_best(self,screen_point):return self.picking.pick_best((screen_point.x(),screen_point.y()),self._pick_entries(),self._screen_point)
    def cycle_under_cursor(self,screen_point):
        stack=self.pick_stack(screen_point);ids=tuple(item.object_id for item in stack);same=bool(self._cycle_position is not None and (screen_point-self._cycle_position).manhattanLength()<=CYCLE_POSITION_TOLERANCE_PX and ids==self._cycle_ids);self._cycle_index=(self._cycle_index+1)%len(ids) if same and ids else (1%len(ids) if ids else -1);self._cycle_position=screen_point;self._cycle_ids=ids
        if not ids:return None
        selected=ids[self._cycle_index];self.selection_service.select(selected);self.interaction_status.emit(f"{selected} — {self._cycle_index+1} of {len(ids)} under cursor");return selected
    def reset_pick_cycle(self):self._cycle_position=None;self._cycle_ids=();self._cycle_index=-1
    def select_all(self):self.selection_service.set_selection(entry.object_id for entry in self._pick_entries());self.reset_pick_cycle()
    def _cancel_interaction_or_clear(self):
        if self._box_item is not None:self.scene_model.removeItem(self._box_item)
        if self._box is not None or self._drag is not None or self._transform is not None:
            for item in self.items_by_id.values():item.setPos(0,0)
            self._restore_preview();self._box=None;self._box_item=None;self._drag=None;self._drag_preview_delta=None;self._drag_autosnap_acquired=False;self._drag_autosnap_candidate=None;self._active_gesture_id=None;self._transform=None;self._modal_axis=None;self._clear_snap_marker();self._refresh_transform_handles();self.interaction_status.emit("Transform cancelled")
        elif self.edit_mode is VectorEditMode.NODE and self.selected_vertices:self.selected_vertices.clear();self.primary_vertex=None;self._refresh_nodes()
        else:self.selection_service.clear()
        self.reset_pick_cycle()
    def _selection_editable(self):
        if self.project is None:return False
        try:return bool(self.selection_service.selected_ids) and all(not effective_authoring_locked(self.project,self.project.semantic_world.get(value)) for value in self.selection_service.selected_ids)
        except ValueError:return False
    def _new_gesture_id(self,kind):
        self._gesture_sequence+=1;return f"{kind}:{self._gesture_sequence}"
    def _selected_bounds(self):
        semantic={obj.id:obj for obj in self.project.semantic_world.objects} if self.project else {};points=[point for object_id in self.selection_service.selected_ids if object_id in semantic for point in semantic[object_id].footprint]
        if not points:return QRectF()
        xs=[point[0] for point in points];ys=[point[1] for point in points];return QRectF(min(xs),min(ys),max(xs)-min(xs),max(ys)-min(ys))
    def _clear_transform_handles(self):
        for item in self._transform_items:
            if shiboken6.isValid(item):self.scene_model.removeItem(item)
        self._transform_items=[]
    def _refresh_transform_handles(self):
        self._clear_transform_handles()
        if self.edit_mode is not VectorEditMode.OBJECT or not self.selection_service.selected_ids:return
        rect=self._selected_bounds()
        if not rect.isValid() or rect.isEmpty():return
        outline=QGraphicsRectItem(rect);pen=QPen(QColor("#ffc56e"),1,Qt.PenStyle.DashLine);pen.setCosmetic(True);outline.setPen(pen);outline.setBrush(QBrush(Qt.BrushStyle.NoBrush));outline.setZValue(190);self.scene_model.addItem(outline);self._transform_items.append(outline)
        if self.show_dimensions:
            label=QGraphicsSimpleTextItem(f"{rect.width():g}u × {rect.height():g}u");label.setPos(rect.center().x(),rect.bottom());label.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations);label.setBrush(QBrush(QColor("#ffc56e")));label.setZValue(205);self.scene_model.addItem(label);self._transform_items.append(label)
        if len(self.selection_service.selected_ids)!=1:return
        margin=8/max(abs(self.transform().m11()),1e-9);positions={"nw":QPointF(rect.left()-margin,rect.top()-margin),"n":QPointF(rect.center().x(),rect.top()-margin),"ne":QPointF(rect.right()+margin,rect.top()-margin),"e":QPointF(rect.right()+margin,rect.center().y()),"se":QPointF(rect.right()+margin,rect.bottom()+margin),"s":QPointF(rect.center().x(),rect.bottom()+margin),"sw":QPointF(rect.left()-margin,rect.bottom()+margin),"w":QPointF(rect.left()-margin,rect.center().y())};cursors={"n":Qt.CursorShape.SizeVerCursor,"s":Qt.CursorShape.SizeVerCursor,"e":Qt.CursorShape.SizeHorCursor,"w":Qt.CursorShape.SizeHorCursor,"nw":Qt.CursorShape.SizeFDiagCursor,"se":Qt.CursorShape.SizeFDiagCursor,"ne":Qt.CursorShape.SizeBDiagCursor,"sw":Qt.CursorShape.SizeBDiagCursor}
        for name,position in positions.items():
            handle=QGraphicsRectItem(-5,-5,10,10);handle.setPos(position);handle.setData(10,"resize:"+name);handle.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations);handle.setZValue(210);handle.setPen(QPen(QColor("#263238"),1));handle.setBrush(QBrush(QColor("#ffc56e")));handle.setCursor(cursors[name]);handle.setToolTip("Resize"+(" proportionally (Shift)" if len(name)==2 else ""));self.scene_model.addItem(handle);self._transform_items.append(handle)
        offset=28/max(abs(self.transform().m11()),1e-9);top=QPointF(rect.center().x(),rect.top());rotation=QPointF(top.x(),top.y()-offset);line=self.scene_model.addLine(top.x(),top.y(),rotation.x(),rotation.y(),pen);line.setZValue(195);self._transform_items.append(line);handle=QGraphicsEllipseItem(-6,-6,12,12);handle.setPos(rotation);handle.setData(10,"rotate");handle.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations);handle.setZValue(210);handle.setPen(QPen(QColor("#263238"),1));handle.setBrush(QBrush(QColor("#80cbc4")));handle.setCursor(Qt.CursorShape.CrossCursor);handle.setToolTip("Rotate · hold Shift for 45° increments");self.scene_model.addItem(handle);self._transform_items.append(handle)
    def _begin_visual_transform(self,kind,point):
        ids=self.selection_service.selected_ids;originals={value:tuple(self.project.semantic_world.get(value).footprint) for value in ids};rect=self._selected_bounds();pivot=rect.center();start_angle=degrees(atan2(point.y()-pivot.y(),point.x()-pivot.x()));self._transform={"kind":kind,"axis":None,"start":point,"bounds":rect,"pivot":pivot,"start_angle":start_angle,"originals":originals,"preview":originals};self._clear_transform_handles();self.interaction_status.emit("Rotate" if kind=="rotate" else "Resize"+kind.split(":",1)[1].upper())
    def _preview_visual_transform(self,point,modifiers):
        state=self._transform;kind=state["kind"];candidate=None
        if kind.startswith("resize:"):
            grid=SnapMode.GRID in self.snap_service.enabled and not modifiers&Qt.KeyboardModifier.AltModifier;target=self.snap_service.snap_point(point.x(),point.y()) if grid else (point.x(),point.y());handle=kind.split(":",1)[1];old=state["bounds"];left,right,top,bottom=old.left(),old.right(),old.top(),old.bottom()
            if "w" in handle:left=target[0]
            if "e" in handle:right=target[0]
            if "n" in handle:top=target[1]
            if "s" in handle:bottom=target[1]
            center=old.center();alt=bool(modifiers&Qt.KeyboardModifier.AltModifier)
            if alt:
                if "w" in handle:right=2*center.x()-left
                if "e" in handle:left=2*center.x()-right
                if "n" in handle:bottom=2*center.y()-top
                if "s" in handle:top=2*center.y()-bottom
            if modifiers & Qt.KeyboardModifier.ShiftModifier:
                sx=abs(right-left)/old.width();sy=abs(bottom-top)/old.height();scale=max(sx,sy) if len(handle)==2 else sx if handle in {"e","w"} else sy;width=max(old.width()*scale,1);height=max(old.height()*scale,1)
                if alt:left,right=center.x()-width/2,center.x()+width/2;top,bottom=center.y()-height/2,center.y()+height/2
                else:
                    anchor_x=old.right() if "w" in handle else old.left() if "e" in handle else center.x();anchor_y=old.bottom() if "n" in handle else old.top() if "s" in handle else center.y();left=anchor_x-width if "w" in handle else anchor_x if "e" in handle else anchor_x-width/2;right=left+width;top=anchor_y-height if "n" in handle else anchor_y if "s" in handle else anchor_y-height/2;bottom=top+height
            minimum_extent=float(self.grid_service.value) if grid else 1.0
            if right-left<minimum_extent or bottom-top<minimum_extent:return
            sx,sy=(right-left)/old.width(),(bottom-top)/old.height();sx=1 if state.get("axis")=="Y" else sx;sy=1 if state.get("axis")=="X" else sy
            minimum_x=max(DMD_MIN_SCALE/max(float(self.project.semantic_world.get(value).properties.get("scale_x",1)),DMD_MIN_SCALE) for value in state["originals"]);minimum_y=max(DMD_MIN_SCALE/max(float(self.project.semantic_world.get(value).properties.get("scale_y",1)),DMD_MIN_SCALE) for value in state["originals"]);sx=max(minimum_x,sx);sy=max(minimum_y,sy);state["scale"]=(sx,sy);preview={value:tuple((state["pivot"].x()+(x-state["pivot"].x())*sx,state["pivot"].y()+(y-state["pivot"].y())*sy) for x,y in points) for value,points in state["originals"].items()}
            if grid:preview={value:tuple(self.snap_service.snap_point(x,y) for x,y in points) for value,points in preview.items()}
            label=f"SCALE · {state.get('axis') or 'FREE'} · {sx:g}, {sy:g}"
        else:
            pivot=state["pivot"];raw=degrees(atan2(point.y()-pivot.y(),point.x()-pivot.x()))-state["start_angle"]
            angle=TransformService.constrained_rotation(raw,True) if modifiers & Qt.KeyboardModifier.ShiftModifier else self.snap_service.snap_angle(raw) if SnapMode.ANGLE in self.snap_service.enabled and not modifiers & Qt.KeyboardModifier.AltModifier else raw
            preview={value:TransformService().rotated_footprint(points,angle,(pivot.x(),pivot.y())) for value,points in state["originals"].items()};state["angle"]=angle;label=f"Rotation: {angle:g}°"+(" · Shift 45°" if modifiers & Qt.KeyboardModifier.ShiftModifier else "");candidate=None
        for object_id,points in preview.items():self.items_by_id[object_id].setPolygon(QPolygonF([QPointF(*value) for value in points]))
        state["preview"]=preview;self.interaction_status.emit(label+(f" · Snap: {candidate.mode.value.title()}" if candidate else ""));self.viewport().update()
    def _restore_preview(self):
        if not self._transform:return
        for object_id,points in self._transform["originals"].items():
            item=self.items_by_id.get(object_id)
            if item:item.setPolygon(QPolygonF([QPointF(*value) for value in points]))
    def _commit_visual_transform(self):
        state=self._transform;self._restore_preview();self._transform=None;self._clear_snap_marker();preview=state["preview"]
        if preview==state["originals"]:self._refresh_transform_handles();return
        for object_id,points in preview.items():
            candidate=deepcopy(self.project.semantic_world.get(object_id));candidate.footprint=tuple(points);validation=EditableGeometryService().validate(candidate)
            if not validation.valid:self._refresh_transform_handles();self.interaction_status.emit("Transform rejected — "+validation.diagnostics[0].code);return
        operation="ROTATE" if state["kind"]=="rotate" else "SCALE" if len(state["kind"].split(":",1)[1])==2 else "RESIZE";self.document.begin_macro(operation.title()+" Selection") if len(preview)>1 else None
        try:
            for object_id,points in preview.items():
                obj=self.project.semantic_world.get(object_id)
                if operation=="ROTATE":extra={"rotation_degrees":normalize_degrees(float(obj.properties.get("rotation_degrees",0))+state.get("angle",0))}
                elif operation=="SCALE":extra={"scale_x":float(obj.properties.get("scale_x",1))*state["scale"][0],"scale_y":float(obj.properties.get("scale_y",1))*state["scale"][1]}
                else:extra={"transform_width":max(x for x,_ in points)-min(x for x,_ in points),"transform_height":max(y for _,y in points)-min(y for _,y in points)}
                self.document.push(ReplaceFootprintCommand(self.project,object_id,points,operation,self.document.notify_content_changed,"viewport-visual-transform",extra_properties=extra))
        finally:
            if len(preview)>1:self.document.end_macro()
        self.interaction_status.emit(operation.title()+" committed")
    def _resolve_snap(self,point,modifiers,excluded=None):
        objects=self.project.semantic_world.objects
        candidate=self.snap_service.resolve(point,objects,self._screen_point,excluded or self.selection_service.selected_ids,bool(modifiers & Qt.KeyboardModifier.AltModifier));self._show_snap_marker(candidate);return candidate
    def _geometry_snapshot(self,delta=(0.0,0.0)):
        dx,dy=delta;return {object_id:tuple((x+dx,y+dy) for x,y in self.project.semantic_world.get(object_id).footprint) for object_id in self.selection_service.selected_ids if any(obj.id==object_id for obj in self.project.semantic_world.objects)}
    def _grabbed_source_anchor(self,object_id,point):
        """Capture one immutable authored feature in world/SVG space at press."""
        obj=self.project.semantic_world.get(object_id);screen=self._screen_point(point);vertices=tuple(obj.footprint)
        ranked=sorted(((hypot(*(a-b for a,b in zip(self._screen_point(vertex),screen))),vertex) for vertex in vertices),key=lambda item:(item[0],item[1]))
        if ranked and ranked[0][0]<=self.autosnap.tolerance_px:
            anchor=ranked[0][1];self.last_anchor_observation={"mouse_world":tuple(point),"anchor_world":tuple(anchor),"anchor_kind":"VERTEX","authoritative_feature":True,"grab_offset":(point[0]-anchor[0],point[1]-anchor[1])};return anchor
        edges=tuple(zip(vertices,vertices[1:]+vertices[:1]));projected=[SnapService.nearest_on_segment(point,*edge) for edge in edges];ranked=sorted(((hypot(*(a-b for a,b in zip(self._screen_point(value),screen))),value) for value in projected),key=lambda item:(item[0],item[1]))
        authoritative=bool(ranked and ranked[0][0]<=self.autosnap.tolerance_px);anchor=ranked[0][1] if authoritative else point;self.last_anchor_observation={"mouse_world":tuple(point),"anchor_world":tuple(anchor),"anchor_kind":"EDGE_PROJECTION" if authoritative else "INTERIOR_GRAB_POINT","authoritative_feature":authoritative,"grab_offset":(point[0]-anchor[0],point[1]-anchor[1])};return anchor
    def _clear_snap_marker(self):
        for item in self._snap_items:
            if shiboken6.isValid(item):self.scene_model.removeItem(item)
        self._snap_items=[]
    def _show_snap_marker(self,candidate):
        self._clear_snap_marker()
        if candidate is None:return
        point=QPointF(*candidate.point);marker=QGraphicsEllipseItem(-6,-6,12,12);marker.setPos(point);marker.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations);marker.setZValue(300);marker.setPen(QPen(QColor("#ff5252"),2));marker.setBrush(QBrush(Qt.BrushStyle.NoBrush));label=QGraphicsSimpleTextItem(candidate.mode.value.title());label.setPos(point+QPointF(8/max(abs(self.transform().m11()),1e-9),-8/max(abs(self.transform().m11()),1e-9)));label.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations);label.setZValue(301);label.setBrush(QBrush(QColor("#ff8a80")));self.scene_model.addItem(marker);self.scene_model.addItem(label);self._snap_items=[marker,label]
    def _show_autosnap_marker(self,candidate):
        self._clear_snap_marker();point=QPointF(*candidate.point);marker=QGraphicsEllipseItem(-7,-7,14,14);marker.setPos(point);marker.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations);marker.setZValue(300);marker.setPen(QPen(QColor("#69f0ae"),2));label=QGraphicsSimpleTextItem("AutoSnap · "+candidate.kind.replace("_"," ").title());label.setPos(point+QPointF(8/max(abs(self.transform().m11()),1e-9),-8/max(abs(self.transform().m11()),1e-9)));label.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations);label.setZValue(301);label.setBrush(QBrush(QColor("#69f0ae")));self.scene_model.addItem(marker);self.scene_model.addItem(label);self._snap_items=[marker,label]
    def move_selected(self,dx,dy,document,gesture_id=None,snap_to_grid=True):
        if self.project is None:return
        if not self._selection_editable():self.interaction_status.emit("Move blocked — selection contains locked or committed geometry");raise ValueError("COMMITTED_IMPORT_FROZEN")
        spacing=self.grid_service.value;snapped_x=self.grid_service.quantize(dx,spacing) if snap_to_grid else dx;snapped_y=self.grid_service.quantize(dy,spacing) if snap_to_grid else dy
        ids=self.selection_service.selected_ids
        if len(ids)>1:document.begin_macro(f"Move {len(ids)} Objects")
        try:
            for object_id in ids:document.push(MoveVectorObjectCommand(self.project,object_id,snapped_x,snapped_y,on_change=document.notify_content_changed,gesture_id=gesture_id))
        finally:
            if len(ids)>1:document.end_macro()
    def _snap(self,value):return self.grid_service.quantize(value)
    def select_vertex(self,object_id,index,additive=False):
        key=(object_id,index);self.selected_vertices.add(key) if additive else setattr(self,"selected_vertices",{key});self.primary_vertex=key;self._refresh_nodes()
    def toggle_vertex(self,object_id,index):
        key=(object_id,index)
        if key in self.selected_vertices:self.selected_vertices.remove(key);self.primary_vertex=next(iter(self.selected_vertices),None)
        else:self.selected_vertices.add(key);self.primary_vertex=key
        self._refresh_nodes()
    def select_edge(self,object_id,index):self.selected_edge=(object_id,index)
    def move_vertex(self,object_id,index,x,y,document,gesture_id=None):document.push(MoveVertexCommand(self.project,object_id,index,self._snap(x) if SnapMode.GRID in self.snap_service.enabled else x,self._snap(y) if SnapMode.GRID in self.snap_service.enabled else y,document.notify_content_changed,gesture_id))
    def move_vertices(self,object_id,indices,dx,dy,document):document.push(MoveVerticesCommand(self.project,object_id,indices,self._snap(dx) if SnapMode.GRID in self.snap_service.enabled else dx,self._snap(dy) if SnapMode.GRID in self.snap_service.enabled else dy,document.notify_content_changed))
    def move_selected_vertices(self,originals,delta,document):
        dx,dy=delta;groups={}
        for object_id,index in originals:groups.setdefault(object_id,[]).append(index)
        if len(groups)>1:document.begin_macro(f"Move {len(originals)} Nodes")
        try:
            for object_id,indices in groups.items():document.push(MoveVerticesCommand(self.project,object_id,indices,dx,dy,document.notify_content_changed))
        finally:
            if len(groups)>1:document.end_macro()
    def delete_selected_vertices(self,document):
        groups={}
        for object_id,index in self.selected_vertices:groups.setdefault(object_id,[]).append(index)
        if not groups:return
        if len(groups)>1:document.begin_macro(f"Delete {len(self.selected_vertices)} Nodes")
        try:
            for object_id,indices in groups.items():document.push(DeleteVerticesCommand(self.project,object_id,indices,document.notify_content_changed))
        except ValueError as error:self.interaction_status.emit(f"Node delete blocked — {error}")
        finally:
            if len(groups)>1:document.end_macro()
        self.selected_vertices.clear();self.primary_vertex=None;self._refresh_nodes()
    def add_vertex(self,object_id,edge_index,document,x=None,y=None):document.push(AddVertexCommand(self.project,object_id,edge_index,None if x is None else self._snap(x),None if y is None else self._snap(y),document.notify_content_changed))
    def delete_vertex(self,object_id,index,document):document.push(DeleteVertexCommand(self.project,object_id,index,document.notify_content_changed))
    def move_edge(self,object_id,index,dx,dy,document,gesture_id=None):document.push(MoveEdgeCommand(self.project,object_id,index,self._snap(dx) if SnapMode.GRID in self.snap_service.enabled else dx,self._snap(dy) if SnapMode.GRID in self.snap_service.enabled else dy,document.notify_content_changed,gesture_id))
    def resize_object(self,object_id,width,height,document):document.push(ResizeVectorObjectCommand(self.project,object_id,self._snap(width) if SnapMode.GRID in self.snap_service.enabled else width,self._snap(height) if SnapMode.GRID in self.snap_service.enabled else height,document.notify_content_changed))
    def rotate_object(self,object_id,degrees,document):document.push(RotateVectorObjectCommand(self.project,object_id,degrees,document.notify_content_changed))
    def scale_object(self,object_id,sx,sy,document):document.push(ScaleVectorObjectCommand(self.project,object_id,sx,sy,document.notify_content_changed))
    def duplicate_object(self,object_id,document):command=DuplicateSemanticObjectCommand(self.project,object_id,(self.grid_service.value,self.grid_service.value),document.notify_content_changed);document.push(command);self.selection_service.select(command.duplicate.id);return command.duplicate
    def mirror_object(self,object_id,axis,document):document.push(MirrorVectorObjectCommand(self.project,object_id,axis,document.notify_content_changed))
    def delete_object(self,object_id,document):document.push(DeleteSemanticShapeCommand(self.project,object_id,document.notify_content_changed));self.selection_service.clear()
    def create_shape(self,kind,deck_id,start,end,document,primitive=PrimitiveShape.RECTANGLE,sides=None):
        grid=SnapMode.GRID in self.snap_service.enabled;p0=(self._snap(start[0]),self._snap(start[1])) if grid else (float(start[0]),float(start[1]));p1=(self._snap(end[0]),self._snap(end[1])) if grid else (float(end[0]),float(end[1]));shape=PrimitiveShape(primitive);command=CreateSemanticShapeCommand(self.project,kind,deck_id,primitive_footprint(shape,p0,p1,sides),on_change=document.notify_content_changed);command.created.properties["primitive_shape"]=shape.value
        if shape is PrimitiveShape.POLYGON:command.created.properties["regular_polygon_sides"]=int(sides or 6)
        document.push(command);self.selection_service.select(command.created.id);return command.created
    def chamfer_corner(self,object_id,index,distance,document):document.push(ChamferCornerCommand(self.project,object_id,index,distance,document.notify_content_changed))
    def radius_corner(self,object_id,index,radius,document):document.push(RadiusCornerCommand(self.project,object_id,index,radius,document.notify_content_changed))
