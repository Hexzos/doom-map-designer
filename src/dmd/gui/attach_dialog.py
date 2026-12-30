"""Viewport port picker and inspector for horizontal construction."""
from PySide6.QtCore import QTimer,Qt,QRectF
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog,QComboBox,QSpinBox,QPushButton,QVBoxLayout,QFormLayout,QLabel
from dmd.project.xyz import revision
from dmd.project.placement_context import WorkingPlane
from .commands.vertical import caps,levels,SHAFTS,FLIGHTS
from .commands.attach import Module,ROOMS,PROFILES,ROUTES,STYLES,ports,plan
from .commands.physical_commands import GeneratePhysicalGeometryCommand


class AttachDialog(QDialog):
    def __init__(self,w,link):
        super().__init__(w)
        self.w,self.v,self.link=w,w.construction.view,link
        self.setWindowTitle('Attach module' if link else 'Parametric room')
        self.owner=self.side=self.token=self.end=None
        self.parts=[]
        self.origin=(0,0,0)
        self.available=[]
        box=QVBoxLayout(self)
        box.addWidget(QLabel('Click a room, then a wall or +Z ceiling / -Z floor. Red means blocked. Magenta is preview.'
                             if link else 'Click the grid to place the near corner. Sizes are interior.'))
        form=QFormLayout()
        box.addLayout(form)
        def combo(label,items,initial=0):
            c=QComboBox()
            c.addItems(list(items))
            c.setCurrentIndex(initial)
            form.addRow(label,c)
            return c
        def spin(label,value):
            field=QSpinBox()
            field.setRange(0,4096)
            field.setSingleStep(max(1,int(w.grid.value)))
            field.setValue(value)
            form.addRow(label,field)
            return field
        if link:
            self.existing=combo('Target',['New room','Existing room'])
            self.level=combo('Connector',['Horizontal',*SHAFTS,*FLIGHTS])
            self.rise=spin('Level change',128)
            self.down=combo('Travel',['Up','Down'])
            self.shaft_width=spin('Clear width',96)
            self.depth=spin('Clear depth',96)
            self.spacing=spin('Floor spacing',320)
            self.casing=spin('Link shell',16)
            self.flight=spin('Run per flight',320)
            self.riser=spin('Step height',16)
            self.landing=spin('Landing size',160)
            self.destination=combo('Target Deck',['Same Deck',*[d.name for d in w.document.project.decks]])
            def level_controls():
                name=self.level.currentText()
                shaft=name in SHAFTS
                flight=name in FLIGHTS
                for field in (self.shaft_width,self.depth,self.spacing):form.setRowVisible(field,shaft)
                for field in (self.rise,self.down,self.flight):form.setRowVisible(field,flight)
                form.setRowVisible(self.riser,'stair' in name)
                form.setRowVisible(self.landing,name.startswith(('L ','U ')))
                for field in (self.casing,self.destination):form.setRowVisible(field,shaft or flight)
                form.setRowVisible(self.profile,not shaft)
                for field in (self.existing,self.route,self.run):form.setRowVisible(field,not shaft and not flight)
                if shaft or flight:
                    form.setRowVisible(self.existing,True)
                    self.route.setCurrentIndex(0)
                    if self.existing.currentIndex():
                        for field in (self.spacing,self.flight,self.rise,self.down,self.destination):form.setRowVisible(field,False)
                    for field in (self.route,self.run):form.setRowVisible(field,False)
                else:update_route()
            self.route=combo('Route',ROUTES)
            self.profile=combo('Passage',[f'{k} {x} x {z}' for k,(x,z) in PROFILES.items()],1)
            self.run=spin('Run per leg',128)
            self.bends=[]
            for i in range(6):
                self.bends.append(tuple(spin(f'Bend {i+1} {s}',n) for s,n in [('X',128),('Y',128),('height',160),('incoming run',128)]))
            def update_route():
                for i,row in enumerate(self.bends):
                    for field in row:
                        form.setRowVisible(field,i+1<len(ROUTES[self.route.currentText()]))
                form.setRowVisible(self.run,self.route.currentText()!='Coupler' and not self.existing.currentIndex())
                if hasattr(self,'dims'):
                    for field in (self.preset,*self.dims,self.wall,self.turn,self.shape,self.radius):
                        form.setRowVisible(field,not self.existing.currentIndex() and (field!=self.radius or bool(self.shape.currentIndex())))
                    for row in self.bends[:len(ROUTES[self.route.currentText()])-1]:
                        row[-1].setEnabled(True)
                    if self.existing.currentIndex() and len(ROUTES[self.route.currentText()])>1:
                        self.bends[len(ROUTES[self.route.currentText()])-2][-1].setEnabled(False)
            self.route.currentIndexChanged.connect(update_route)
            update_route()
        self.preset=combo('Destination',list(ROOMS)+['Custom'],2)
        self.dims=[spin(label,n) for label,n in zip(('Width X','Depth Y','Height'),ROOMS['Standard'])]
        self.preset.currentTextChanged.connect(self.resize_room)
        for field in self.dims:
            field.valueChanged.connect(self.check_custom)
        self.wall=spin('Shell',16)
        self.turn=combo('Rotate',['0','90','180','270'])
        self.shape=combo('Corners',['Square','Bevel','Two facets'])
        self.radius=spin('Corner cut',64)
        self.shape.currentIndexChanged.connect(lambda i:form.setRowVisible(self.radius,bool(i)))
        form.setRowVisible(self.radius,False)
        if link:
            self.level.currentIndexChanged.connect(level_controls)
            level_controls()
            self.existing.currentIndexChanged.connect(self.target_changed)
            self.existing.currentIndexChanged.connect(update_route)
            self.existing.currentIndexChanged.connect(level_controls)
        from .preview_controls import Handles
        self.handles = None if link else Handles(self,form)
        if not link and type(self) is AttachDialog:
            advanced=QPushButton('Advanced · shell and corners')
            advanced.setCheckable(True)
            box.addWidget(advanced)
            def show_advanced(*_):
                for field in (self.wall,self.shape):
                    form.setRowVisible(field,advanced.isChecked())
                form.setRowVisible(self.radius,advanced.isChecked() and bool(self.shape.currentIndex()))
            advanced.toggled.connect(show_advanced)
            self.shape.currentIndexChanged.connect(show_advanced)
            show_advanced()
        self.component=QLabel('Destination')
        box.insertWidget(1,self.component)
        frame=QPushButton('Frame Preview')
        frame.clicked.connect(self.frame_preview)
        box.insertWidget(2,frame)
        self.status=QLabel()
        box.addWidget(self.status)
        for title,fn in [('Preview',self.preview),('Cancel',self.reject),('Accept',self.commit)]:
            b=QPushButton(title)
            box.addWidget(b)
            b.clicked.connect(fn)
        self.accept_button=b
        self.timer=QTimer(self,singleShot=True,interval=150 if link else 0)
        self.timer.timeout.connect(self.preview)
        for field in self.findChildren(QSpinBox):
            field.valueChanged.connect(self.schedule)
        for c in self.findChildren(QComboBox):
            c.currentIndexChanged.connect(self.schedule)
        self.finished.connect(self.cleanup)
        w.document.content_changed.connect(self.reset)
        w.document.project_changed.connect(self.reject)
        w.grid.changed.connect(self.reset)

    def check_custom(self):
        if not getattr(self,'loading',False):
            self.preset.setCurrentText('Custom')

    def resize_room(self,name):
        if name not in ROOMS:return
        self.loading=True
        for field,n in zip(self.dims,ROOMS[name]):
            field.setValue(n)
        self.loading=False

    def target_changed(self):
        self.end=None
        self.side=None

    def frame_preview(self):
        if not self.token:return
        pts=[p for wire in self.token[1].wireframes for p in wire.vertices]
        bounds=tuple(fn(axis) for fn in (min,max) for axis in zip(*pts))
        bounds=tuple(n+(-80 if i<3 else 80) for i,n in enumerate(bounds))
        v=self.v
        if v.view_mode.name=='ORBITAL':v._frame_orbit(bounds)
        elif v.view_mode.name=='PERSPECTIVE':v._frame_perspective(bounds)
        elif v.view_mode.name=='FREE':v.navigation.free.frame_bounds(bounds)
        else:
            self.status.setText('Use Orbital or Perspective to frame the preview.')
            return
        v.update()

    def badges(self):
        for name,pt,field in self.parts:
            q=self.v._project(pt)
            if q is not None:yield name,QRectF(q.x()-37,q.y()-11,74,22),field

    def start(self):
        self.v.attach_tool=self
        if self.handles:
            self.handles.sync()
        ids=self.w.selection.selected_ids
        if self.link and len(ids)==1:
            self.owner=next(iter(ids))
        self.preview()

    def cleanup(self):
        self.timer.stop()
        if getattr(self.v,'attach_tool',None) is self:
            self.v.attach_tool=None
            self.v.set_generation_preview(None)
            self.v.update()

    def reset(self):
        if getattr(self.v,'attach_tool',None) is not self:return
        self.timer.stop()
        self.status.setStyleSheet("")
        self.available=[]
        self.parts=[]
        self.token=None
        self.accept_button.setEnabled(False)
        self.v.set_generation_preview(None)
        self.v.update()
        self.status.setText('STALE: preview again to check placement.')

    def schedule(self):
        self.reset()
        self.timer.start()
        self.status.setText("Checking placement…")

    def markers(self):
        for port in self.available:
            pt=self.v._project(port.point)
            if pt is not None:
                if port.axis==2:
                    from PySide6.QtCore import QPointF
                    pt=pt+QPointF(24*port.sign,0)
                yield port,QRectF(pt.x()-16,pt.y()-14,32,28)

    def paint(self,painter):
        painter.save()
        for port,rect in self.markers():
            painter.setPen(QColor('#101e28'))
            painter.setBrush(QColor('#ee9286' if port.state!='AVAILABLE' else '#ffc762' if self.side==port.label else '#6ce5d4'))
            painter.drawRoundedRect(rect,6,6)
            painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,port.label)
        painter.setPen(QColor('#ffffff'))
        painter.setBrush(QColor('#263047'))
        for name,rect,_ in self.badges():
            painter.drawRoundedRect(rect,4,4)
            painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,name)
        if self.handles:
            self.handles.paint(painter)
        painter.restore()

    def pick(self,point):
        for name,rect,field in self.badges():
            if rect.contains(point):
                self.component.setText(name+' selected')
                field.setFocus()
                self.w.construction.scroll.ensureWidgetVisible(field)
                return
        if self.link:
            hits=[p for p,r in self.markers() if r.contains(point)]
            if len(hits)>1:
                self.status.setText('Orbit or zoom to separate the markers.')
                return
            if hits:
                if hits[0].axis==2 and self.level.currentText() not in SHAFTS:
                    self.level.setCurrentText('Vertical shaft')
                elif hits[0].axis!=2 and self.level.currentText() in SHAFTS:
                    self.level.setCurrentIndex(0)
                if self.existing.currentIndex() and self.side and hits[0].owner!=self.owner:
                    self.end=hits[0]
                else:
                    self.side=hits[0].label
                    self.end=None
            else:
                hit=self.v._exact_hit(point,unique=True)
                if hit and self.existing.currentIndex() and self.side and hit[2]!=self.owner:
                    self.end=None
                    self.reset()
                    try:
                        clear=list(PROFILES.values())[self.profile.currentIndex()]
                        if self.level.currentText() in SHAFTS:
                            self.available=list(caps(self.w.document.project,hit[2],(self.shaft_width.value(),self.depth.value()),self.w.grid.value))
                        else:self.available=list(ports(self.w.document.project,hit[2],clear,self.w.grid.value))
                        self.status.setText('Click the receiving wall.' if self.available else 'No free receiving wall.')
                    except ValueError as exc:self.status.setText(str(exc))
                    self.v.update()
                    return
                self.end=None
                self.owner=hit[2] if hit else None
                self.side=None
        else:
            try:
                self.origin=WorkingPlane(2,self.origin[2]).intersect(self.v._camera_ray(point),self.w.grid.quantize)
                self.handles.sync()
            except ValueError as exc:
                self.reset()
                self.status.setText(str(exc))
                return
        self.preview()

    def calculate(self,p):
        g=self.w.grid.value
        port=None
        overrides=[]
        route,run='Straight',128
        deck=p.editor_state.get('active_deck_id')
        if deck not in [d.id for d in p.decks]:
            deck=p.decks[0].id if p.decks else 'default'
        style=STYLES[0]
        shape=0
        self.detail=''
        if self.link:
            if not self.owner:raise ValueError('Click a built room to show available walls.')
            clear=list(PROFILES.values())[self.profile.currentIndex()]
            self.available=list(ports(p,self.owner,clear,g))
            if not self.existing.currentIndex() or self.level.currentText() in SHAFTS:
                try:
                    self.available.extend(list(caps(p,self.owner,(self.shaft_width.value(),self.depth.value()),g)))
                except ValueError as exc:
                    if self.level.currentText() in SHAFTS:raise ValueError('INCOMPATIBLE: '+str(exc)) from exc
            if not self.available:raise ValueError('No free support fits. Try a smaller passage.')
            port=next((a for a in self.available if a.label==self.side),None)
            if not port:
                free={a.label for a in self.available}
                blocked=', '.join(sorted({'+X','-X','+Y','-Y'}-free))
                info=' '.join(a.label+' '+a.state for a in self.available if a.axis==2)
                if blocked:
                    from .commands.vertical import inspect
                    try:
                        walls=inspect(p,self.owner)[2]
                        for label in blocked.split(', '):
                            key=('XY'.index(label[1]),int(label[0]=='+'))
                            info+=' '+label+(' INSUFFICIENT_CLEARANCE' if key in walls else ' OCCUPIED')
                    except ValueError:info+=' INCOMPATIBLE: '+blocked
                raise ValueError('Pick a marked port. '+info)
            if port.state!='AVAILABLE':raise ValueError(port.state+' '+port.label+': '+port.diagnostic)
            if self.existing.currentIndex() and not self.end:
                raise ValueError('Click the second room, then its receiving wall.')
            deck=port.deck
            route,run=self.route.currentText(),self.run.value()
            for row in self.bends[:len(ROUTES[route])-1]:
                x,y,h,r=(f.value() for f in row)
                overrides.append((Module(x,y,h,style=style),r))
        shape=self.shape.currentIndex()
        m=Module(*(f.value() for f in self.dims),self.wall.value(),
                 self.radius.value() if shape else 0,max(1,shape),style)
        if self.link and self.existing.currentIndex() and not self.level.currentIndex() and len(ROUTES[route])==1:
            self.detail='Existing walls fixed. Passage length follows the gap.'
        if self.link and self.level.currentIndex():
            from math import hypot, degrees, atan2
            kind=self.level.currentText()
            target=self.destination.currentIndex()
            target_deck=p.decks[target-1].id if target else deck
            shaft=kind in SHAFTS
            dz=self.spacing.value()*port.sign if shaft else self.rise.value()*(-1 if self.down.currentIndex() else 1)
            result=levels(p,g,m,port,kind,dz,self.flight.value(),self.casing.value(),
                          self.riser.value(),target_deck,
                          self.w.generation.reservations() if hasattr(self.w,'generation') else None,
                          self.landing.value(),self.turn.currentIndex()*90,self.end)
            if self.end:
                dz=self.end.base-port.base
                deck=self.end.deck
            self.detail=f'AVAILABLE {port.label} | Z {port.point[2]:g} | Deck {deck} | rise {dz:+g} | clear {port.clear[0]} x {port.clear[1]}'
            if shaft:self.detail+=' | Open drop. No lift or player traversal.'
            else:
                legs=2 if kind.startswith(('L ','U ')) else 1
                h=abs(dz)/legs
                length=(abs(self.end.point[port.axis]-port.point[port.axis]) if self.end else self.flight.value())-64
                self.detail+=f' | flight {length} + 64 flat | slope {100*h/length:.1f}% ({degrees(atan2(h,length)):.1f} deg) | line {hypot(length,h):.1f}'
                if 'stair' in kind:self.detail+=f' | tread {length*self.riser.value()/h:g}'
            self.detail+=f' | shell {self.casing.value()}'
            return result
        if self.link and port.axis==2:raise ValueError('Choose a shaft or pick a wall.')
        origin=self.origin
        if not self.link:
            width,depth=m.size(g)
            dx,dy=((0,0),(-depth,0),(-width,-depth),(0,-width))[self.turn.currentIndex()]
            origin=(origin[0]+dx,origin[1]+dy,origin[2])
        result=plan(p,g,m,deck,origin,port,route,run,90*self.turn.currentIndex(),
                    overrides,self.w.generation.reservations() if hasattr(self.w,'generation') else None,self.end)
        groups=result[0].physical_world.objects[len(p.physical_world.objects):]
        from dmd.project.generative_spatial import ProjectSpatialGeometry
        geo=ProjectSpatialGeometry()
        self.parts=[]
        for j,obj in enumerate(groups):
            verts=[pt for b in obj.brushes for pt in geo.vertices(b)]
            centre=tuple((min(axis)+max(axis))/2 for axis in zip(*verts))
            i=j//2
            if j%2 or self.end and j==len(groups)-1:
                field=self.profile if self.end and i>=len(overrides)-1 else self.bends[i][-1] if i<len(overrides) else self.run
                if route=='Coupler':field=self.profile
                name=f'Leg {i+1}'
            elif i<len(overrides):
                field=self.bends[i][0]
                name=f'Bend {i+1}'
            else:
                field=self.dims[0]
                name='Room'
            self.parts.append((name,centre,field))
        return result

    def preview(self):
        if getattr(self.v,'attach_tool',None) is not self:return
        self.reset()
        p=self.w.document.project
        try:
            frame=self.calculate(p)[3]
            self.token=(revision(p),frame)
            self.v.set_generation_preview(frame)
            self.accept_button.setEnabled(True)
            text='Ready. Click a label to edit. Accept installs one undo step.'
            if self.handles:
                self.handles.sync()
                if self.handles.enabled():
                    text=f'Ready · Grid {self.w.grid.value} · Drag X/Y/Z or click ↻ for 90°. Contact allowed, no overlap.'
            if self.link and self.route.currentText().startswith('Diagonal'):
                width=list(PROFILES.values())[self.profile.currentIndex()][0]
                text=f'45 degree run: {width/2**0.5:.1f} perpendicular clearance. Cardinal ends: {width}.'
            self.status.setText(self.detail or text)
        except (ValueError,RuntimeError) as exc:
            self.status.setText(str(exc))
        if self.handles and self.handles.enabled():
            self.status.setStyleSheet("color:#76e1c2" if self.token else "color:#ff9985")
            if self.token:
                pts=[v for wire in frame.wireframes for v in wire.vertices]
                span=' × '.join(f'{max(a)-min(a):g}' for a in zip(*pts))
                self.status.setText(f'{span} · Grid {self.w.grid.value} · Margin 0 (touch only). Drag XYZ. ↻ turns 90°.')
        self.v.update()

    def commit(self):
        token=self.token
        if not token:return
        def prepare(p):
            staged,proposal,result,frame,_=self.calculate(p)
            if token!=(revision(p),frame):raise ValueError('Context changed. Preview again.')
            return GeneratePhysicalGeometryCommand.from_prepared(p,proposal,staged,result)
        try:
            self.w.document.push_prepared(prepare)
        except (ValueError,RuntimeError) as exc:
            self.reset()
            self.status.setText(str(exc))
            return
        self.accept()
