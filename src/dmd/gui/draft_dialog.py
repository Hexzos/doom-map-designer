"""Transient Design inspector. Draw in the existing foreground, never in the document."""
from copy import deepcopy
from secrets import randbelow
from PySide6.QtCore import QEvent, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPen, QPolygonF
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFormLayout,
                               QLabel, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from dmd.project.layout_draft import Draft, PATTERNS, generate
from dmd.project.xyz import revision
from .commands.vector_commands import VectorCommand


class InsertDraft(VectorCommand):
    def __init__(self, project, staged, notify):
        super().__init__(project, 'Insert editable layout', notify)
        self.before = project.semantic_world, project.decks
        self.after = staged.semantic_world, staged.decks

    def apply(self, state):
        self.project.semantic_world, self.project.decks = deepcopy(state)
        self.changed()

    def redo(self):
        self.apply(self.after)

    def undo(self):
        self.apply(self.before)


class DraftDialog(QDialog):
    design = True

    def __init__(self, w):
        super().__init__(w)
        self.setWindowTitle('Generate Layout · Experimental')
        self.w, self.v = w, w.workspace.views['SVG']
        self.preview_data = self.drag = None
        self.timer = QTimer(self, singleShot=True, interval=220)
        self.timer.timeout.connect(self.preview)
        box = QVBoxLayout(self)
        box.addWidget(QLabel('Drag the plan to move it. Rotate around the first room. Accept adds editable outlines only.'))
        basic = QFormLayout()
        box.addLayout(basic)
        more = QWidget()
        advanced = QFormLayout(more)
        more.hide()
        self.fields = {}
        def field(name, label, items=None, form=basic):
            if items:
                value = QComboBox()
                value.addItems(list(map(str,items)))
                value.currentIndexChanged.connect(self.schedule)
            else:
                value = QSpinBox()
                if name=='seed':
                    value.setRange(0, 2147483647)
                else:
                    value.setRange(-32768,32768)
                    value.setSingleStep(max(1,int(w.grid.value)))
                value.valueChanged.connect(self.schedule)
            self.fields[name] = value
            form.addRow(label,value)
        field('pattern','Pattern',PATTERNS)
        field('style','Style',['Mixed','Classic','Functional'])
        field('size','Room base',[256,320,448])
        field('seed','Seed')
        field('turn','Rotate Z',[0,90,180,270])
        field('x','Pivot X')
        field('y','Pivot Y')
        field('width','Corridor width',[96,128],advanced)
        self.status = QLabel()
        box.addWidget(self.status)
        def button(name,fn):
            b = QPushButton(name)
            b.clicked.connect(fn)
            box.addWidget(b)
            return b
        toggle = button('Advanced',more.setVisible)
        toggle.setCheckable(True)
        box.addWidget(more)
        button('Frame plan',lambda: self.preview(fit=True))
        button('Randomize',self.randomize)
        button('Copy seed',lambda: QApplication.clipboard().setText(self.fields['seed'].text()))
        button('Reset',self.defaults)
        button('Generate / regenerate',self.preview)
        self.extrude_button = button('Accept and open extrusion',self.accept_for_extrusion)
        box.insertWidget(1,self.extrude_button)
        button('Cancel',self.reject)
        self.accept_button = button('Accept',self.commit)
        self.finished.connect(self.cleanup)
        w.document.project_changed.connect(self.reject)
        w.document.content_changed.connect(self.invalidate)
        w.grid.changed.connect(self.invalidate)
        self.defaults()

    def start(self):
        self.original_rect = self.v.sceneRect()
        self.v.draft = self
        self.v.viewport().installEventFilter(self)
        self.preview(fit=True)
        QTimer.singleShot(0,self.first_fit)

    def first_fit(self):
        if getattr(self.v,'draft',None) is self and self.preview_data:
            self.v._fit_rect(self.bounds().adjusted(-128,-128,128,128))

    def defaults(self):
        for name,field in self.fields.items():
            val = getattr(Draft(),name)
            if isinstance(field,QComboBox):
                field.setCurrentText(str(val))
            else:
                field.setValue(val)
        self.schedule()

    def randomize(self):
        field = self.fields['seed']
        field.setValue((field.value()+1+randbelow(2147483647)) % 2147483648)

    def spec(self):
        f = self.fields
        return Draft(f['pattern'].currentText(),f['seed'].value(),int(f['size'].currentText()),
                     int(f['width'].currentText()),f['x'].value(),f['y'].value(),
                     f['turn'].currentIndex(),f['style'].currentText())

    def invalidate(self,*_):
        self.drag = None
        self.timer.stop()
        self.preview_data = None
        self.extrude_button.setEnabled(False)
        self.accept_button.setEnabled(False)
        self.status.setText('Generate again to validate this plan.')
        self.v.viewport().update()

    def schedule(self,*_):
        self.invalidate()
        self.timer.start()

    def preview(self, *_, fit=False):
        if self.drag: return
        self.invalidate()
        project = self.w.document.project
        try:
            p = generate(project,self.spec(),self.w.grid.value)
        except (ValueError,RuntimeError) as exc:
            self.status.setText(str(exc))
            return
        self.preview_data = revision(project),self.spec(),self.w.grid.value,p
        bounds = self.bounds()
        if fit:
            self.v.setSceneRect(bounds.adjusted(-2048,-2048,2048,2048))
            self.v._fit_rect(bounds.adjusted(-128,-128,128,128))
        self.extrude_button.setEnabled(True)
        self.accept_button.setEnabled(True)
        self.status.setText(f'Ready · {int(bounds.width())} × {int(bounds.height())} · {len(p.semantic_world.relationships)} accesses')
        self.v.viewport().update()

    def bounds(self):
        return QPolygonF([QPointF(*pt) for obj in self.preview_data[-1].semantic_world.objects
                          for pt in obj.footprint]).boundingRect()

    def paint(self,painter):
        if not self.preview_data:
            return
        painter.save()
        if self.drag:
            painter.translate(self.drag[1])
        for obj in self.preview_data[-1].semantic_world.objects:
            color = QColor('#6ce5d4' if obj.kind=='ROOM' else '#ffc762')
            painter.setPen(QPen(color,0))
            color.setAlpha(75)
            painter.setBrush(color)
            painter.drawPolygon(QPolygonF([QPointF(*pt) for pt in obj.footprint]))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor('#df8bf5'),0,Qt.PenStyle.DashLine))
        painter.drawRect(self.bounds())
        spec = self.preview_data[1]
        painter.drawEllipse(QPointF(spec.x,spec.y),12,12)
        painter.restore()

    def eventFilter(self,obj,event):
        kind = event.type()
        if not self.preview_data or kind not in (QEvent.Type.MouseButtonPress,QEvent.Type.MouseMove,QEvent.Type.MouseButtonRelease):
            return False
        point = self.v.mapToScene(event.position().toPoint())
        if kind==QEvent.Type.MouseButtonPress and event.button()==Qt.MouseButton.LeftButton:
            if self.bounds().contains(point):
                self.drag = point,QPointF()
                self.extrude_button.setEnabled(False)
                self.accept_button.setEnabled(False)
            return True
        if self.drag:
            diff = point-self.drag[0]
            snap = self.w.grid.quantize
            self.drag = self.drag[0],QPointF(snap(diff.x()),snap(diff.y()))
            if kind==QEvent.Type.MouseButtonRelease:
                delta = self.drag[1]
                self.drag = None
                if any(abs(self.fields[n].value()+v)>32768 for n,v in [('x',delta.x()),('y',delta.y())]):
                    self.invalidate()
                    self.status.setText('Outside world limits. Generate again closer to zero.')
                    return True
                for name,step in [('x',delta.x()),('y',delta.y())]:
                    field = self.fields[name]
                    field.setValue(field.value()+int(step))
                self.preview()
            self.v.viewport().update()
            return True
        return False

    def accept_for_extrusion(self):
        if not self.preview_data or self.drag:
            return
        if self.commit():
            self.w.construction.open_extrusion()

    def commit(self):
        if not self.preview_data or self.drag:
            return
        stamp,spec,grid,_ = self.preview_data
        def prepare(p):
            if (revision(p),self.spec(),self.w.grid.value)!=(stamp,spec,grid):
                raise ValueError('Project changed. Generate again.')
            return InsertDraft(p,generate(p,spec,grid),self.w.document.notify_content_changed)
        try:
            self.w.document.push_prepared(prepare)
        except (ValueError,RuntimeError) as exc:
            self.invalidate()
            self.status.setText(str(exc))
            return
        self.accept()
        return True

    def cleanup(self,*_):
        self.invalidate()
        self.v.viewport().removeEventFilter(self)
        self.v.draft = None
        if not self.result(): self.v.setSceneRect(self.original_rect)
        else: self.v._ensure_navigation_extent()
