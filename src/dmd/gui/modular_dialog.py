"""Build tools sharing the application preview and prepared Undo command."""
from PySide6.QtWidgets import (QDialog,QFormLayout,QComboBox,QSpinBox,QDoubleSpinBox,
    QLineEdit,QLabel,QVBoxLayout,QHBoxLayout,QScrollArea,QWidget,QPushButton)
from dmd.gui.box_array_dialog import selected_array_source
from dmd.gui.commands.physical_commands import GeneratePhysicalGeometryCommand
from dmd.project.modular import Modular
from dmd.project.modular_layout import Layout, LAYOUT_ROUTES, stage_layout, place_layout
from dmd.project.xyz import revision
from dataclasses import asdict
from dmd.core.generative.contracts import SemanticScope, FrozenJSON
from dmd.project.generation_regeneration import regeneration_set


class ModularDialog(QDialog):
    def __init__(self,window):
        super().__init__(window)
        self.window=window
        self.controller=window.generation
        self.hovering=False
        self.token=None
        self.setWindowTitle('Modular architecture')
        self.resize(460,660)
        layout=QVBoxLayout(self)
        self.mode=QComboBox()
        self.mode.addItems(['New assembly','Regenerate selected assembly','New Layout','Regenerate whole layout','Place Layout'])
        layout.addWidget(self.mode)
        self.hint=QLabel()
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        content=QWidget()
        self.form=QFormLayout(content)
        scroll.setWidget(content)
        layout.addWidget(scroll)
        self.fields={}
        def add(key,widget):
            self.fields[key]=widget
            self.form.addRow(key.replace('_',' ').title(),widget)
            signal=widget.currentIndexChanged if isinstance(widget,QComboBox) else widget.textChanged if isinstance(widget,QLineEdit) else widget.valueChanged
            signal.connect(self.invalidate)
        for spec in Modular.definition.parameters:
            if spec.choices:
                field=QComboBox()
                for item in spec.choices:
                    field.addItem(str(item).replace('_',' ').title(),item)
                field.setCurrentIndex(field.findData(spec.default))
            elif spec.value_type is str:
                field=QLineEdit(spec.default)
            else:
                field=QSpinBox() if spec.value_type is int else QDoubleSpinBox()
                field.setRange(spec.minimum,spec.maximum)
                field.setValue(80 if spec.name=='headroom' else spec.default)
                if spec.value_type is float:field.setSingleStep(window.grid.value)
            add(spec.name,field)
        labels = dict(ROOM='Standard room', LINE='+X  East', NORTH='+Y  North', WEST='-X  West', SOUTH='-Y  South')
        for k,items in [('deck',[(d.name,d.id) for d in window.document.project.decks] or [('Default Deck','default')]),('route',[(labels.get(r, r+' route'),r) for r in LAYOUT_ROUTES])]:
            combo=QComboBox()
            for label,value in items:combo.addItem(label,value)
            add(k,combo)
        rotation=QComboBox()
        for angle in (0,90,180,270):
            rotation.addItem(f"{angle}°",angle)
        add("rotation",rotation)
        project=window.document.project
        active=project.editor_state.get("active_deck_id")
        if self.fields["deck"].findData(active)>=0:
            self.fields["deck"].setCurrentIndex(self.fields["deck"].findData(active))
        for k,v in dict(size=160,corridor_width=96,wall=16,room_height=160,corridor_run=128,seed=0).items():
            field=QSpinBox()
            field.setRange(0 if k=='seed' else 1,65536)
            field.setValue(v)
            add(k,field)
        self.passage = QComboBox()
        self.passage.setAccessibleName("Existing passage and room")
        self.form.insertRow(0,"Passage",self.passage)
        self.passage.activated.connect(lambda i:self.pick_passage([i-1] if i else []))
        self.advanced = QPushButton("Advanced coordinates and wall settings")
        self.advanced.setCheckable(True)
        self.advanced.toggled.connect(self.show_coordinates)
        self.form.addRow(self.advanced)
        self.turn = QPushButton("Rotate layout 90 degrees")
        self.turn.clicked.connect(self.rotate_layout)
        layout.insertWidget(2,self.turn)
        self.status=QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        actions=QHBoxLayout()
        layout.addLayout(actions)
        for label,slot in [('Preview',self.preview),('Accept',self.commit),('Cancel',self.reject)]:
            button=QPushButton(label)
            button.clicked.connect(slot)
            actions.addWidget(button)
            if label=='Accept':self.accept_button=button
        self.fields['pattern'].currentIndexChanged.connect(self.refresh)
        self.fields['route'].currentIndexChanged.connect(self.refresh)
        self.mode.currentIndexChanged.connect(self.change_mode)
        window.document.content_changed.connect(self.invalidate)
        window.document.content_changed.connect(self.refresh_passages)
        window.document.project_changed.connect(self.reject)
        window.selection.changed.connect(self.invalidate)
        window.grid.changed.connect(self.invalidate)
        self.refresh()

    def show_coordinates(self,*_):
        if self.mode.currentIndex() in (2,4):
            for key in ("x","y","wall"):
                self.form.setRowVisible(self.fields[key],self.advanced.isChecked())

    def rotate_layout(self):
        field=self.fields['rotation']
        field.setCurrentIndex((field.currentIndex()+1)%4)
        self.window.construction.stop()
        self.preview()

    def access_mode(self):
        return self.mode.currentIndex()==0 and self.fields['pattern'].currentData()=='ACCESS'

    def refresh_passages(self,*_):
        from .opening_markers import passages
        view=self.window.workspace.views['3D']
        if self.window.construction.active not in (None,self):
            return
        from PySide6.QtCore import QSignalBlocker
        blocker=QSignalBlocker(self.passage)
        self.passage.clear()
        self.passage.setToolTip("")
        self.passage.addItem("Choose a numbered passage")
        view.passages=tuple(passages(self.window.document.project,view.visible_decks)) if self.access_mode() else ()
        view.passage_index=-1
        for i,p in enumerate(view.passages):
            self.passage.addItem(f"{i+1}. {p.label}",p)
        view.update()

    def pick_passage(self,indices):
        self.invalidate()
        view=self.window.workspace.views['3D']
        if len(indices)!=1:
            view.passage_index=-1
            self.passage.setCurrentIndex(0)
            self.passage.setToolTip("")
            view.update()
            self.status.setText("Overlapping passages. Choose a number by Deck and height." if indices else
                                "Select a numbered opening. Closed walls cannot receive a frame.")
            return
        i=indices[0]
        record=self.passage.itemData(i+1)
        if record is None or record.index>self.fields['opening'].maximum():
            self.status.setText("Frame unavailable. Choose another opening.")
            return
        self.window.selection.set_selection((record.owner,))
        self.window.construction.positioned=True
        self.fields['opening'].setValue(record.index)
        self.passage.setCurrentIndex(i+1)
        self.passage.setToolTip(record.label)
        view.passage_index=i
        self.window.construction.stop()
        self.preview()
        view.update()

    def change_mode(self,*_):
        from dmd.project.modular_layout import has_site
        if self.mode.currentIndex()==2 and has_site(self.window.document.project):
            self.mode.setCurrentIndex(4)
            return
        self.refresh()
        if self.mode.currentIndex()==3:
            objects=self.window.document.project.semantic_world.objects
            old=objects[0].properties.get('layout') if objects else None
            if old:
                self.fields["rotation"].setCurrentIndex(0)
                for name,value in old.items():
                    key={'width':'corridor_width','height':'room_height','run':'corridor_run','thickness':'wall'}.get(name,name)
                    field=self.fields[key]
                    if isinstance(field,QComboBox):field.setCurrentIndex(field.findData(value))
                    else:field.setValue(value)
                self.hint.setText('Replace the complete unedited layout. Added geometry or manual edits block regeneration.')
        if self.mode.currentIndex()==1:
            try:
                _,data=self.selected_set()
                for key,value in data['parameters'].items():
                    field=self.fields[key]
                    if isinstance(field,QComboBox):field.setCurrentIndex(field.findData(value))
                    elif isinstance(field,QLineEdit):field.setText(value)
                    else:field.setValue(value)
            except ValueError as exc:self.status.setText(str(exc))

    def selected_set(self):
        ids,data=regeneration_set(self.window.document.project,self.window.selection.selected_ids)
        if data['generator_id']!=Modular.definition.id:
            raise ValueError('Select a generated modular group.')
        return ids,data

    def refresh(self,*_):
        self.invalidate()
        kind=self.fields['pattern'].currentData()
        visible=set('pattern x y z width depth height axis material'.split())
        if self.mode.currentIndex()>=2:
            visible=set('deck route seed x y rotation size corridor_width room_height wall corridor_run z'.split())
            route=self.fields['route'].currentData()
            if route=='ROOM':
                visible.difference_update(('seed','corridor_width','corridor_run'))
                hint='One room with closed walls.'
            elif route in ('L','U','Z'):
                hint='One room per turn. Odd seeds mirror the route.'
            else:
                visible.discard('seed')
                hint='A straight corridor joins two rooms.'
            if self.mode.currentIndex()==4:
                hint+=' Move to preview. Click to validate and pin, or enter XYZ. Connect separately.'
            elif self.mode.currentIndex()==2:
                hint+=' Start empty. Use Place Layout to add to an existing project.'
        elif kind=='ACCESS':
            visible=set('pattern opening depth thickness material'.split())
            hint='Select a Room with an existing Opening. Index starts at zero. Depth projects into the Room.'
        elif kind.startswith('OCTAGON'):
            visible=set('pattern x y z width thickness height anchor material'.split())
            hint='Octagon along '+(kind[-1] if '_' in kind else 'Z')+'. Height sets axial length. Use Free. Width is the full span, thickness cuts each corner.'
        elif kind in ('PILLARS','BEAMS'):
            visible.update(('repeat','count','pitch','anchor'))
            hint='World coordinates. Along repeats on the chosen axis. Across repeats perpendicular to it. Pitch is start-to-start.'
        elif kind in ('FRAMES','INDUSTRIAL','TECHNICAL'):
            visible.update(('count','pitch','thickness','passage','headroom'))
            hint='Axis spans the opening. Repeat perpendicular to it. Width includes both posts. Check free passage.'
        else:
            visible.discard('depth')
            visible.add('headroom')
            if kind in ('STAIRS','L_STAIRS','ELEVATED'):visible.update(('rise','run','reverse'))
            if kind in ('WALKWAY','ELEVATED'):visible.add('count')
            if kind in ('WALKWAY','PLATFORM','ELEVATED'):visible.update(('span','thickness'))
            hint='Height is total elevation. Reverse 1 climbs toward negative coordinates. Player defaults need 74 units overhead and steps up to 16.'
        self.turn.setVisible(self.mode.currentIndex() in (2,4))
        self.form.setRowVisible(self.passage,self.access_mode())
        if self.access_mode():
            visible.discard('opening')
            hint='Click a numbered passage to frame it. Markers show existing links through walls, not free sockets.'
        self.refresh_passages()
        for name,field in self.fields.items():self.form.setRowVisible(field,name in visible)
        self.form.setRowVisible(self.advanced,self.mode.currentIndex() in (2,4))
        self.show_coordinates()
        self.hint.setText(hint)

    def invalidate(self,*_):
        if self.hovering:
            self.hovering=False
            self.controller._present()
        view=self.window.workspace.views['3D']
        if self.window.construction.active is self:
            view.layout_origin=None
            view.update()
        if self.token is not None:
            if self.token[0]=='layout':self.controller._present()
            else:self.controller.cancel(self.token[1])
        self.token=None
        self.accept_button.setEnabled(False)
        self.status.clear()

    def values(self):
        return {k:f.currentData() if isinstance(f,QComboBox) else f.text() if isinstance(f,QLineEdit) else f.value() for k,f in self.fields.items()}

    def layout_preview(self,project,spec,reservations):
        from dmd.project.modular_layout import regenerate_layout
        operation={2:stage_layout,3:regenerate_layout,4:place_layout}[self.mode.currentIndex()]
        return operation(project,spec,self.window.grid.value,reservations)

    def layout_snapshot(self,project):
        reservations=self.controller.reservations()
        if reservations is not None:
            reservations=tuple(reservations)
        stamp=(revision(project),self.window.grid.value,self.mode.currentIndex(),
               FrozenJSON.capture([asdict(r) for r in reservations] if reservations is not None else None))
        return reservations,stamp

    def preview(self):
        self.invalidate()
        try:
            project=self.window.document.project
            v=self.values()
            if self.mode.currentIndex()>=2:
                spec=Layout(*(v[k] for k in 'deck route seed x y size corridor_width room_height wall corridor_run z rotation'.split()))
                reservations,stamp=self.layout_snapshot(project)
                staged,_,_,frame=self.layout_preview(project,spec,reservations)
                self.window.workspace.views['3D'].layout_origin=(spec.x,spec.y,spec.z)
                self.token=('layout',spec,stamp,frame)
                for view in self.controller.views:view.set_generation_preview(frame)
            else:
                if self.access_mode():
                    from .opening_markers import passages
                    record=self.passage.currentData()
                    view=self.window.workspace.views['3D']
                    current=tuple(passages(project,view.visible_decks))
                    if (not record or record not in current or record.index!=v['opening']
                            or self.window.selection.selected_ids!=(record.owner,)):
                        raise ValueError("Select a numbered opening in the view or the Passage list.")
                values={s.name:v[s.name] for s in Modular.definition.parameters}
                if self.mode.currentIndex()==1:
                    proposal=self.controller.regenerate_selected(self.selected_set()[0],values)
                else:
                    owner=selected_array_source(project,self.window.selection.selected_ids)
                    proposal=self.controller.generate('dmd.modular','1.0.0',values,scope=SemanticScope.SELECTED,
                        deck_id=owner.deck_id,source_ids=(owner.id,))
                self.token=('assembly',proposal.id)
                frame=self.controller.preview(proposal.id)
                if not frame:
                    from .placement_feedback import preview_error
                    raise preview_error(self.window, self.controller.session.lifecycle.state(proposal.id))
            view=self.window.workspace.views['3D']
            points=[v for wire in frame.wireframes for v in wire.vertices]
            bounds=tuple(f(v[i] for v in points) for f in (min,max) for i in range(3))
            if self.mode.currentIndex()!=4 and not self.window.construction.positioned:
                if view.view_mode.value=='Perspective':view._frame_perspective(bounds)
                elif view.view_mode.value=='Free':view.navigation.free.frame_bounds(bounds)
            view.update()
            message=f'{len(frame.wireframes)} brushes ready for review.'
            if self.mode.currentIndex()>=2:
                n=len(LAYOUT_ROUTES[spec.route])
                size=tuple(bounds[i+3]-bounds[i] for i in range(3))
                message=(f"{n+1} room(s) · {n} corridor(s) · {len(frame.wireframes)} brushes\n"
                         f"{size[0]:g} × {size[1]:g} × {size[2]:g} u · {2*n} internal openings. Ready.")
            if self.mode.currentIndex()<2 and v['pattern'] in ('STAIRS','L_STAIRS','ELEVATED','PLATFORM','WALKWAY','FRAMES','TECHNICAL','INDUSTRIAL'):
                frame=v['pattern'] in ('FRAMES','TECHNICAL','INDUSTRIAL')
                stairs=v['pattern'] in ('STAIRS','L_STAIRS','ELEVATED')
                clear_width=v['width']-(2*v['thickness'] if frame else 0)
                if v['headroom']<74 or (stairs and v['rise']>16) or clear_width<32:
                    message+=' Check player clearance. Standing height 74, width 32, maximum step 16. Traversal unverified.'
            if self.mode.currentIndex()>=2:
                message+=f"  Floor Z {spec.z:g} / {spec.rotation} degrees."
                if n:
                    opening=staged.physical_world.openings[-1]
                    message+=f"  Passage {opening['width']:g} x {opening['height']:g}."
            if self.access_mode():
                message+=" Frame only. The passage remains linked."
            self.status.setText(message)
            self.accept_button.setEnabled(True)
        except (ValueError,TypeError,KeyError,RuntimeError) as exc:
            self.invalidate()
            self.status.setText(str(exc))

    def commit(self):
        if not self.token:return
        token=self.token
        try:
            if token[0]=='layout':
                def prepare(project):
                    reservations,stamp=self.layout_snapshot(project)
                    if stamp!=token[2]:
                        raise ValueError('Layout context changed. Preview again.')
                    staged,proposal,result,frame=self.layout_preview(project,token[1],reservations)
                    if frame!=token[3]:raise ValueError('Layout changed. Preview again.')
                    return GeneratePhysicalGeometryCommand.from_prepared(project,proposal,staged,result)
                self.window.document.push_prepared(prepare)
            else:self.controller.accept(token[1])
            self.invalidate()
            if not self.window.construction.repeat_after(self):
                self.accept()
        except (ValueError,RuntimeError,KeyError,TypeError) as exc:
            self.invalidate()
            self.status.setText(str(exc))

    def reject(self,*_):
        self.invalidate()
        super().reject()
