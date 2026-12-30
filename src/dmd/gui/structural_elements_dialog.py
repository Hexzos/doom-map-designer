"""Small Build tool using the existing generation controller and dialog actions."""
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QDialog,QVBoxLayout,QFormLayout,QHBoxLayout,QWidget,QScrollArea,QLabel,QComboBox,QDoubleSpinBox,QLineEdit,QPushButton
from dmd.gui.box_array_dialog import BoxArrayDialog,selected_array_source
from dmd.project.structural_elements import StructuralElements
from dmd.core.generative.contracts import SemanticScope


class StructuralElementsDialog(BoxArrayDialog):
    # Reuse the lifecycle actions, not Box Array's parameter/layout assumptions.
    def __init__(self,window):
        QDialog.__init__(self,window)
        self.window=window;self.controller=window.generation
        self.proposal_id=None;self.targets=()
        self.setWindowTitle('Structural Elements');self.setWindowModality(Qt.WindowModality.NonModal)
        self.resize(420,620)
        layout=QVBoxLayout(self)
        description=QLabel('Add elements inside the selected Room, Corridor or Solid.\nWorld coordinates; contact is checked against existing brushes. The shell is preserved.')
        description.setWordWrap(True);layout.addWidget(description)
        self.description=description
        self.target=QLabel();self.target.setWordWrap(True);layout.addWidget(self.target)
        self.placement=QComboBox();self.placement.addItems(('World coordinates','On a wall'))
        layout.addWidget(self.placement)
        scroll=QScrollArea();scroll.setWidgetResizable(True);content=QWidget();form=QFormLayout(content)
        self.fields={};self.labels={}
        self.wall_fields={};self.wall_labels={}
        self.wall_components=QComboBox();self.wall_orientation=QComboBox()
        self.wall_orientation.addItem('Horizontal','HORIZONTAL');self.wall_orientation.addItem('Vertical','VERTICAL')
        for name,label,field in (('component','Wall component',self.wall_components),('orientation','Wall orientation',self.wall_orientation)):
            self.wall_fields[name]=field;self.wall_labels[name]=QLabel(label);form.addRow(self.wall_labels[name],field)
            field.currentIndexChanged.connect(self._invalidate)
        for name,label,value in (('length','Length',64),('section','Cross-section width',16),('projection','Depth from wall',16),
                                 ('along','Offset along wall',32),('elevation','Offset above wall base',32)):
            field=QDoubleSpinBox();field.setDecimals(3);field.setRange(0 if name in ('along','elevation') else .001,4096)
            field.setValue(value);field.setSingleStep(window.grid.value);field.valueChanged.connect(self._invalidate)
            self.wall_fields[name]=field;self.wall_labels[name]=QLabel(label);form.addRow(self.wall_labels[name],field)
        names={'width':'Width / span','depth':'Depth / beam width','height':'Height','thickness':'Post / beam thickness',
               'axis':'Beam / frame axis','anchor':'Required contact','x':'World X','y':'World Y','z':'World Z'}
        choice_names={'PILLAR':'Pillar','BEAM':'Beam','FRAME':'Two posts + beam','FREE':'Independent (no support required)',
                      'FLOOR':'Floor (bottom face)','CEILING':'Ceiling (top face)',
                      'WALL_X_MIN':'Wall at X minimum','WALL_X_MAX':'Wall at X maximum',
                      'WALL_Y_MIN':'Wall at Y minimum','WALL_Y_MAX':'Wall at Y maximum'}
        for spec in StructuralElements.definition.parameters:
            if spec.choices:
                field=QComboBox()
                for value in spec.choices:field.addItem(choice_names.get(value,str(value)),value)
                field.setCurrentIndex(field.findData(spec.default))
                field.currentIndexChanged.connect(self._invalidate)
            elif spec.value_type is str:
                field=QLineEdit(spec.default);field.textChanged.connect(self._invalidate)
            else:
                field=QDoubleSpinBox();field.setDecimals(3);field.setRange(spec.minimum,spec.maximum);field.setValue(spec.default)
                field.valueChanged.connect(self._invalidate)
            self.fields[spec.name]=field
            label=QLabel(names.get(spec.name,spec.name.title()));self.labels[spec.name]=label
            form.addRow(label,field)
        scroll.setWidget(content);layout.addWidget(scroll)
        self.status=QLabel();self.status.setWordWrap(True);layout.addWidget(self.status)
        buttons=QHBoxLayout()
        self.preview_button=QPushButton('Preview');self.accept_button=QPushButton('Accept');self.cancel_button=QPushButton('Cancel')
        self.accept_button.setEnabled(False)
        for button in (self.preview_button,self.accept_button,self.cancel_button):buttons.addWidget(button)
        layout.addLayout(buttons)
        self.preview_button.clicked.connect(self.preview);self.accept_button.clicked.connect(self.commit);self.cancel_button.clicked.connect(self.reject)
        self.controller.document.content_changed.connect(self._refresh)
        self.controller.document.project_changed.connect(self._selection_changed)
        self.controller.grid.changed.connect(self._invalidate)
        window.selection.changed.connect(self._selection_changed)
        self.fields['element'].currentIndexChanged.connect(self._kind_changed)
        self.placement.currentIndexChanged.connect(self._kind_changed)
        self._kind_changed();self._selection_changed()

    def _kind_changed(self,*_):
        kind=self.fields['element'].currentData()
        wall=self.placement.currentIndex()==1
        self.description.setText('Place an independent brush against the chosen wall: Horizontal or Vertical. Offsets start at the wall component minimum and base. Use a compatible Grid; the wall is preserved.' if wall else
            'Add elements inside the selected Room, Corridor or Solid.\nWorld coordinates; contact is checked against existing brushes. The shell is preserved.')
        for name,field in self.fields.items():
            visible=not wall or name=='material'
            field.setVisible(visible);self.labels[name].setVisible(visible)
        for name,visible in (('thickness',kind=='FRAME'),('axis',kind!='PILLAR')):
            self.fields[name].setVisible(visible and not wall);self.labels[name].setVisible(visible and not wall)
        for name,field in self.wall_fields.items():
            field.setVisible(wall);self.wall_labels[name].setVisible(wall)
        # No silent dimension/anchor changes; user values remain explicit.
        self._invalidate()

    def parameters(self):
        if self.placement.currentIndex()==1:
            from dmd.project.structural_wall_placement import wall_element_parameters
            selection=self.wall_components.currentData()
            if selection is None:raise ValueError('Select a built Room/Corridor wall component. Wall placement needs a rectangular, unambiguous wall.')
            values=wall_element_parameters(self.controller.document.project,selection,grid_step=self.controller.grid.value,
                orientation=self.wall_orientation.currentData(),
                **{name:self.wall_fields[name].value() for name in ('length','section','projection','along','elevation')})
            values['material']=self.fields['material'].text()
            return values
        return {name:(field.currentData() if isinstance(field,QComboBox) else field.text() if isinstance(field,QLineEdit) else field.value())
                for name,field in self.fields.items()}

    def _selection_changed(self,*_):
        self._invalidate()
        # Refreshing available supports must not schedule a Preview using old fields.
        with QSignalBlocker(self.wall_components):
            self._refresh_supports()

    def _refresh_supports(self):
        self.wall_components.clear()
        try:
            source=selected_array_source(self.controller.document.project,self.window.selection.selected_ids)
            self.target.setText(f'Owner: {source.name} ({source.kind.title()})')
            self.preview_button.setEnabled(True)
            self.status.setText('Choose a support or check the position and press Preview.')
            from dmd.project.structural_replacement import is_wall_role
            selected=set(self.window.selection.selected_ids)
            for obj in self.controller.document.project.physical_world.objects:
                if obj.semantic_object_id!=source.id or obj.properties.get('generation'):continue
                for index,(bid,role) in enumerate(zip(obj.properties.get('brush_ids',()),obj.properties.get('brush_roles',()))):
                    if is_wall_role(role):
                        self.wall_components.addItem(f'#{index+1} Wall',(obj.id,bid))
                        if bid in selected:self.wall_components.setCurrentIndex(self.wall_components.count()-1)
        except ValueError as exc:
            self.target.setText(str(exc));self.preview_button.setEnabled(False)
            self.status.setText('Select a built support or choose a compatible source in Project.')

    def preview(self):
        self._invalidate()
        try:
            source=selected_array_source(self.controller.document.project,self.window.selection.selected_ids)
            proposal=self.controller.generate('dmd.structural_elements','1.0.0',self.parameters(),
                scope=SemanticScope.SELECTED,deck_id=source.deck_id,source_ids=(source.id,))
            self.proposal_id=proposal.id;frame=self.controller.preview(proposal.id)
            self.accept_button.setEnabled(frame is not None)
            if frame is None:
                assessment=self.controller.session.lifecycle.state(proposal.id)
                from .placement_feedback import preview_error
                raise preview_error(self.window, assessment)
            view=self.window.workspace.views['3D']
            vertices=[v for wire in frame.wireframes for v in wire.vertices]
            bounds=tuple(min(v[i] for v in vertices) for i in range(3))+tuple(max(v[i] for v in vertices) for i in range(3))
            if not self.window.construction.positioned:
                if view.view_mode.value=='Perspective':view._frame_perspective(bounds)
                elif view.view_mode.value=='Free':view.navigation.free.frame_bounds(bounds)
            view.update()
            count = len(frame.wireframes)
            summary = '1 brush' if count == 1 else f'{count} brushes'
            if self.placement.currentIndex()==0:
                x,y,z = (self.fields[k].value() for k in 'xyz')
                self.status.setText(f'Preview ready at ({x:g}, {y:g}, {z:g}) · {summary}')
            else:
                self.status.setText(f'{summary} ready on the selected wall.')
        except (ValueError,TypeError,KeyError) as exc:
            if self.placement.currentIndex() == 1 and self.proposal_id is None:
                from .placement_feedback import details
                details(self.window, str(exc))
                self.status.setText("Cannot confirm wall support. Select a built wall and fit the piece on a continuous face.")
            else:
                self.status.setText(str(exc))
