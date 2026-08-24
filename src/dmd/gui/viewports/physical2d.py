"""Orthographic physical-brush viewport with shared selection state."""

from PySide6.QtCore import QPointF,Qt
from PySide6.QtGui import QColor,QBrush,QPainter,QPen,QPolygonF
from PySide6.QtWidgets import QGraphicsItem,QGraphicsPolygonItem,QGraphicsScene,QGraphicsSimpleTextItem,QGraphicsView
import shiboken6

from dmd.project import BrushEditMode,BrushViewMode,PhysicalEditingService,PlaneSolidService


class Physical2DViewport(QGraphicsView):
    def __init__(self,grid,selection,visibility,parent=None):
        self.scene_model=QGraphicsScene();super().__init__(self.scene_model,parent);self.grid=grid;self.selection=selection;self.visibility=visibility;self.project=None;self.document=None;self.view_mode=BrushViewMode.TOP;self.edit_mode=BrushEditMode.OBJECT;self.items_by_id={};self.selected_component=None;self.wireframe=False;self.setRenderHint(QPainter.RenderHint.Antialiasing);self.setDragMode(QGraphicsView.DragMode.RubberBandDrag);self.scene_model.selectionChanged.connect(self._scene_selection);selection.changed.connect(self._selection_changed)
    def set_document(self,document):self.document=document
    def set_view_mode(self,mode):self.view_mode=BrushViewMode(mode);self.regenerate()
    def set_edit_mode(self,mode):self.edit_mode=BrushEditMode(mode);self.selection.set_mode(mode);self.selected_component=None;self.viewport().update()
    def set_project(self,project):self.project=project;self.regenerate()
    def regenerate(self):
        selected=self.selection.selected_ids;self.scene_model.blockSignals(True);self.scene_model.clear();self.items_by_id={}
        if self.project:
            service=PhysicalEditingService();solid=PlaneSolidService()
            for ref in service.refs(self.project):
                obj,index=service.find(self.project,ref.id)
                if obj.properties.get("physical_hidden") or not self.visibility.state(ref.id).visible:continue
                report=solid.analyze(obj.brushes[index])
                if not report.metrics:continue
                points=_project(report.metrics.vertices,self.view_mode);hull=_hull(points);item=QGraphicsPolygonItem(QPolygonF([QPointF(*p) for p in hull]));item.setData(0,ref.id);item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable);item.setToolTip(f"{ref.name}\n{ref.provenance.value}\n{report.metrics.plane_count} planes");color=QColor("#ef5350" if ref.provenance.value=="GENERATED_MODIFIED" else "#42a5f5" if ref.provenance.value=="GENERATED_PHYSICAL" else "#66bb6a");color.setAlpha(35 if self.wireframe else 100);item.setBrush(QBrush(Qt.BrushStyle.NoBrush) if self.wireframe else QBrush(color));item.setPen(QPen(QColor("#ffca28") if ref.id in selected else color.lighter(),3 if ref.id in selected else 1));self.scene_model.addItem(item);self.items_by_id[ref.id]=item
                label=QGraphicsSimpleTextItem(ref.id);label.setBrush(QBrush(QColor("#eceff1")));label.setPos(item.boundingRect().topLeft());label.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations);self.scene_model.addItem(label)
        self.scene_model.blockSignals(False);self._selection_changed(selected);self.frame_project()
    def _scene_selection(self):
        if not shiboken6.isValid(self.scene_model):return
        self.selection.set_selection(tuple(sorted(item.data(0) for item in self.scene_model.selectedItems() if item.data(0))))
    def _selection_changed(self,ids):
        if not shiboken6.isValid(self.scene_model):return
        self.scene_model.blockSignals(True)
        for value,item in self.items_by_id.items():item.setSelected(value in ids);pen=item.pen();pen.setColor(QColor("#ffca28") if value in ids else QColor("#90caf9"));pen.setWidth(3 if value in ids else 1);item.setPen(pen)
        self.scene_model.blockSignals(False);self.viewport().update()
    def select_component(self,index):
        if self.selection.primary_id is None:raise ValueError("PHYSICAL_SELECTION_EMPTY")
        self.selected_component=(self.selection.primary_id,int(index));return self.selected_component
    def set_wireframe(self,value):self.wireframe=bool(value);self.regenerate()
    def frame_project(self):
        rect=self.scene_model.itemsBoundingRect()
        if rect.isValid() and not rect.isEmpty():self.fitInView(rect.adjusted(-32,-32,32,32),Qt.AspectRatioMode.KeepAspectRatio)
    def frame_selection(self):
        rect=None
        for item in self.scene_model.selectedItems():rect=item.sceneBoundingRect() if rect is None else rect.united(item.sceneBoundingRect())
        if rect is not None:self.fitInView(rect.adjusted(-16,-16,16,16),Qt.AspectRatioMode.KeepAspectRatio)


def _project(vertices,mode):
    if mode is BrushViewMode.TOP:return [(x,y) for x,y,z in vertices]
    if mode is BrushViewMode.FRONT:return [(x,-z) for x,y,z in vertices]
    if mode is BrushViewMode.SIDE:return [(y,-z) for x,y,z in vertices]
    return [(x-y,(x+y)*.35-z) for x,y,z in vertices]
def _hull(points):
    values=sorted(set((round(x,8),round(y,8)) for x,y in points))
    if len(values)<=2:return values
    def cross(o,a,b):return (a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0])
    lower=[]
    for p in values:
        while len(lower)>=2 and cross(lower[-2],lower[-1],p)<=0:lower.pop()
        lower.append(p)
    upper=[]
    for p in reversed(values):
        while len(upper)>=2 and cross(upper[-2],upper[-1],p)<=0:upper.pop()
        upper.append(p)
    return lower[:-1]+upper[:-1]
