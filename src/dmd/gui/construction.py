"""Activity navigation and a single host for the editor's existing tool controllers."""
from dataclasses import dataclass, replace
from dmd.project.placement_context import eligible_surface, resolve_placement, PlacementError, Resolution

from PySide6.QtCore import QObject, Qt, QSize, QEvent, QTimer, QPointF
from PySide6.QtGui import QActionGroup, QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QWidget, QLabel, QComboBox, QLineEdit, QCheckBox, QAbstractSpinBox,
    QDoubleSpinBox, QListWidget, QListWidgetItem, QStackedWidget, QScrollArea, QFormLayout,
    QVBoxLayout, QToolBar, QSizePolicy, QPushButton, QHBoxLayout)

from dmd.project.modular import KINDS
from dmd.project.structural_replacement import structural_target
from dmd.project.generative_spatial import ProjectSpatialGeometry
from dmd.gui.viewports.spatial_navigation import SpatialView


@dataclass(frozen=True)
class Entry:
    title: str
    family: str
    preset: str = ''
    shape: str = 'box'


def catalog():
    yield Entry('Networks & prefabs','network','NETWORK','route')
    yield Entry('Parametric room','attach','NEW','room')
    yield Entry('Attach module','attach','LINK','route')
    yield Entry('Standard room', 'layout', 'ROOM', 'room')
    yield Entry('Rooms + straight corridor', 'layout', 'LINE', 'route')
    for route in ('L','U','Z'):
        yield Entry(route+' route', 'layout', route, 'route')
    yield Entry('Flat floor platform', 'profile', 'FLOOR', 'slab')
    yield Entry('Flat ceiling drop', 'profile', 'CEILING', 'slab')
    yield Entry('Flat wall panel', 'profile', 'WALL', 'wall')
    yield Entry('Increase wall thickness', 'thickness', '', 'wall')
    for name, key, shape in [('Pillar','PILLAR','post'),('Beam','BEAM','slab'),
                            ('Frame','FRAME','frame'),('Rectangular duct','DUCT','slab'),
                            ('Fixture housing','HOUSING','slab'),('Wall element','WALL','wall')]:
        yield Entry(name,'element',key,shape)
    for kind in KINDS:
        name = kind.replace('_',' ').title()
        shape = 'stairs' if 'STAIRS' in kind or kind=='ELEVATED' else 'frame'
        if kind.startswith('OCTAGON'):
            name, shape = 'Solid pipe / '+name, 'pipe'
        elif kind in ('WALKWAY','PLATFORM','BEAMS'):
            shape = 'slab'
        yield Entry(name,'modular',kind,shape)
    yield Entry('Box array','array')
    yield Entry('Regenerate box array','array','REGENERATE')
    yield Entry('Regenerate assembly','regenerate','1','frame')
    yield Entry('Regenerate layout','regenerate','3','route')
    yield Entry('Brush replica from MAP','reference')
    yield Entry('Extract reference copy','xyz')


def thumbnail(shape):
    pix = QPixmap(88,72)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(2,2)
    p.setPen(QPen(QColor('#174648'), 1))
    def box(x,y,w,h):
        p.setBrush(QColor('#83d8cf'))
        p.drawRect(x,y,w,h)
        p.setBrush(QColor('#d4f9ef'))
        p.drawPolygon(QPolygonF([QPointF(x+u,y+v) for u,v in ((0,0),(6,-4),(w+6,-4),(w,0))]))
        p.setBrush(QColor('#399b99'))
        p.drawPolygon(QPolygonF([QPointF(x+w+u,y+v) for u,v in ((0,0),(6,-4),(6,h-4),(0,h))]))
    if shape=='pipe':
        p.setBrush(QColor('#83d8cf'))
        p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in ((8,11),(15,4),(28,4),(35,11),(35,24),(28,31),(15,31),(8,24))]))
    else:
        shapes = dict(post=[(13,7,10,25)],wall=[(6,10,25,20)],slab=[(4,20,30,7)],
                      array=[(x,y,9,8) for y in (9,23) for x in (4,22)],
                      row=[(x,9,5,21) for x in (3,16,29)],
                      beam=[(3,14,31,7)],ceiling=[(4,8,30,7)],
                      room=[(4,22,29,6),(4,12,5,16),(28,12,5,16)],
                      frame=[(5,10,5,20),(29,10,5,20),(5,9,29,6)],
                      route=[(2,13,10,14),(12,17,12,6),(24,13,10,14)],
                      stairs=[(5+9*i,24-7*i,9,6+7*i) for i in range(3)])
        for part in shapes.get(shape,[(8,12,21,17)]):
            box(*part)
    p.end()
    return QIcon(pix)


def host(dock, original, extra):
    stack = QStackedWidget()
    stack.addWidget(original)
    stack.addWidget(extra)
    dock.setWidget(stack)
    original.show()
    return stack


class Construction(QObject):
    def __init__(self,w):
        super().__init__(w)
        self.w = w
        self.view = w.workspace.views['3D']
        self.active = None
        self.positioned = False
        self.timer = QTimer(self, singleShot=True, interval=220)
        self.timer.timeout.connect(self.update_preview)
        self.left = w.docks['Project']
        self.right = w.docks['Tools']
        panel = QWidget()
        col = QVBoxLayout(panel)
        col.setContentsMargins(6,6,6,6)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Search tools or presets')
        self.search.setClearButtonEnabled(True)
        self.list = QListWidget()
        self.list.setIconSize(QSize(44,36))
        self.list.setSpacing(2)
        self.list.setMinimumWidth(172)
        self.list.setWordWrap(True)
        self.list.setMouseTracking(True)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setMinimumHeight(42)
        self.group = QComboBox()
        from .preview_controls import category
        self.group.addItems(['All tools',*dict.fromkeys(category(e) for e in catalog())])
        self.group.currentIndexChanged.connect(lambda *_: self.filter(self.search.text()))
        for item in (self.group,self.search,self.list,self.hint):
            col.addWidget(item)
        self.left_stack = host(self.left,w.project_panel,panel)
        self.search.textChanged.connect(self.filter)
        self.list.itemClicked.connect(self.open_item)
        self.list.installEventFilter(self)
        self.list.currentItemChanged.connect(self.describe)
        self.list.itemEntered.connect(self.describe)

        self.panel = QWidget()
        self.panel.setObjectName('constructionInspector')
        self.panel.setMinimumWidth(268)
        layout = QVBoxLayout(self.panel)
        layout.setContentsMargins(6,4,6,6)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        layout.addWidget(self.scroll,1)
        self.feedback = QVBoxLayout()
        layout.addLayout(self.feedback)
        self.inside = QPushButton('View floor from inside')
        self.inside.setToolTip('Choose a built room in Project, then look down from inside. Home frames the project.')
        self.inside.clicked.connect(self.look_inside)
        layout.addWidget(self.inside)
        self.repeat = QCheckBox('Repeat after Accept')
        layout.addWidget(self.repeat)
        self.footer = QHBoxLayout()
        layout.addLayout(self.footer)
        self.right_stack = host(self.right,w.tools_panel,self.panel)
        self.left_stack.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored)
        self.left_stack.setMinimumWidth(172)
        self.right_stack.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored)
        self.right_stack.setMinimumWidth(250)
        toolbar = w.findChild(QToolBar,'workspaceToolbar')
        bar = QToolBar('Activities',w)
        bar.setObjectName('activityBar')
        bar.setMovable(False)
        w.insertToolBar(toolbar,bar)
        # Keep all four QAction routes (including View > Workspace) operational.
        for action in w.workspace_actions.values():
            toolbar.removeAction(action)
        environments = QActionGroup(self)
        self.design = bar.addAction('SVG Design')
        self.physical = bar.addAction('3D Workspace')
        for action in (self.design,self.physical):
            environments.addAction(action)
            action.setCheckable(True)
        self.design.setChecked(True)
        self.design.triggered.connect(lambda: self.activate('Design'))
        self.physical.triggered.connect(lambda: self.activate('Build'))
        bar.addSeparator()
        self.svg_actions = [bar.addAction('Room',lambda:self.create_shape('ROOM')),
                            bar.addAction('Corridor',lambda:self.create_shape('CORRIDOR')),
                            bar.addAction('Deck from selection',lambda:w.create_deck_from_selection()),
                            bar.addAction('Extrude',self.open_extrusion)]
        group = QActionGroup(self)
        self.activities = {}
        for name in ('Design','Build','Edit Geometry'):
            action = w._action(name)
            if name!='Design':
                bar.addAction(action)
            action.setVisible(False)
            action.setCheckable(True)
            group.addAction(action)
            action.triggered.connect(lambda _=False,k=name:self.activate(k))
            self.activities[name] = action
        self.activities['Design'].setChecked(True)
        self.views = QComboBox()
        self.views.addItems(['Construction','Precision / Brush'])
        self.views.setAccessibleName('3D Workspace view')
        self.views.activated.connect(lambda index:w.workspace_actions['BRUSH' if index else '3D'].trigger())
        self.view_action = bar.addWidget(self.views)
        self.view_action.setVisible(False)
        self.project_action = bar.addAction('Project',self.toggle_project)
        self.project_action.setVisible(False)
        self.current = w.workspace.current
        w.workspace.spatial_selection.addItem('Brush')
        w.workspace.spatial_selection.currentTextChanged.connect(self.selection_level)
        for i,title in enumerate(('SVG Design','SVG Design / Extrusion','3D Workspace / Precision','3D Workspace / Construction')):
            w.workspace.stack.widget(i).findChild(QLabel,'workspaceTitle').setText(title)
        toolbar.addSeparator()
        toolbar.addAction(w.actions['export_map'])
        self.activity = 'Design'
        w.workspace.changed.connect(self.workspace_changed)
        w.document.project_changed.connect(self.cancel)
        w.document.content_changed.connect(self.stop)
        w.document.undo_stack.indexChanged.connect(self.clear_confirmation)

        w.grid.changed.connect(self.grid_changed)
        w.selection.changed.connect(self.stop)
        self.placement_context = None
        self.resolution = Resolution.NOT_APPLICABLE
        w.workspace.spatial_view.currentTextChanged.connect(self.invalidate_plane)
        w.selection.component_changed.connect(self.invalidate_plane)
        w.workspace.spatial_visualization.currentTextChanged.connect(self.invalidate_plane)
        w.workspace.spatial_view.currentTextChanged.connect(w._update_workspace_status)
        self.view.installEventFilter(self)
        self.right.installEventFilter(self)
        self.panel.installEventFilter(self)

    def clear_confirmation(self, *_):
        from shiboken6 import isValid
        # QUndoStack may emit indexChanged during parent destruction.
        if not isValid(self.w):
            return
        if self.w.statusBar().currentMessage() == 'Applied. Undo is available.':
            self.w.statusBar().clearMessage()
        if self.active and self.last_position is not None:
            self.last_position = None
            self.active.status.setText("Project changed. Choose a support and preview again.")

    def create_shape(self,kind):
        if self.current!='SVG':
            self.w.workspace_actions['SVG'].trigger()
        objects = self.w.document.project.semantic_world.objects
        count = len(objects)
        self.w.create_semantic_shape('REFERENCE')
        if len(objects)>count:
            self.w.assign_semantic_to_object(kind,objects[-1].id)
            if count==0:
                self.w.frame_project()
            self.w.statusBar().showMessage('Move or resize the shape. Select shapes and create a Deck before extrusion.',5000)

    def toggle_project(self):
        self.left.setVisible(not self.left.isVisible())
    def selection_level(self,level):
        if self.current=='3D':
            self.cancel()
            self.w.selection.set_mode(level.upper())
            if level=="Face":
                self.w.statusBar().showMessage("Click a face inside any group. Shift+click the opposite room wall, then right-click > Connect Rooms.",9000)

    def open_extrusion(self):
        draft = self.active
        if getattr(draft, 'optional_preflight', False):
            draft.reject()
        elif getattr(draft, 'design', False):
            draft.status.setText('Accept the layout first, or choose Accept and open extrusion.')
            return
        objects = self.w.document.project.semantic_world.objects
        selected = set(self.w.selection.selected_ids)
        refs = [o for o in objects if o.kind=='REFERENCE' and (not selected or o.id in selected)]
        if refs and ((selected and len(refs)==len(selected)) or
                     not any(o.kind in ('ROOM','CORRIDOR','SOLID','STRUCTURAL_SOLID') for o in objects)):
            self.activate('Design')
            if not selected:
                self.w.selection.select(refs[0].id)
            self.right_stack.setCurrentWidget(self.w.tools_panel)
            self.right.show()
            self.w.tools_panel.svg_tabs.setCurrentIndex(2)
            self.w.desktop.hint.setText('Reference: double-click Room, Corridor or Solid, then Extrude.')
            self.w.statusBar().showMessage('Assign the selected outline a role in Semantic before extrusion.',10000)
            return
        self.w.workspace_actions['ASSEMBLY'].trigger()
        panel = self.w.workspace.extrusion_panel
        sources = [o for o in self.w.document.project.semantic_world.objects
                   if o.properties.get('draft_origin') and not o.generated_object_ids]
        if sources and len({(o.deck_id,o.height,o.thickness) for o in sources})==1:
            source = sources[0]
            panel.deck.setCurrentIndex(panel.deck.findData(source.deck_id))
            panel.custom_height.setValue(source.height)
            panel.thickness.setValue(source.thickness)
            panel.action_state.setText('Review dimensions, then click Preview Extrusion and Generate Brushes.')
            panel.preview_button.setFocus()

    def workspace_changed(self,name):
        w = self.w
        if self.current==name:
            w.workspace_actions[name].setChecked(True)
            return
        old,self.current = self.current,name
        if old=='BRUSH':
            brush = w.workspace.views['BRUSH']
            brush.cancel_authored_path()
            brush.cancel_draw_candidate()
            if brush._clip_operation:
                brush.cancel_clip()
            if brush._radius_operation:
                brush.cancel_corner_radius()
            if any((brush._profile_extrude,brush._keyboard_transform,brush._handle_drag,brush._object_drag)):
                brush._cancel_modal_transform()
            if w._visportal_proposal is not None:
                w._run_brush_tool('cancel_visportal')
            if w._light_proposal is not None:
                w._run_brush_tool('cancel_auto_lights')
            if brush._svg_candidate is not None:
                brush.candidate_cancel_requested.emit()
        elif old=='3D' and self.view._modal_transform:
            self.view.cancel_transform()
        physical = name in ('BRUSH','3D')
        self.physical.setChecked(physical)
        self.design.setChecked(not physical)
        for action in self.svg_actions:
            action.setVisible(not physical)
        for key in ('Build','Edit Geometry'):
            self.activities[key].setVisible(physical)
        self.view_action.setVisible(physical)
        self.project_action.setVisible(physical)
        self.views.setCurrentIndex(int(name=='BRUSH'))
        if physical:
            level = w.workspace.brush_mode.currentText() if name=='BRUSH' else w.workspace.spatial_selection.currentText()
            w.selection.set_mode('OBJECT' if level=='GROUP / OBJECT' else level.upper())
        w.workspace_actions[name].setChecked(True)
        if name!='3D':
            self.cancel()
            self.activate('Edit Geometry' if name=='BRUSH' else 'Design',False)
        elif self.activity=='Design':
            self.activate('Build',False)

    def activate(self,name,switch=True):
        self.cancel()
        self.activity = name
        self.activities[name].setChecked(True)
        self.project_action.setText('Project')
        self.left_stack.setCurrentIndex(0)
        self.left.setWindowTitle('Project')
        self.left.show()
        self.right.show()
        destination = 'SVG' if name=='Design' else '3D'
        if switch and self.current!=destination:
            self.w.workspace_actions[destination].trigger()
        if name=='Design':
            if hasattr(self.w,'desktop'):
                self.w.desktop.context()
            return
        self.list.clear()
        self.group.setVisible(name=='Build')
        self.group.setCurrentIndex(0)
        self.search.clear()
        items = catalog() if name=='Build' else [
            Entry('Dimensions & position','xyz'),Entry('Edit face / Anchor copy','faces','','wall'),
            Entry('Anchor copy','anchor','','frame'),
            Entry('Edit vertex','vertex','','frame'),
            Entry('Profile & extrude','section','','room'),
            Entry('Polyline & extrude','polyline','','room'),
            Entry('Draw & edit brushes','brush'),Entry('Materials','materials','', 'slab'),
            Entry('Technical & advanced','advanced','','frame')]
        ref = self.w.document.project.physical_world.extensions.get('dmd.brush-replica')
        if ref and name=='Edit Geometry':
            items = [Entry('Brush replica from MAP','reference','', 'room'),
                     Entry('Extract reference copy','xyz')]
        elif name=='Build':
            order=['Pillar','Flat wall panel','Flat floor platform','Pillars','Stairs','Box array']
            if not self.w.document.project.physical_world.objects:
                order=['Standard room','Rooms + straight corridor','L route']+order
            elif self.w.document.project.physical_world.openings:
                order.insert(1,'Access')
            order=(['Attach module','Parametric room'] if self.w.document.project.physical_world.objects else ['Parametric room','Attach module'])+order
            order.insert(2,'Networks & prefabs')
            items=sorted(items,key=lambda it:order.index(it.title) if it.title in order else len(order))
        icons = {}
        for entry in items:
            shape={'PILLARS':'row','BEAM':'beam','CEILING':'ceiling'}.get(entry.preset,entry.shape)
            if entry.family=='array':
                shape='array'
            if shape not in icons:
                icons[shape] = thumbnail(shape)
            item = QListWidgetItem(icons[shape],entry.title)
            item.setData(Qt.ItemDataRole.UserRole,entry)
            item.setSizeHint(QSize(140,78))
            from .desktop import card_text
            display,detail=card_text(entry)
            item.setToolTip(entry.title+' · '+detail)
            item.setData(Qt.ItemDataRole.AccessibleTextRole,display+' · '+detail)
            self.list.addItem(item)
        self.hint.setText('Choose a tool, then select its support in 3D.' if name=='Build' else
                          'Polyline & extrude turns a closed outline into brushes.')
        if hasattr(self.w,'desktop'):
            self.w.desktop.context()

    def filter(self,query):
        for i in range(self.list.count()):
            item = self.list.item(i)
            entry = item.data(Qt.ItemDataRole.UserRole)
            from .desktop import card_text
            words = f'{entry.title} {entry.family} {entry.preset} {card_text(entry)}'.lower()
            from .preview_controls import category
            excluded = self.group.currentIndex()!=0 and category(entry)!=self.group.currentText()
            item.setHidden(excluded or any(k not in words for k in query.lower().split()))

    def describe(self,item,*_):
        if item:
            entry = item.data(Qt.ItemDataRole.UserRole)
            self.hint.setText(dict(layout='Place a separate layout on the chosen Deck. Its outer walls stay closed.',
                profile='Choose a built support by name or click it in 3D. Adds a flat volume.',
                thickness='Choose a built rectangular wall. Outside face stays fixed.',
                reference='Local MAP to a separate project. Static geometry only.',
                polyline='Click the first point to close. Preview a solid or hollow room in the Inspector.',
                xyz='Select manual brushes or a reference copy.',
                faces='Click a visible face in Perspective.',
                regenerate='Choose an intact generated set. Replaces the whole set.',
                element='Click a floor or ceiling, or enter coordinates. Decoration is solid geometry.',
                modular='Select an owner. Set position and dimensions before Accept.').get(entry.family,entry.title))

    def open_item(self,item):
        if not item.flags() & Qt.ItemFlag.ItemIsEnabled:
            return
        self.launch(item.data(Qt.ItemDataRole.UserRole))

    def launch(self,entry):
        self.cancel()
        w = self.w
        key = entry.preset
        family = entry.family
        if family=='network':
            from .network_dialog import NetworkDialog
            d=NetworkDialog(w)
            self.inspect(d)
            d.start()
        elif family=='attach':
            from .attach_dialog import AttachDialog
            d=AttachDialog(w,key=='LINK')
            self.inspect(d)
            d.start()
        elif family in ('layout','modular','regenerate'):
            w.show_modular()
            d = self.active
            if family=='layout':
                from dmd.project.modular_layout import has_site
                d.mode.setCurrentIndex(4 if has_site(w.document.project) else 2)
                choose(d.fields['route'],key)
                if d.mode.currentIndex()==4:
                    self.timer.stop()
                    d.advanced.setChecked(True)
                    d.invalidate()
                    d.status.setText('Move over the viewport to preview. Click to validate and pin, or enter X and Y.')
                else:
                    d.preview()
            elif family=='regenerate':
                d.mode.setCurrentIndex(int(key))
            else:
                choose(d.fields['pattern'],key)
                if key.startswith('OCTAGON'):
                    choose(d.fields['anchor'],'FREE')
                if key in ('FRAMES','INDUSTRIAL','TECHNICAL'):
                    d.fields['height'].setValue(96)
        elif family=='element':
            w.show_structural_elements()
            d = self.active
            if key=='WALL':
                d.placement.setCurrentIndex(1)
            else:
                choose(d.fields['element'],key if key in ('PILLAR','FRAME') else 'BEAM')
                if key!='PILLAR':
                    d.fields['width'].setValue(64)
                if key not in ('PILLAR','FRAME'):
                    d.fields['height'].setValue(16)
                if key in ('DUCT','HOUSING'):
                    choose(d.fields['anchor'],'CEILING')
                    d.fields['depth'].setValue(32)
                    d.description.setText('Solid rectangular decoration. Click the underside of a ceiling. No light or pipe network is created.')
        elif family=='profile':
            if key=='WALL':
                w.show_wall_shaping()
            else:
                w.show_floor_ceiling()
                self.slabs(key)
        elif family=='array':
            w.show_box_array(bool(key))
        elif family=='materials':
            w.docks['Materials'].show()
            w.docks['Materials'].raise_()
        elif family in ('vertex','section'):
            from .profile_dialog import ProfileDialog
            w._show_structural_shaping(None,lambda window: ProfileDialog(window,family))
        elif family=='polyline':
            if self.current!='BRUSH':
                w.workspace_actions['BRUSH'].trigger()
            self.right.show()
            self.right.raise_()
            w.tools_panel.start_polyline(w.workspace)
        elif family=='brush':
            w.workspace_actions['BRUSH'].trigger()
            w.tools_panel.brush_tabs.setCurrentIndex(0)
        elif family=='advanced':
            w.workspace_actions['BRUSH'].trigger()
            w.tools_panel.brush_tabs.setCurrentIndex(3)
            self.right.show()
            self.right.raise_()
        else:
            dict(xyz=w.show_xyz,faces=w.show_faces,anchor=w.show_faces,thickness=w.show_wall_thickness,
                 reference=w.generate_brush_replica)[family]()
        if self.active:
            self.right.setWindowTitle('Opening frame' if key=='ACCESS' else entry.title)
            if family=='anchor':
                self.list.setCurrentRow(2)
                self.active.info.setText('Choose the source face, then use it as the copy source.')
            self.w.desktop.refresh()
            self.view.setFocus()
            self.stop()
            if self.slab and self.active.components.currentIndex()>=0:
                self.active.preview()

    def inspect(self,d):
        from .modular_dialog import ModularDialog
        from .structural_elements_dialog import StructuralElementsDialog
        from .floor_ceiling_dialog import FloorCeilingDialog
        from .face_dialog import FaceDialog
        from .xyz_dialog import XYZDialog
        self.cancel()
        activity = 'Edit Geometry' if isinstance(d,(FaceDialog,XYZDialog)) or hasattr(d,"profile_family") else 'Build'
        if getattr(d,'design',False): activity='Design'
        if self.activity!=activity:
            self.activate(activity,False)
        self.active = d
        family='faces' if isinstance(d,FaceDialog) else 'xyz' if isinstance(d,XYZDialog) else getattr(d,'profile_family','')
        if family:
            for i in range(self.list.count()):
                item=self.list.item(i)
                if item.data(Qt.ItemDataRole.UserRole).family==family:
                    self.list.setCurrentItem(item)
                    break
        self.positioned = False
        self.slab_role = None
        self.last_position = None
        self.elements = isinstance(d,StructuralElementsDialog)
        self.modular = isinstance(d,ModularDialog)
        self.slab = isinstance(d,FloorCeilingDialog) and not d.wall_mode
        d.setParent(self.scroll,Qt.WindowType.Widget)
        d.setMinimumSize(0,0)
        d.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        for label in d.findChildren(QLabel):
            if not any(form.indexOf(label)>=0 for form in d.findChildren(QFormLayout)):
                label.setWordWrap(True)
            label.setMinimumWidth(0)
        for combo in d.findChildren(QComboBox):
            combo.setMinimumContentsLength(6)
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        for form in d.findChildren(QFormLayout):
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        for area in d.findChildren(QScrollArea):
            area.setMinimumHeight(200)
        for button in d.findChildren(QPushButton):
            button.setAutoDefault(False)
            if button.text() in ('Accept','Preview','Cancel','Close copy'):
                button.setParent(self.panel)
                self.footer.addWidget(button)
                button.setVisible(button is not d.accept_button or not getattr(d,'ref',False))
                if button is d.accept_button:
                    button.setObjectName('confirm')
        d.status.setParent(self.panel)
        d.status.setMinimumHeight(0)
        d.status.setTextFormat(Qt.TextFormat.PlainText)
        d.status.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.feedback.addWidget(d.status)
        d.status.show()
        self.inside.setVisible(self.elements or self.modular)
        self.repeat.setChecked(False)
        self.repeat.setVisible(self.elements or self.modular or isinstance(d,FaceDialog))
        if isinstance(d,FaceDialog):
            self.repeat.setText('Repeat Anchor Copy')
        else:
            self.repeat.setText('Repeat after Accept')
        if self.modular:
            d.mode.currentIndexChanged.connect(self.repeat_mode)
            d.fields['pattern'].currentIndexChanged.connect(self.repeat_mode)
        if self.elements or self.modular or self.slab or hasattr(d,'targets'):
            for field in d.findChildren(QAbstractSpinBox):
                field.valueChanged.connect(self.schedule)
            for combo in d.findChildren(QComboBox):
                combo.currentIndexChanged.connect(self.schedule)
            for field in d.findChildren(QLineEdit):
                if not isinstance(field.parent(),QAbstractSpinBox):
                    field.textEdited.connect(self.schedule)
            if self.slab:
                self.w.selection.changed.connect(self.slab_selection)
                self.slabs(None)
            self.grid_changed()
        if self.view._modal_transform:
            self.view.cancel_transform()
        self.w.statusBar().clearMessage()
        self.scroll.setWidget(d)
        self.right_stack.setCurrentWidget(self.panel)
        self.right.setWindowTitle(d.windowTitle())
        self.right.show()
        self.right.raise_()
        self.w.desktop.inspect(d)
        d.finished.connect(self.finished)
        d.show()

    def look_inside(self):
        from .box_array_dialog import selected_array_source
        project = self.w.document.project
        try:
            source = selected_array_source(project,self.w.selection.selected_ids)
            floors = []
            for obj in project.physical_world.objects:
                if obj.semantic_object_id!=source.id or obj.properties.get('generation'):
                    continue
                for bid,role in zip(obj.properties.get('brush_ids',()),obj.properties.get('brush_roles',())):
                    if role=='FLOOR':
                        group,index,_ = structural_target(project,(obj.id,bid))
                        floors.append(ProjectSpatialGeometry().bounds(group.brushes[index]))
            if len(floors)!=1:
                raise ValueError('Use Top to pick a local floor, or Free to expose the support.')
            b = floors[0]
            distance = min(source.height*0.65, max(b.max_x-b.min_x,b.max_y-b.min_y))
            self.w.workspace.spatial_view.setCurrentText('Perspective')
            camera = self.view.camera
            camera.pitch,camera.yaw = -89,0
            camera.distance = distance
            camera.target = ((b.min_x+b.max_x)/2,(b.min_y+b.max_y)/2,b.max_z)
            self.view.navigation.orbit_perspective(0,0)
            self.view.update()
            self.view.setFocus()
            self.positioned = True
            if self.active and not self.active.accept_button.isEnabled():
                self.active.status.setText('Click an exposed floor cell to preview placement.')
            self.w.statusBar().showMessage('Click an exposed floor cell. Home frames the project.',5000)
        except (ValueError,KeyError) as exc:
            self.w.statusBar().showMessage(str(exc),6000)

    def repeat_mode(self,*_):
        if self.active and self.modular:
            d = self.active
            allowed = d.mode.currentIndex()==0 and d.fields['pattern'].currentData() not in (
                'STAIRS','L_STAIRS','ELEVATED','ACCESS')
            allowed = allowed or d.mode.currentIndex()==4
            self.inside.setVisible(d.mode.currentIndex()==0)
            self.repeat.setVisible(allowed)
            if not allowed:
                self.repeat.setChecked(False)

    def repeat_after(self,d):
        if d is not self.active or not self.repeat.isChecked() or self.repeat.isHidden():
            return False
        self.stop()
        self.last_position = self.position()
        self.positioned = False
        d.accept_button.setEnabled(False)
        if self.modular and d.mode.currentIndex()==4:
            d.status.setText('Layout placed. Click empty space or enter another position. Esc ends Repeat.')
        else:
            d.status.setText('Placed. Click another support or change the position. Esc ends Repeat.')
        return True

    def position(self):
        d = self.active
        if self.modular and d.mode.currentIndex()==4:
            return tuple(d.values().items())
        if self.elements and d.placement.currentIndex():
            return d.wall_components.currentData(), d.wall_fields['along'].value(), d.wall_fields['elevation'].value()
        return tuple(d.fields[k].value() for k in 'xyz')

    def stop(self,*_):
        self.timer.stop()
        self.view.wall_hover = None
        self.placement_context = None
        self.resolution = Resolution.NOT_APPLICABLE

    def invalidate_plane(self,*_):
        if (self.active and self.modular and self.active.mode.currentIndex() in (2,4)
                and self.sender() in (self.w.workspace.spatial_view,self.w.workspace.spatial_visualization)):
            self.view.update()
            return
        self.stop()
        if self.active and getattr(self.active,"wall_mode",False):
            self.active.context.stop()
            self.active.invalidate()
        elif self.active and (self.slab or self.elements or (self.modular and self.active.mode.currentIndex() in (0,2,3,4))):
            self.active._invalidate() if self.elements else self.active.invalidate()

    def grid_changed(self,*_):
        self.stop()
        path = self.w.workspace.views['BRUSH']._authored_path
        if path and path["grid_size"] != self.w.grid.value:
            self.w.workspace.views['BRUSH'].cancel_authored_path()
            self.w.statusBar().showMessage("Grid changed. Start a new outline on the active grid.",5000)
        if self.active and (self.slab or self.elements or self.modular):
            for field in self.active.findChildren(QDoubleSpinBox):
                field.setSingleStep(self.w.grid.value)

    def schedule(self,*_):
        if self.active and self.sender() and self.active.isAncestorOf(self.sender()):
            self.placement_context = None
            self.resolution = Resolution.NOT_APPLICABLE
            self.timer.start()

    def update_preview(self):
        d = self.active
        if d is None or not d.isVisible() or d.accept_button.isEnabled():
            return
        if hasattr(d,'preview_button') and not d.preview_button.isEnabled():
            return
        if self.last_position is not None and self.position()==self.last_position:
            return
        d.preview()

    def cancel(self,*_):
        if self.active is None:
            return False
        self.active.reject()
        return True

    def finished(self,result):
        d = self.active
        if d is None or self.sender() is not d:
            return
        self.stop()
        self.active = None
        self.view.passages = ()
        self.view.layout_origin = None
        self.view.update()
        if self.slab:
            self.w.selection.changed.disconnect(self.slab_selection)
        self.feedback.removeWidget(d.status)
        d.status.hide()
        d.status.setParent(d)
        while self.footer.count():
            button = self.footer.takeAt(0).widget()
            button.hide()
            button.setParent(d)
        self.scroll.takeWidget()
        self.right_stack.setCurrentIndex(0)
        self.w.desktop.context()
        self.right.setWindowTitle('Tools')
        self.view.update()
        self.w.statusBar().showMessage('Applied. Undo is available.' if result else 'Preview discarded.',4000)
        for attr in ('floor_ceiling_dialog','structural_elements_dialog','box_array_dialog'):
            if getattr(self.w,attr,None) is d:
                setattr(self.w,attr,None)
        d.deleteLater()

    def slabs(self,role):
        d = self.active
        self.slab_role = role
        d.components.blockSignals(True)
        d.components.clear()
        d.components.setPlaceholderText('Pick a built '+(role or 'slab').lower()+' or choose here')
        p = self.w.document.project
        for group in p.physical_world.objects:
            for i,(bid,r) in enumerate(zip(group.properties.get('brush_ids',()),group.properties.get('brush_roles',()))):
                if r not in ('FLOOR','CEILING') or (role and role!=r):
                    continue
                key = group.id,bid
                try:
                    structural_target(p,key)
                except ValueError:
                    continue
                d.components.addItem(f'{group.name} / {r} / Component {i+1}',key)
        d.components.setCurrentIndex(-1)
        d.components.blockSignals(False)
        if self.slab_role is None:
            d.components.currentIndexChanged.connect(self.enable_slab)
        self.slab_selection()

    def enable_slab(self,index):
        if self.active and self.slab and self.sender() is self.active.components:
            self.active.preview_button.setEnabled(index>=0)

    def slab_selection(self,*_):
        d = self.active
        if not d or not self.slab:
            return
        ids = tuple(self.w.selection.selected_ids)
        if d.proposal_id and ids==d.preview_selection:
            return
        d.invalidate()
        matches = [i for i in range(d.components.count())
                   if len(ids)==1 and ids[0] in d.components.itemData(i)]
        d.components.setCurrentIndex(matches[0] if len(matches)==1 else -1)
        d.preview_button.setEnabled(len(matches)==1)
        if len(matches)!=1:
            d.status.setText('Choose a compatible built slab in the list or click its visible face.')

    def eventFilter(self,obj,event):
        kind = event.type()
        if obj is self.list and kind==QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter,Qt.Key.Key_Space):
            item = self.list.currentItem()
            if item and not item.isHidden():
                self.open_item(item)
            return True
        if obj is self.right and kind==QEvent.Type.Close and self.active:
            # Folding the dock must not reject the embedded proposal.
            self.right.hide()
            event.accept()
            return True
        if obj is self.panel and kind==QEvent.Type.Resize and self.active:
            if self.w.width()<980 and not getattr(self,'auto_folded',False):
                self.auto_folded=True
                self.left.hide()
            elif self.w.width()>1020 and getattr(self,'auto_folded',False):
                self.auto_folded=False
                self.left.show()
        if obj is not self.view or not self.active or not self.active.isVisible():
            return False
        if getattr(self.view,'attach_tool',None) is self.active:
            if self.active.handles and self.active.handles.event(event):
                return True
            if kind==QEvent.Type.MouseButtonPress and event.button()==Qt.MouseButton.LeftButton:
                self.active.pick(event.position())
                return True
            return False
        if not (self.slab or self.elements or (self.modular and self.active.mode.currentIndex() in (0,2,4))):
            return False
        if kind==QEvent.Type.Leave:
            self.view.wall_hover = None
            self.view.update()
        if kind not in (QEvent.Type.MouseMove,QEvent.Type.MouseButtonPress,QEvent.Type.MouseButtonDblClick):
            return False
        click = kind!=QEvent.Type.MouseMove
        if (click and event.button()!=Qt.MouseButton.LeftButton) or (not click and event.buttons()):
            return False
        if self.modular and self.active.access_mode():
            if click and kind==QEvent.Type.MouseButtonPress:
                from .opening_markers import projected
                indices = [i for i,rect in projected(self.view) if rect.contains(event.position())]
                self.stop()
                self.active.pick_passage(indices)
            return click
        direct = self.view.view_mode in (SpatialView.PERSPECTIVE,SpatialView.FREE,SpatialView.TOP,SpatialView.ORBITAL)
        if direct and kind==QEvent.Type.MouseButtonDblClick:
            # The preceding press already placed the candidate.
            return True
        d = self.active
        if click:
            self.stop()
            if self.elements:
                d._invalidate()
            else:
                d.invalidate()
        if not direct:
            if click:
                self.resolution = Resolution.UNSUPPORTED
                d.status.setText('Use Orbital, Top, Perspective or Free, or edit the fields and press Preview.')
                self.view.update()
                return True
            return False
        if not click:
            if self.modular and d.mode.currentIndex()>=2:
                if not self.positioned and not getattr(self.view,"_drag",None):
                    self.follow_layout(d,event.position())
                return False
            hit = self.view._exact_hit(event.position(),unique=True)
            key = (hit[2],hit[3].brush_id) if hit and hit[3] else None
            hover = (key,'Click to check support') if key else None
            if getattr(self.view,'wall_hover',None)!=hover:
                self.view.wall_hover = hover
                self.view.update()
            return False
        try:
            self.place(event.position())
        except (ValueError,KeyError,IndexError) as exc:
            from .placement_feedback import details
            self.resolution = getattr(exc,"status",Resolution.UNSUPPORTED)
            details(self.w, str(exc))
            d.status.setText(str(exc) if isinstance(exc, PlacementError) else
                             "Cannot place here. Choose a built support on the active Deck or check the dimensions.")
        finally:
            self.timer.stop()
        return True

    def follow_layout(self,d,point):
        """Translate the detached template. Only a click validates the site."""
        from dmd.project.placement_context import WorkingPlane
        from dmd.project.modular_layout import Layout,stage_layout
        from dmd.project.model import DMDProject
        from copy import deepcopy
        try:
            values=d.values()
            grid=self.w.grid.value
            x,y,z=WorkingPlane(2,values['z']).intersect(self.view._camera_ray(point),self.w.grid.quantize)
            spec=Layout(*(values[k] for k in 'deck route seed x y size corridor_width room_height wall corridor_run z rotation'.split()))
            spec=replace(spec,x=0,y=0)
            key=(spec,grid)
            if getattr(d,'hover_key',None)!=key:
                d.hover_key=key
                d.hover_frame=None
                template=DMDProject.new("Preview")
                template.decks=deepcopy(self.w.document.project.decks)
                d.hover_frame=stage_layout(template,spec,grid)[3]
            if d.hover_frame is None:return
            if d.hovering and self.view.layout_origin==(x,y,z):return
            if not d.hovering:
                d.invalidate()
                self.timer.stop()
                d.hovering=True
            frame=d.hover_frame
            wires=tuple(replace(w,vertices=tuple((a+x,b+y,c) for a,b,c in w.vertices))
                        for w in frame.wireframes)
            self.view.layout_origin=(x,y,z)
            self.view.set_generation_preview(replace(frame,proposal_id="layout-hover",wireframes=wires))
            d.status.setText(f"X {x:g}   Y {y:g}   Z {z:g}   Click to check space and lock position.")
        except (ValueError,KeyError,TypeError) as exc:
            if not d.hovering:d.status.setText(str(exc))

    def place_layout_origin(self,point):
        from dmd.project.placement_context import WorkingPlane
        d=self.active
        self.view.repaint()
        ray=self.view._camera_ray(point)
        plane=WorkingPlane(2,d.fields['z'].value())
        x,y,z=plane.intersect(ray,self.w.grid.quantize)
        distance=(z-ray[0][2])/ray[1][2]
        hits=self.view._ordered_hits(point,ray,placement=True)
        if hits and hits[0][0]<distance-1e-5:
            raise PlacementError("Geometry covers the layout origin. Pick empty space or enter XYZ.")
        for k,value in zip("xy",(x,y)):
            field=d.fields[k]
            if not field.minimum()<=value<=field.maximum():
                raise PlacementError("Origin outside the position range.")
        self.positioned=True
        d.fields["x"].setValue(x)
        d.fields["y"].setValue(y)
        d.preview()
        self.positioned=d.accept_button.isEnabled()
        self.resolution=Resolution.RESOLVED if self.positioned else Resolution.UNSUPPORTED

    def place(self,point):
        from .box_array_dialog import selected_array_source
        d = self.active
        project = self.w.document.project
        if self.modular and d.mode.currentIndex() in (2,4):
            self.place_layout_origin(point)
            return
        ids = self.w.selection.selected_ids
        owner = selected_array_source(project,ids) if ids else None
        if self.slab:
            required = self.slab_role
            if not required and d.components.currentData():
                required = structural_target(project,d.components.currentData())[2]
            if not required:
                raise PlacementError("Choose Floor or Ceiling first.",Resolution.AMBIGUOUS)
        elif self.elements and d.placement.currentIndex()==1:
            required = "WALL"
        elif self.elements or d.fields["pattern"].currentData() in ("PILLARS","BEAMS"):
            required = d.fields["anchor"].currentData()
            if required not in ("FLOOR","CEILING"):
                raise PlacementError("Use numeric XYZ for this anchor or choose Floor or Ceiling.")
        else:
            required = "FLOOR"
        # Never borrow a pick list from a previous view or camera pose.
        self.view.repaint()
        ray = self.view._camera_ray(point)
        hits = self.view._ordered_hits(point,ray,placement=True)
        if owner and required in ("FLOOR","CEILING") and self.view.view_mode is SpatialView.ORBITAL:
            hits = self.view.orbital_support_hits(hits,owner,required)
        surface = eligible_surface(project,hits,required,owner,not self.view.visualization.startswith("TEXTURED"))
        group,index,role,source,ref = surface
        key = group.id,ref.brush_id
        placement = resolve_placement(project,surface,ray,self.w.grid,explicit=ids==(key[1],))
        x,y,z = placement.world
        u,v,h = placement.local
        self.w.selection.clear_component()
        self.w.selection.set_selection((key[1],))
        if self.slab:
            target = next((i for i in range(d.components.count()) if d.components.itemData(i)==key),-1)
            if target<0:
                raise PlacementError("Choose an editable floor or ceiling slab.")
            d.components.setCurrentIndex(target)
            values = [(d.fields["offset_x"],u),(d.fields["offset_y"],v)]
        elif required=="WALL":
            if d.wall_components.currentData()!=key:
                raise PlacementError("Choose the wall component explicitly.")
            values = [(d.wall_fields['along'],v if placement.plane.axis==0 else u),(d.wall_fields['elevation'],h)]
        elif self.modular and d.fields["pattern"].currentData()=="ACCESS":
            values = []  # Opening index, not the clicked XY, defines the assembly.
        else:
            if required=="CEILING":
                z -= d.fields["height"].value()
            values = [(d.fields[k],val) for k,val in zip('xyz',(x,y,z))]
        for field,value in values:
            if not field.minimum()<=value<=field.maximum():
                raise PlacementError('Position outside range. Choose a different point.')
        for field,value in values:
            field.setValue(value)
        self.positioned = True
        d.preview()
        active = self.w.generation.session.lifecycle.active
        if active and values and active.origin.sources[0].semantic_id==source.id:
            self.placement_context = replace(placement,context=active.origin)
            self.resolution = placement.status
            clearance = "" if placement.clear_height is None else f" · {placement.clear_height:g} u clear here"
            details = f"{source.name} · {role} {placement.plane.name}{clearance}"
            if self.slab or self.modular or required=="WALL":
                details += f" · ({x:g}, {y:g}, {placement.world[2]:g})"
            d.status.setText(details+"\n"+d.status.text())


def choose(combo,key):
    index = combo.findData(key)
    if index<0:
        raise ValueError(f'Unknown preset {key}')
    combo.setCurrentIndex(index)
