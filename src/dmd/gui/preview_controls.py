"""Viewport handles for free placements. A bound port owns its transform."""
from dataclasses import replace
from .responsive import handle_pixels
from PySide6.QtCore import QPointF, QEvent, Qt, QSignalBlocker
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QSpinBox, QLabel


def category(entry):
    if entry.family=='attach':
        return 'Connections' if entry.preset=='LINK' else 'Rooms & corridors'
    return {'layout':'Rooms & corridors','network':'Networks & prefabs',
            'profile':'Surface shaping','thickness':'Surface shaping',
            'element':'Structural elements','array':'Structural elements',
            'modular':'Modular architecture','regenerate':'Modular architecture'}.get(entry.family,'References')


class Handles:
    def __init__(self, dialog, form):
        self.dialog = dialog
        self.drag = None
        self.attached = True
        self.fields = []
        self.caption = QLabel('Transform · anchor corner')
        form.addRow(self.caption)
        dialog.finished.connect(self.detach)
        dialog.w.grid.changed.connect(self.cancel_drag)
        dialog.w.document.content_changed.connect(self.cancel_drag)
        for axis in 'XYZ':
            field = QSpinBox()
            field.setRange(-32768,32768)
            field.setSingleStep(max(1,int(dialog.w.grid.value)))
            self.fields.append(field)
            form.addRow('Position '+axis,field)
            field.valueChanged.connect(self.read)

    def detach(self,*_):
        if not self.attached:
            return
        self.attached = False
        self.drag = None
        self.dialog.w.grid.changed.disconnect(self.cancel_drag)
        self.dialog.w.document.content_changed.disconnect(self.cancel_drag)

    def cancel_drag(self,*_):
        self.drag = None
        for field in self.fields:
            field.setSingleStep(max(1,int(self.dialog.w.grid.value)))

    def read(self,*_):
        self.dialog.origin = tuple(field.value() for field in self.fields)

    def sync(self):
        for field,value in zip(self.fields,self.dialog.origin):
            with QSignalBlocker(field):
                field.setValue(int(value))

    def enabled(self):
        d = self.dialog
        return not d.link and (not hasattr(d,'operation') or d.operation.currentIndex()==1)

    def geometry(self):
        d = self.dialog
        if not self.enabled() or not d.token:
            return
        project = d.v._project
        pivot = project(d.origin)
        if pivot is None:
            return
        for axis in range(3):
            point = list(d.origin)
            point[axis] += 16
            end = project(tuple(point))
            if end is None:
                continue
            vec = end-pivot
            length = (vec.x()**2+vec.y()**2)**.5
            if length > .01:
                yield axis,pivot,pivot+vec*(handle_pixels(d.v)/length),vec
        yield 3,pivot,pivot+QPointF(-35,-35),None

    def paint(self,painter):
        for i,start,end,_ in self.geometry():
            color = QColor(('#ff756a','#7edc99','#68baff','#ffcf64')[i])
            painter.setPen(QPen(color,2))
            if i<3:
                painter.drawLine(start,end)
            painter.setBrush(QColor('#182331'))
            painter.drawEllipse(end,12,12)
            painter.drawText(end+QPointF(-5,5),'XYZ↻'[i])

    def event(self,event):
        kind = event.type()
        d = self.dialog
        if kind==QEvent.Type.MouseButtonPress and event.button()==Qt.MouseButton.LeftButton and not event.modifiers():
            for axis,_,end,vec in self.geometry():
                if QPointF.dotProduct(end-event.position(),end-event.position())>16**2:
                    continue
                if axis==3:
                    d.turn.setCurrentIndex((d.turn.currentIndex()+1)%4)
                    d.preview()
                else:
                    self.drag = axis,event.position(),vec,d.origin,d.w.grid.value,d.token[1]
                return True
        if self.drag and kind in (QEvent.Type.MouseMove,QEvent.Type.MouseButtonRelease):
            axis,mouse,vec,initial,grid,frame = self.drag
            if grid!=d.w.grid.value or not self.enabled():
                self.drag = None
                return True
            delta = event.position()-mouse
            amount = d.w.grid.quantize(16*QPointF.dotProduct(delta,vec)/QPointF.dotProduct(vec,vec))
            value = initial[axis]+amount
            if abs(value)>32768:
                d.reset()
                d.status.setText('Move within world limits.')
            else:
                self.fields[axis].setValue(int(value))
                d.timer.stop()
                d.reset()
                delta = tuple(a-b for a,b in zip(d.origin,initial))
                wires = tuple(replace(w,vertices=tuple(tuple(a+b for a,b in zip(p,delta))
                                                     for p in w.vertices)) for w in frame.wireframes)
                d.v.set_generation_preview(replace(frame,wireframes=wires))
                d.status.setText(f'{d.origin} · Release to validate the entire group.')
            if kind==QEvent.Type.MouseButtonRelease:
                self.drag = None
                if abs(value)<=32768:
                    d.preview()
            return True
        return False
