"""Opt-in review. No document scan on startup or extrusion."""
from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QPainterPath, QPolygonF, QColor, QPen
from PySide6.QtWidgets import QDialog, QComboBox, QLabel, QPushButton, QSpinBox, QVBoxLayout, QFormLayout

from dmd.project.adaptive import PRESETS, options, prepare, inspect
from dmd.project.xyz import revision
from .draft_dialog import InsertDraft


class Connections(QDialog):
    design = True
    optional_preflight = True

    def __init__(self,w):
        super().__init__(w)
        self.setWindowTitle('Connections')
        self.w,self.v = w,w.workspace.views['SVG']
        self.initial_project = w.document.project
        self.initial = self.v.transform(),self.v.mapToScene(self.v.viewport().rect().center()),w.selection.selected_ids
        self.token = None
        self.status = QLabel('Select a Room and Corridor.')
        box = QVBoxLayout(self)
        self.delay = QTimer(self, singleShot=True, interval=220)
        self.delay.timeout.connect(self.preview)
        box.addWidget(QLabel('Live preview · dashed outline shows the change. The solid line marks the opening.'))
        form = QFormLayout()
        box.addLayout(form)
        self.solutions = QComboBox()
        self.target = QComboBox()
        form.addRow('Target',self.target)
        self.target.activated.connect(self.choose_target)
        form.addRow('Surface',self.solutions)
        self.profile = QComboBox()
        self.profile.addItems([*PRESETS,'Custom'])
        self.profile.setCurrentText('Standard')
        form.addRow('Opening',self.profile)
        self.fields = []
        for name,value in [('Width',64),('Height',112),('Offset',0)]:
            field = QSpinBox()
            field.setRange(-512 if not value else 1,1024)
            field.setValue(value)
            field.valueChanged.connect(self.edited)
            self.fields.append(field)
            form.addRow(name,field)
        self.profile.activated.connect(self.preset)
        self.solutions.activated.connect(self.preview)
        self.info = QLabel()
        box.addWidget(self.info)
        box.addWidget(QPushButton('Frame connection',clicked=self.frame_pair))
        for name,fn in [('Check selection',lambda:self.check(False)),('Full check',lambda:self.check(True))]:
            box.addWidget(QPushButton(name,clicked=fn))
        self.issues = QComboBox()
        self.issues.setAccessibleName('Connection diagnostics')
        box.addWidget(self.issues)
        self.detail = QLabel()
        box.addWidget(self.detail)
        self.issues.currentTextChanged.connect(self.detail.setText)
        box.addWidget(QPushButton('Locate / Review',clicked=self.locate))
        box.addWidget(QPushButton('Edit Connection',clicked=w.edit_connection_action.trigger))
        self.accept_button = QPushButton('Accept',clicked=self.commit)
        for b in (QPushButton('Preview',clicked=self.preview),QPushButton('Cancel',clicked=self.reject),self.accept_button):
            box.addWidget(b)
        box.addWidget(self.status)
        self.finished.connect(self.cleanup)

    def start(self):
        self.v.draft = self
        self.w.selection.changed.connect(self.detect)
        self.w.grid.changed.connect(self.grid_changed)
        self.w.document.content_changed.connect(self.stale)
        self.w.document.project_changed.connect(self.reject)
        self.detect()
        if self.token:
            self.frame_pair()

    def grid_changed(self,*_):
        self.detect(preferred=self.target.currentData())

    def frame_pair(self):
        if not self.ids:
            return
        world = self.w.document.project.semantic_world
        bounds = QPolygonF([QPointF(*pt) for k in self.ids for pt in world.get(k).footprint]).boundingRect()
        self.v._fit_rect(bounds.adjusted(-72,-72,72,72))

    def choose_target(self,*_):
        self.detect(preferred=self.target.currentData())
        self.frame_pair()

    def stale(self,*_):
        self.issues.clear()
        self.ids = None
        self.target.clear()
        self.solutions.clear()
        self.info.clear()
        self.clear()
        self.status.setText('Unchecked · review again.')

    def clear(self):
        self.delay.stop()
        self.token = None
        self.accept_button.setEnabled(False)
        self.v.viewport().update()

    def edited(self,*_):
        self.profile.setCurrentText('Custom')
        self.clear()
        if self.ids:
            self.status.setText('Updating preview…')
            self.delay.start()

    def preset(self,*_):
        name = self.profile.currentText()
        if name in PRESETS:
            for field,value in zip(self.fields,PRESETS[name]):
                field.setValue(value)
            self.profile.setCurrentText(name)
        self.preview()

    def check(self,full):
        self.issues.clear()
        p = self.w.document.project
        for level,text,ids in inspect(p,None if full else self.w.selection.selected_ids):
            names = ' / '.join(next((o.name for o in p.semantic_world.objects if o.id==k),k) for k in ids)
            self.issues.addItem(f'{level} · {names} · {text}',ids)
        if not self.issues.count():
            self.detail.setText('No findings in this scope.')

    def locate(self):
        ids = self.issues.currentData()
        if ids:
            if not set(ids).issubset({o.id for o in self.w.document.project.semantic_world.objects}):
                self.status.setText('Inspect physical objects in Build.')
                return
            self.w.selection.set_selection(ids)
            poly = QPolygonF([QPointF(*a) for k in ids for a in self.w.document.project.semantic_world.get(k).footprint])
            self.v._fit_rect(poly.boundingRect().adjusted(-64,-64,64,64))

    def detect(self,*_,preferred=None):
        self.target.clear()
        for field in self.fields:
            field.setSingleStep(max(1,int(self.w.grid.value)))
        self.clear()
        self.solutions.clear()
        self.ids = None
        self.info.clear()
        self.status.setToolTip('')
        self.status.setText('Select a Room or Corridor to preview a connection.')
        p = self.w.document.project
        objs = [o for o in p.semantic_world.objects if o.id in self.w.selection.selected_ids]
        single = len(objs)==len(self.w.selection.selected_ids)==1
        if single and objs[0].kind in ('ROOM','CORRIDOR'):
            origin = objs[0]
            pairs = [(origin,o) if origin.kind=='ROOM' else (o,origin)
                     for o in p.semantic_world.objects
                     if o.kind in ('ROOM','CORRIDOR') and o.kind!=origin.kind
                     and o.deck_id==origin.deck_id and not o.generated_object_ids]
        elif len(self.w.selection.selected_ids)==2 and sorted(o.kind for o in objs)==['CORRIDOR','ROOM']:
            pairs = [tuple(sorted(objs,key=lambda o:o.kind,reverse=True))]
        else:
            return
        ranked = []
        reason = 'Select another Room or Corridor on the same Deck.'
        for r,c in pairs:
            try:
                moves = options(r,c,self.w.grid.value)
            except ValueError as exc:
                reason = str(exc)
                continue
            target = r if single and origin is c else c
            key = (moves[0].gap,moves[0].cost) if moves else (float('inf'),0)
            ranked.append((key,target.id,target.name,r,c,moves))
        ranked.sort(key=lambda row:row[:2])
        for _,key,name,r,c,moves in ranked:
            self.target.addItem(name,key)
        self.target.setEnabled(self.target.count()>1)
        if not ranked:
            self.status.setText(reason)
            return
        first = None
        # Try alternatives by gap across targets, without scanning on pointer moves.
        trials = sorted((move.gap,move.cost,i,j) for i,row in enumerate(ranked)
                        if preferred is None or row[1]==preferred
                        for j,move in enumerate(row[-1]))
        def show(i,j):
            _,_,_,r,c,moves = ranked[i]
            self.target.setCurrentIndex(i)
            self.ids = r.id,c.id
            self.solutions.clear()
            for move in moves:
                self.solutions.addItem(f'{move.solution} · wall {move.wall+1}',move)
            self.solutions.setCurrentIndex(j)
            self.preview()
        # Bound automatic dry-runs. Other destinations remain selectable.
        for _,_,i,j in trials[:8]:
            show(i,j)
            if self.token:
                return
            if first is None:
                first = (i,j)
        if first:
            if len(trials)>1:
                show(*first)
        else:
            show(max(0,self.target.findData(preferred)),0)

    def args(self):
        return (*self.ids,self.solutions.currentData(),self.w.grid.value,*(x.value() for x in self.fields))

    def preview(self,*_):
        self.clear()
        self.info.clear()
        self.status.setToolTip('')
        if not self.ids:
            self.status.setText('Select a Room or Corridor to preview a connection.')
            return
        if not self.solutions.count():
            self.status.setText('No full passage. Align both sides with one wall or narrow the corridor.')
            if self.ids:
                world = self.w.document.project.semantic_world
                room,corridor = (world.get(k) for k in self.ids)
                for step in (8,4,2,1):
                    if step < self.w.grid.value and options(room,corridor,step):
                        self.status.setText(f'End points miss Grid {self.w.grid.value:g}. Try Grid {step} and preview again.')
                        break
            return
        p = self.w.document.project
        try:
            _,record = prepare(p,*self.args())
        except ValueError as exc:
            self.status.setText(str(exc)[:160])
            return
        choice = self.solutions.currentData()
        room,corridor = (p.semantic_world.get(k) for k in self.ids)
        self.info.setText(f'{corridor.name} → {room.name} · End {choice.edge+1} → wall {choice.wall+1} · gap {choice.gap:.1f} u. Room outline preserved.')
        if record['defaults']:
            self.info.setText(self.info.text()+' Accept applies: ' + ' / '.join(record['defaults']))
            self.status.setToolTip(self.info.text())
        self.token = revision(p),self.args(),record
        self.status.setText(f"Clear · {record['angle']:.1f}° · {record['width']} × {record['height']}")
        if record['defaults']:
            self.status.setText(self.status.text()+' · Review defaults above before Accept.')
        self.accept_button.setEnabled(True)
        self.v.viewport().update()

    def paint(self,painter):
        if self.token:
            _,args,record = self.token
            painter.save()
            painter.setPen(QPen(QColor('#FF64C8'),0,Qt.PenStyle.DashLine))
            original = self.w.document.project.semantic_world.get(args[1]).footprint
            before,after = QPainterPath(),QPainterPath()
            for path,points in ((before,original),(after,args[2].points)):
                path.addPolygon(QPolygonF([QPointF(*point) for point in points]))
                path.closeSubpath()
            painter.fillPath(after.subtracted(before),QColor(255,100,200,105))
            painter.fillPath(before.subtracted(after),QColor(255,110,80,140))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(after)
            pen = QPen(QColor('#42D9D0'),5)
            pen.setCosmetic(True)
            painter.setPen(pen)
            painter.drawLine(*(QPointF(*p) for p in record['opening_line']))
            painter.restore()

    def commit(self):
        def command(p):
            if not self.token or self.token[:2]!=(revision(p),self.args()):
                raise ValueError('Stale preview.')
            staged,_ = prepare(p,*self.args())
            cmd = InsertDraft(p,staged,self.w.document.notify_content_changed)
            cmd.setText('Connect SVG corridor')
            return cmd
        try:
            self.w.document.push_prepared(command)
        except (ValueError,RuntimeError) as exc:
            self.clear()
            self.status.setText(str(exc))
            return
        self.accept()

    def cleanup(self,*_):
        self.v.draft = None
        self.clear()
        self.w.selection.changed.disconnect(self.detect)
        self.w.grid.changed.disconnect(self.grid_changed)
        self.w.document.content_changed.disconnect(self.stale)
        self.w.document.project_changed.disconnect(self.reject)
        if not self.result() and self.w.document.project is self.initial_project:
            transform,center,ids = self.initial
            self.v.setTransform(transform)
            self.v.centerOn(center)
            self.w.selection.set_selection(ids)
