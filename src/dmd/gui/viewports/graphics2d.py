from enum import Enum

from PySide6.QtCore import QLineF,QPointF,QRectF,Qt,Signal
from PySide6.QtGui import QColor,QPainter,QPen,QBrush,QPolygonF
from PySide6.QtWidgets import QGraphicsEllipseItem,QGraphicsItem,QGraphicsPolygonItem,QGraphicsScene,QGraphicsSimpleTextItem,QGraphicsView
import shiboken6

from dmd.gui.commands import AddVertexCommand,ChamferCornerCommand,CreateSemanticShapeCommand,DeleteSemanticShapeCommand,DeleteVertexCommand,DuplicateSemanticObjectCommand,MirrorVectorObjectCommand,MoveEdgeCommand,MoveVectorObjectCommand,MoveVertexCommand,MoveVerticesCommand,RadiusCornerCommand,ResizeVectorObjectCommand,RotateVectorObjectCommand,ScaleVectorObjectCommand
from dmd.project import AuthoringReadinessService,display_kind,object_is_committed


class VectorEditMode(str,Enum):OBJECT="OBJECT";NODE="NODE"


class Graphics2DViewport(QGraphicsView):
    coordinates_changed=Signal(float,float,float)
    selection_requested=Signal(tuple)

    def __init__(self,grid_service,selection_service,parent=None):
        self.scene_model=QGraphicsScene();super().__init__(self.scene_model,parent);self.grid_service=grid_service;self.selection_service=selection_service;self.project=None;self.document=None;self.items_by_id={};self.node_items={};self.edit_mode=VectorEditMode.OBJECT;self.selected_vertices=set();self.selected_edge=None;self._drag=None;self.setRenderHint(QPainter.RenderHint.Antialiasing);self.setDragMode(QGraphicsView.DragMode.RubberBandDrag);self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse);self.scene_model.selectionChanged.connect(self._scene_selection);self.selection_service.changed.connect(self._selection_changed);self.grid_service.changed.connect(lambda _value:self.viewport().update())

    def set_document(self,document):self.document=document
    def set_edit_mode(self,mode):self.edit_mode=VectorEditMode(mode);self.selected_vertices.clear();self.selected_edge=None;self._refresh_nodes();self.viewport().update()

    def set_project(self,project):
        self.project=project;selected=self.selection_service.selected_ids;self.scene_model.blockSignals(True);self.scene_model.clear();self.items_by_id={};self.node_items={}
        if project is None:self.scene_model.blockSignals(False);return
        colors={"ROOM":"#4caf50","CORRIDOR":"#2196f3","SOLID":"#9e9e9e","OPENING":"#ffca28","DOOR":"#ff9800","STAIR":"#ab47bc","LIFT":"#7e57c2","MOVING_PLATFORM":"#26a69a","CRAWLSPACE":"#8bc34a","SHAFT":"#5c6bc0","VOID":"#ef5350","REFERENCE":"#78909c"};readiness=AuthoringReadinessService()
        for obj in project.semantic_world.objects:
            if not obj.footprint:continue
            kind=display_kind(obj.kind);result=readiness.evaluate(project,obj);polygon=QPolygonF([QPointF(x,y) for x,y in obj.footprint]);item=QGraphicsPolygonItem(polygon);item.setData(0,obj.id);state="COMMITTED" if object_is_committed(project,obj) else result.status.value;item.setToolTip(f"{obj.name}\n{kind} · {state}");item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable);pen=QPen(QColor(colors.get(kind,"#b0bec5")),2);pen.setStyle(Qt.PenStyle.DashLine if kind in {"OPENING","DOOR","REFERENCE"} or not result.ready else Qt.PenStyle.SolidLine);item.setPen(pen);color=QColor(colors.get(kind,"#b0bec5"));color.setAlpha(20 if kind in {"REFERENCE","VOID"} else 55);item.setBrush(QBrush(color));self.scene_model.addItem(item);self.items_by_id[obj.id]=item
            bounds=item.boundingRect();label=QGraphicsSimpleTextItem(f"{kind} · {obj.name}");label.setBrush(QBrush(QColor("#e0e0e0")));label.setPos(bounds.left(),bounds.top());label.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations);self.scene_model.addItem(label)
        self.scene_model.blockSignals(False);self._selection_changed(selected);self._refresh_nodes();self.frame_project()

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
                item.setSelected(object_id in selected);pen=item.pen();pen.setWidth(4 if object_id in selected else 2);pen.setColor(QColor("#ffca28") if object_id in selected else pen.color());item.setPen(pen)
        finally:self.scene_model.blockSignals(False)
        self._refresh_nodes()
        self.viewport().update()

    def _refresh_nodes(self):
        for item in tuple(self.node_items.values()):
            if shiboken6.isValid(item):self.scene_model.removeItem(item)
        self.node_items={}
        if self.edit_mode is not VectorEditMode.NODE or self.project is None:return
        for object_id in self.selection_service.selected_ids:
            try:obj=self.project.semantic_world.get(object_id)
            except ValueError:continue
            for index,(x,y) in enumerate(obj.footprint):
                item=QGraphicsEllipseItem(x-4,y-4,8,8);item.setData(0,object_id);item.setData(1,index);item.setZValue(100);item.setPen(QPen(QColor("#101010"),1));item.setBrush(QBrush(QColor("#ffca28") if (object_id,index) in self.selected_vertices else QColor("#eceff1")));self.scene_model.addItem(item);self.node_items[(object_id,index)]=item

    def wheelEvent(self,event):
        factor=1.2 if event.angleDelta().y()>0 else 1/1.2;self.scale(factor,factor);self.viewport().update()
    def mouseMoveEvent(self,event):
        point=self.mapToScene(event.position().toPoint());self.coordinates_changed.emit(point.x(),point.y(),0)
        if self._drag and self._drag[0]=="OBJECT":
            start=self._drag[1];delta=point-start
            for object_id in self.selection_service.selected_ids:
                item=self.items_by_id.get(object_id)
                if item:item.setPos(delta)
            return
        super().mouseMoveEvent(event)
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.document is not None:
            point=self.mapToScene(event.position().toPoint());item=self.itemAt(event.position().toPoint())
            if self.edit_mode is VectorEditMode.NODE and item and item.data(1) is not None:
                key=(item.data(0),int(item.data(1)));self.selected_vertices={key};self._drag=("VERTEX",point,key);self._refresh_nodes();return
            object_id=item.data(0) if item else None
            if object_id in self.items_by_id:
                self.selection_service.select(object_id);self._drag=("OBJECT",point);return
        super().mousePressEvent(event)
    def mouseReleaseEvent(self,event):
        if self._drag and self.document is not None:
            point=self.mapToScene(event.position().toPoint());kind=self._drag[0]
            if kind=="OBJECT":
                start=self._drag[1]
                for item in self.items_by_id.values():item.setPos(0,0)
                self.move_selected(point.x()-start.x(),point.y()-start.y(),self.document,gesture_id="viewport-object-drag")
            else:
                _,_,(object_id,index)=self._drag;self.move_vertex(object_id,index,point.x(),point.y(),self.document,gesture_id="viewport-vertex-drag")
            self._drag=None;return
        super().mouseReleaseEvent(event)
    def drawBackground(self,painter,rect):
        painter.fillRect(rect,QColor("#202428"));zoom=abs(self.transform().m11())
        levels=self.grid_service.visible_levels(zoom);spacing=levels[-1]
        left=int(rect.left()//spacing)*spacing;top=int(rect.top()//spacing)*spacing
        lines=[]
        x=left
        while x<rect.right():lines.append(QLineF(x,rect.top(),x,rect.bottom()));x+=spacing
        y=top
        while y<rect.bottom():lines.append(QLineF(rect.left(),y,rect.right(),y));y+=spacing
        painter.setPen(QPen(QColor("#343a40"),0));painter.drawLines(lines)
    def frame_project(self):
        rect=self.scene_model.itemsBoundingRect()
        if rect.isValid() and not rect.isEmpty():self.fitInView(rect.adjusted(-32,-32,32,32),Qt.AspectRatioMode.KeepAspectRatio)
    def frame_selection(self):
        rect=QRectF()
        for item in self.scene_model.selectedItems():rect=rect.united(item.sceneBoundingRect())
        if rect.isValid() and not rect.isEmpty():self.fitInView(rect.adjusted(-16,-16,16,16),Qt.AspectRatioMode.KeepAspectRatio)
    def move_selected(self,dx,dy,document,gesture_id=None):
        if self.project is None:return
        spacing=self.grid_service.value;snapped_x=round(dx/spacing)*spacing;snapped_y=round(dy/spacing)*spacing
        ids=self.selection_service.selected_ids
        if len(ids)>1:document.begin_macro(f"Move {len(ids)} Objects")
        try:
            for object_id in ids:document.push(MoveVectorObjectCommand(self.project,object_id,snapped_x,snapped_y,on_change=document.notify_content_changed,gesture_id=gesture_id))
        finally:
            if len(ids)>1:document.end_macro()
    def _snap(self,value):spacing=self.grid_service.value;return round(value/spacing)*spacing
    def select_vertex(self,object_id,index,additive=False):
        key=(object_id,index);self.selected_vertices.add(key) if additive else setattr(self,"selected_vertices",{key});self._refresh_nodes()
    def select_edge(self,object_id,index):self.selected_edge=(object_id,index)
    def move_vertex(self,object_id,index,x,y,document,gesture_id=None):document.push(MoveVertexCommand(self.project,object_id,index,self._snap(x),self._snap(y),document.notify_content_changed,gesture_id))
    def move_vertices(self,object_id,indices,dx,dy,document):document.push(MoveVerticesCommand(self.project,object_id,indices,self._snap(dx),self._snap(dy),document.notify_content_changed))
    def add_vertex(self,object_id,edge_index,document,x=None,y=None):document.push(AddVertexCommand(self.project,object_id,edge_index,None if x is None else self._snap(x),None if y is None else self._snap(y),document.notify_content_changed))
    def delete_vertex(self,object_id,index,document):document.push(DeleteVertexCommand(self.project,object_id,index,document.notify_content_changed))
    def move_edge(self,object_id,index,dx,dy,document,gesture_id=None):document.push(MoveEdgeCommand(self.project,object_id,index,self._snap(dx),self._snap(dy),document.notify_content_changed,gesture_id))
    def resize_object(self,object_id,width,height,document):document.push(ResizeVectorObjectCommand(self.project,object_id,self._snap(width),self._snap(height),document.notify_content_changed))
    def rotate_object(self,object_id,degrees,document):document.push(RotateVectorObjectCommand(self.project,object_id,degrees,document.notify_content_changed))
    def scale_object(self,object_id,sx,sy,document):document.push(ScaleVectorObjectCommand(self.project,object_id,sx,sy,document.notify_content_changed))
    def duplicate_object(self,object_id,document):command=DuplicateSemanticObjectCommand(self.project,object_id,(self.grid_service.value,self.grid_service.value),document.notify_content_changed);document.push(command);self.selection_service.select(command.duplicate.id);return command.duplicate
    def mirror_object(self,object_id,axis,document):document.push(MirrorVectorObjectCommand(self.project,object_id,axis,document.notify_content_changed))
    def delete_object(self,object_id,document):document.push(DeleteSemanticShapeCommand(self.project,object_id,document.notify_content_changed));self.selection_service.clear()
    def create_shape(self,kind,deck_id,start,end,document):
        x1,y1=self._snap(start[0]),self._snap(start[1]);x2,y2=self._snap(end[0]),self._snap(end[1]);command=CreateSemanticShapeCommand(self.project,kind,deck_id,((x1,y1),(x2,y1),(x2,y2),(x1,y2)),on_change=document.notify_content_changed);document.push(command);self.selection_service.select(command.created.id);return command.created
    def chamfer_corner(self,object_id,index,distance,document):document.push(ChamferCornerCommand(self.project,object_id,index,distance,document.notify_content_changed))
    def radius_corner(self,object_id,index,radius,document):document.push(RadiusCornerCommand(self.project,object_id,index,radius,document.notify_content_changed))
