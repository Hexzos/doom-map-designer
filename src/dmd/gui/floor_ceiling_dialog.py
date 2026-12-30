"""Structural parameters through the existing GenerationController."""
from PySide6.QtWidgets import QDialog,QVBoxLayout,QFormLayout,QLabel,QComboBox,QDoubleSpinBox,QPushButton,QHBoxLayout
from dmd.project.floor_ceiling import FloorCeilingShaping
from dmd.project.structural_replacement import structural_target,is_wall_role
from dmd.core.generative.contracts import SemanticScope


class FloorCeilingDialog(QDialog):
    def __init__(self,window,generator=None):
        super().__init__(window)
        self.window=window;self.controller=window.generation;self.proposal_id=None
        self.definition=(generator or FloorCeilingShaping()).definition
        self.resize_wall=self.definition.id=='dmd.wall_thickness'
        self.wall_mode=self.resize_wall or self.definition.id=='dmd.wall_shaping'
        self.setWindowTitle('Wall Shaping' if self.wall_mode else 'Floor & Ceiling Shaping');self.resize(420,360)
        layout=QVBoxLayout(self)
        description=('3D: magenta = added volume; amber = selected wall piece.\nThe original wall and Openings are retained.\nOperation: inward rectangular projection. Select a jamb or lintel piece for reinforcement.' if self.wall_mode else '3D: magenta = added volume; amber = selected slab.\nThe slab is retained; other components remain unchanged.\nFloor: raised platform. Ceiling: downward rectangular step.')
        if self.resize_wall:
            self.setWindowTitle('Increase Wall Thickness')
            description='Move the entire inside face inward by Depth. Outside face stays fixed. Select a rectangular wall. Accept or Esc.'
        label=QLabel(description)
        label.setWordWrap(True);layout.addWidget(label)
        self.components=QComboBox();layout.addWidget(self.components)
        self.initial_selection=tuple(window.selection.selected_ids)
        self.preview_selection=()
        selected=set(self.initial_selection);p=window.document.project
        groups=[o for o in p.physical_world.objects if o.id in selected or selected.intersection(o.properties.get('brush_ids',[]))]
        if not self.wall_mode and len(groups)==1:
            group=groups[0]
            for bid,role in zip(group.properties.get('brush_ids',[]),group.properties.get('brush_roles',[])):
                compatible=is_wall_role(role) if self.wall_mode else role in ('FLOOR','CEILING')
                if not compatible or (group.id not in selected and bid not in selected):continue
                try:structural_target(p,(group.id,bid))
                except ValueError:continue
                number=group.properties['brush_ids'].index(bid)+1
                self.components.addItem(f'{group.name} / {role} / Component {number}',(group.id,bid))
        form=QFormLayout();layout.addLayout(form);self.fields={}
        for spec in self.definition.parameters:
            field=QDoubleSpinBox();field.setDecimals(3);field.setRange(spec.minimum,spec.maximum);field.setValue(spec.default);field.setSingleStep(window.grid.value)
            form.addRow(spec.name.replace('_',' ').title(),field);self.fields[spec.name]=field;field.valueChanged.connect(self.invalidate)
        self.status=QLabel('Choose the exact wall piece. Horizontal offset follows +X or +Y along the wall; vertical offset starts at its base. Depth points inward. Match the active grid.' if self.wall_mode else 'Choose the exact component. Offsets use slab minimum X/Y; dimensions must match the active grid.')
        self.status.setWordWrap(True);layout.addWidget(self.status)
        actions=QHBoxLayout();layout.addLayout(actions)
        self.preview_button=QPushButton('Preview');self.accept_button=QPushButton('Accept');cancel=QPushButton('Cancel')
        for button in (self.preview_button,self.accept_button,cancel):actions.addWidget(button)
        self.accept_button.setEnabled(False);self.preview_button.setEnabled(self.components.count()>0)
        if not self.components.count():self.status.setText('Select one built Room/Corridor group or an explicit compatible structural Brush. Ambiguous or manually edited selections are unavailable.')
        self.components.currentIndexChanged.connect(self.invalidate)
        self.preview_button.clicked.connect(self.preview);self.accept_button.clicked.connect(self.commit);cancel.clicked.connect(self.reject)
        window.document.content_changed.connect(self.refresh)
        window.document.project_changed.connect(self.invalidate)
        window.grid.changed.connect(self.invalidate)
        if self.wall_mode:
            from dmd.gui.wall_context import WallContext
            window.selection.changed.connect(self.invalidate)
            self.context = WallContext(self)
            self.finished.connect(self.detach)

    def detach(self,*_):
        self.window.document.content_changed.disconnect(self.refresh)
        self.window.document.project_changed.disconnect(self.invalidate)
        self.window.grid.changed.disconnect(self.invalidate)
        self.window.selection.changed.disconnect(self.invalidate)

    def invalidate(self,*args):
        if self.proposal_id:
            self.controller.cancel(self.proposal_id)
            self.status.setText('Preview cleared. Choose a component or update parameters.')
        self.proposal_id=None
        if hasattr(self,'accept_button'):self.accept_button.setEnabled(False)

    def refresh(self,*args):
        if self.wall_mode:
            self.invalidate()
            self.status.setText('Project changed. Recheck the selected wall.')
            return
        if self.proposal_id:
            status=self.controller.session.status(self.proposal_id,self.window.document.project,grid_step=self.window.grid.value)
            self.accept_button.setEnabled(status.ready_for_accept)
            if not status.ready_for_accept:self.status.setText('Project changed. Prepare another Preview.')

    def preview(self):
        if self.wall_mode:self.context.stop()
        self.invalidate()
        if self.wall_mode and self.components.currentIndex()<0:
            self.status.setText('Choose an exact wall first.')
            return
        try:
            selection=self.components.currentData();p=self.window.document.project
            group,_,_=structural_target(p,selection);owner=p.semantic_world.get(group.semantic_object_id)
            if self.wall_mode:
                self.preview_selection=(selection[1],)
                was_busy=self.context.busy
                self.context.busy=True
                try:self.window.selection.set_selection(self.preview_selection)
                finally:self.context.busy=was_busy
            g=self.controller.generate(self.definition.id,self.definition.version,{n:f.value() for n,f in self.fields.items()},scope=SemanticScope.SELECTED,deck_id=owner.deck_id,source_ids=(owner.id,),structural_selection=selection)
            self.proposal_id=g.id;frame=self.controller.preview(g.id)
            if frame is None:
                assessment=self.controller.session.lifecycle.state(g.id)
                from .placement_feedback import preview_error
                raise preview_error(self.window, assessment)
            self.accept_button.setEnabled(True);self.status.setText('Preview valid. Accept creates one Undo entry.')
            if not self.wall_mode:
                self.preview_selection=(selection[1],)
                self.window.selection.set_selection(self.preview_selection)
            if self.wall_mode:
                from dmd.project.wall_shaping import selected_wall
                face=selected_wall(g.origin)[2]
                direction=('+' if face.sign>0 else '-')+'XY'[face.axis]
                self.status.setText(f'{owner.name} / Interior {direction} / Grid {self.window.grid.value} / Preview valid. Accept or Esc.')
            self.window.workspace_actions['3D'].trigger()
            view=self.window.workspace.views['3D'];vertices=[v for w in frame.wireframes+frame.replaced_wireframes for v in w.vertices]
            if not self.window.construction.positioned:
                view._frame_perspective(tuple(min(v[i] for v in vertices) for i in range(3))+tuple(max(v[i] for v in vertices) for i in range(3)))
            view.update()
        except (ValueError,TypeError,KeyError) as exc:self.status.setText(str(exc))

    def commit(self):
        if not self.proposal_id or not self.accept_button.isEnabled():return
        try:
            if self.wall_mode:
                self.context.busy=True
            self.controller.accept(self.proposal_id)
            self.proposal_id=None
            super().accept()
        except (ValueError,RuntimeError,KeyError) as exc:
            self.invalidate()
            self.status.setText(str(exc))

        finally:
            if self.wall_mode:self.context.busy=False

    def reject(self):
        if self.wall_mode and self.context.closed:return
        if self.wall_mode:self.context.busy=True
        self.invalidate()
        if self.preview_selection and tuple(self.window.selection.selected_ids)==self.preview_selection:
            self.window.selection.set_selection(self.initial_selection)
        super().reject()
