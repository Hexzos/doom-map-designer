"""Local editing in the existing Design foreground and construction inspector."""
from PySide6.QtCore import QEvent, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPen, QPolygonF
from PySide6.QtWidgets import QComboBox, QDialog, QFormLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout
from dmd.project.local_connection import Edit, axis, contact, neighbours, source, stage, revision
from dmd.project.adaptive import PRESETS
from .commands.physical_commands import GeneratePhysicalGeometryCommand


class LocalEditor(QDialog):
    fingerprint=staticmethod(revision)
    local_edit = True
    design = True
    optional_preflight = True

    def __init__(self,w,ids):
        super().__init__(w)
        self.setWindowTitle('Edit Connection')
        self.w,self.v=w,w.workspace.views['SVG']
        self.origin=w.document.project
        self.initial=(self.v.transform(),self.v.mapToScene(self.v.viewport().rect().center()),ids)
        self.timer=QTimer(self,singleShot=True,interval=220)
        self.timer.timeout.connect(self.preview)
        self.token=self.drag=self.frame=None
        self.status=QLabel()
        box=QVBoxLayout(self)
        self.title=QLabel()
        box.addWidget(self.title)
        form=QFormLayout()
        box.addLayout(form)
        self.op,self.room,self.end,self.anchor,self.profile=[QComboBox() for _ in range(5)]
        self.anchor.addItems(['Center','Left','Right'])
        self.end.addItems(['Start','End'])
        self.end.setCurrentIndex(1)
        self.profile.addItems(['Custom',*PRESETS])
        self.values=[]
        self.amount,self.height_field,self.offset=[QSpinBox() for _ in range(3)]
        for widget in (self.amount,self.height_field,self.offset):
            widget.setRange(-8192,8192)
            widget.setSuffix(' u')
            widget.valueChanged.connect(self.schedule)
        self.amount_label=QLabel('Distance')
        for caption,widget in [('Edit',self.op),('Room',self.room),('End',self.end),
                ('Anchor',self.anchor),('Profile',self.profile),(self.amount_label,self.amount),
                ('Height',self.height_field),('Offset',self.offset)]:
            form.addRow(caption,widget)
        self.form=form
        self.impact=QLabel()
        box.addWidget(self.impact)
        box.addWidget(QPushButton('Frame preview',clicked=self.focus_preview))
        self.accept_button=QPushButton('Accept',clicked=self.commit)
        for b in (QPushButton('Preview',clicked=self.preview),QPushButton('Cancel',clicked=self.reject),self.accept_button):
            box.addWidget(b)
        box.addWidget(self.status)
        self.finished.connect(self.cleanup)
        self.op.activated.connect(self.configure)
        self.room.activated.connect(self.configure)
        self.end.activated.connect(self.schedule)
        self.anchor.activated.connect(self.schedule)
        self.profile.activated.connect(self.preset)

    def start(self):
        self.v.draft=self
        self.v.viewport().installEventFilter(self)
        self.v.installEventFilter(self)
        self.w.selection.changed.connect(self.selection_changed)
        self.w.grid.changed.connect(self.grid_changed)
        self.w.document.content_changed.connect(self.stale)
        self.w.document.project_changed.connect(self.reject)
        self.load(self.initial[2])

    def selection_changed(self,*_):
        self.load(self.w.selection.selected_ids)

    def grid_changed(self,*_):
        for widget in (self.amount,self.height_field,self.offset):
            widget.setSingleStep(max(1,int(self.w.grid.value)))
        self.schedule()

    def load(self,ids):
        self.stale()
        self.op.clear()
        self.room.clear()
        self.frame=None
        self.title.setText('Select one Room or Corridor in Design.')
        try:
            c,r=source(self.origin,ids)
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.cid=c.id
        near=neighbours(self.origin,c)
        rooms=[o for o in near if o.kind=='ROOM']
        self.title.setText(c.name+' · '+('SVG + built brushes' if c.generated_object_ids else 'SVG only'))
        for obj in rooms:
            self.room.addItem(obj.name,obj.id)
        if r:
            self.room.setCurrentIndex(self.room.findData(r.id))
        try:
            self.frame=axis(c)
        except ValueError:
            pass
        if any(o.kind=='CORRIDOR' for o in near):
            self.op.addItem('Merge')
        else:
            if self.frame:
                if r:
                    self.op.addItem('Move room')
                if len(rooms)<2:
                    self.op.addItems(['Extend','Length','Bend'])
                    if rooms:
                        self.end.setCurrentIndex(int(self.side(rooms[0])==0))
                self.op.addItems(['Width','Height','Split','Branch'])
                if rooms:
                    if not r:
                        self.op.addItem('Move room')
                    self.op.addItems(['Disconnect','Remove'])
            if rooms:
                self.op.addItem('Opening')
        if not self.op.count():
            self.status.setText('No supported straight run or known opening.')
            return
        self.grid_changed()
        self.configure()
        self.focus_preview()

    def side(self,r):
        c=self.origin.semantic_world.get(self.cid)
        edge=contact(c,r)
        return int(bool(edge and (self.frame.p not in edge)))

    def configure(self,*_):
        op=self.op.currentText()
        f=self.frame
        self.anchor.setCurrentIndex(1 if op in ('Bend','Branch') else 0)
        self.profile.setCurrentIndex(0)
        for field,on in [(self.room,op in ('Move room','Opening','Disconnect')),
                (self.end,op in ('Extend','Length','Bend')),(self.anchor,op in ('Width','Branch','Bend')),
                (self.amount,op not in ('Remove','Merge')),(self.profile,op=='Opening'),
                (self.height_field,op=='Opening'),(self.offset,op=='Opening')]:
            self.form.setRowVisible(field,on)
        self.amount_label.setText({'Move room':'Move by','Extend':'Change by','Length':'Length',
            'Opening':'Width','Width':'Width','Height':'Height','Split':'Split at',
            'Disconnect':'Gap'}.get(op,'Run'))
        g=max(1,self.w.grid.value)
        c=self.origin.semantic_world.get(self.cid)
        self.height_field.setValue(112)
        self.offset.setValue(0)
        default=64
        if f:
            default={'Width':f.width+2*g,'Height':c.height+g,'Length':f.length+g,
                     'Branch':2*f.width,'Bend':2*f.width,'Split':round(f.length/2/g)*g,
                     'Remove':0,'Merge':0}.get(op,64)
        if op=='Opening':
            owners={self.cid,self.room.currentData()}
            for record in [*self.origin.physical_world.openings,*self.origin.semantic_world.relationships]:
                if {record.get('source_semantic_id',record.get('source_id')),
                    record.get('target_semantic_id',record.get('target_id'))}==owners and 'width' in record:
                    default=record['width']
                    self.height_field.setValue(round(record['height']))
                    self.offset.setValue(round(record.get('offset',0)))
                    break
        self.amount.setValue(round(default))
        self.preview()

    def preset(self,*_):
        name=self.profile.currentText()
        if name in PRESETS:
            width,height=PRESETS[name]
            self.amount.setValue(width)
            self.height_field.setValue(height)
            self.profile.setCurrentText(name)
            self.preview()

    def spec(self):
        return Edit(self.cid,self.op.currentText(),self.amount.value(),self.w.grid.value,
                    self.anchor.currentText(),self.room.currentData(),self.end.currentIndex(),
                    self.height_field.value(),self.offset.value())

    def refresh_overlay(self):
        self.v.viewport().update()

    def stale(self,*_):
        self.timer.stop()
        self.token=self.drag=None
        self.accept_button.setEnabled(False)
        self.impact.clear()
        self.status.setText('Review changes before accepting.')
        self.refresh_overlay()

    def schedule(self,*_):
        drag=self.drag
        self.stale()
        self.drag=drag
        if self.sender() in (self.amount,self.height_field):
            self.profile.setCurrentIndex(0)
        if not drag:
            self.timer.start()

    def preview(self,*_):
        self.stale()
        if not self.op.count():
            return
        e=self.spec()
        try:
            q,openings,keys=stage(self.origin,e)
        except (ValueError,RuntimeError,KeyError) as exc:
            self.status.setText(str(exc)[:165])
            return
        self.token=(self.fingerprint(self.origin),e,q,openings,keys)
        desc='Restore walls and remove corridor' if e.operation=='Remove' else 'Close both exposed ends' if e.operation=='Disconnect' else e.operation
        self.impact.setText(f'{desc} · {len(openings)} openings · Grid {e.grid:g}')
        if self.frame:
            f=self.frame
            self.impact.setText(self.impact.text()+f'\nOriginal {f.length:g} × {f.width:g} × {self.origin.semantic_world.get(self.cid).height:g}')
        self.status.setText('Preview ready · review before Accept')
        self.accept_button.setEnabled(True)
        self.refresh_overlay()

    def focus_preview(self):
        if not self.op.count():
            return
        keys=self.token[-1] if self.token else {self.cid}
        projects=[self.origin]+([self.token[2]] if self.token else [])
        rect=QPolygonF([QPointF(*p) for proj in projects for obj in proj.semantic_world.objects
                        if obj.id in keys|{self.cid} for p in obj.footprint]).boundingRect()
        self.v._fit_rect(rect.adjusted(-96,-96,96,96))

    def handle(self):
        if not self.op.count():
            return
        e,f=self.spec(),self.frame
        side=e.end
        if e.operation=='Move room':
            side=self.side(self.origin.semantic_world.get(e.room))
        if e.operation=='Opening' and e.room:
            from math import dist
            edge=contact(self.origin.semantic_world.get(self.cid),self.origin.semantic_world.get(e.room))
            if edge:
                a,b=edge
                v=tuple((y-x)/dist(a,b) for x,y in zip(a,b))
                return tuple((x+y)/2+e.offset*t for x,y,t in zip(a,b,v)),v
        if not f:
            return
        if e.operation=='Width':
            direction=-1 if e.anchor=='Left' else 1
            point=f.at(f.length/2, f.width+(e.amount-f.width)/(2 if e.anchor=='Center' else 1) if direction>0 else f.width-e.amount)
            return point,tuple(v*direction*(2 if e.anchor=='Center' else 1) for v in f.across)
        if e.operation=='Split':
            return f.at(e.amount,f.width/2),f.along
        if e.operation in ('Move room','Extend','Length'):
            delta=e.amount-f.length if e.operation=='Length' else e.amount
            return f.at(f.length+delta if side else -delta,f.width/2),tuple(v if side else -v for v in f.along)

    def paint(self,painter):
        painter.save()
        if self.token:
            _,e,q,openings,keys=self.token
            for obj in q.semantic_world.objects:
                if obj.id in keys:
                    painter.setPen(QPen(QColor('#ff64c8'),0,Qt.PenStyle.DashLine))
                    painter.setBrush(QColor(255,100,200,40))
                    painter.drawPolygon(QPolygonF([QPointF(*p) for p in obj.footprint]))
            if e.operation=='Remove':
                painter.setBrush(QColor(255,90,70,130))
                painter.drawPolygon(QPolygonF([QPointF(*p) for p in self.origin.semantic_world.get(e.corridor).footprint]))
            for opening in openings:
                line=opening.get('opening_line')
                if not line:
                    x,y,_,u,v,_=opening['bounds']
                    line=[((x+u)/2,y),((x+u)/2,v)] if opening['contact_axis']=='x' else [(x,(y+v)/2),(u,(y+v)/2)]
                pen=QPen(QColor('#42D9D0'),5)
                pen.setCosmetic(True)
                painter.setPen(pen)
                painter.drawLine(*(QPointF(*p) for p in line))
        h=self.handle()
        if h:
            pt=painter.transform().map(QPointF(*h[0]))
            painter.resetTransform()
            painter.setPen(QPen(QColor('#151e27'),2))
            painter.setBrush(QColor('#ffb547'))
            painter.drawEllipse(pt,12,12)
            painter.drawLine(pt-QPointF(6,0),pt+QPointF(6,0))
            painter.drawLine(pt-QPointF(0,6),pt+QPointF(0,6))
        painter.restore()

    def eventFilter(self,obj,event):
        kind=event.type()
        if kind==QEvent.Type.KeyPress and event.key()==Qt.Key.Key_Escape:
            self.reject()
            return True
        if obj is not self.v.viewport() or kind not in (QEvent.Type.MouseButtonPress,QEvent.Type.MouseMove,QEvent.Type.MouseButtonRelease):
            return False
        pos=event.position().toPoint()
        pt=self.v.mapToScene(pos)
        if kind==QEvent.Type.MouseButtonPress and event.button()==Qt.MouseButton.LeftButton:
            h=self.handle()
            if h and (self.v.mapFromScene(QPointF(*h[0]))-pos).manhattanLength()<=20:
                self.timer.stop()
                field=self.offset if self.op.currentText()=='Opening' else self.amount
                self.drag=(pt,field.value(),h[1],field)
                return True
        if self.drag:
            if kind==QEvent.Type.MouseMove:
                start,n,d,field=self.drag
                delta=pt-start
                g=self.w.grid.value
                field.setValue(round((n+delta.x()*d[0]+delta.y()*d[1])/g)*g)
            elif kind==QEvent.Type.MouseButtonRelease:
                self.preview()
            return True
        return False

    def commit(self):
        def command(p):
            if not self.token or self.token[:2]!=(self.fingerprint(p),self.spec()):
                raise ValueError('Stale connection. Preview again.')
            from .commands.physical_commands import GeneratePhysicalGeometryCommand
            after,_,_=stage(p,self.spec())
            return GeneratePhysicalGeometryCommand.from_prepared(p,None,after,None,self.w.document.notify_content_changed)
        try:
            self.w.document.push_prepared(command)
        except (ValueError,RuntimeError) as exc:
            self.stale()
            self.status.setText(str(exc))
            return
        self.accept()

    def cleanup(self,*_):
        self.stale()
        self.v.draft=None
        self.v.removeEventFilter(self)
        self.v.viewport().removeEventFilter(self)
        self.w.selection.changed.disconnect(self.selection_changed)
        self.w.grid.changed.disconnect(self.grid_changed)
        self.w.document.content_changed.disconnect(self.stale)
        self.w.document.project_changed.disconnect(self.reject)
        if not self.result() and self.w.document.project is self.origin:
            transform,center,ids=self.initial
            self.v.setTransform(transform)
            self.v.centerOn(center)
            self.w.selection.set_selection(ids)
