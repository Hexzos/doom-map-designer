from PySide6.QtCore import QPoint,QPointF,QSize,Qt,Signal
from PySide6.QtGui import QColor,QDrag,QIcon,QPainter,QPen,QPixmap,QPolygonF
from PySide6.QtWidgets import QApplication,QCheckBox,QComboBox,QDoubleSpinBox,QFormLayout,QGroupBox,QHBoxLayout,QLabel,QLineEdit,QListWidget,QListWidgetItem,QPushButton,QScrollArea,QStackedWidget,QTabWidget,QVBoxLayout,QWidget

from dmd.gui.viewports import SpatialView
from dmd.gui.drop_router import DmdDropPayload,MIME_SEMANTIC,MIME_SVG_CANDIDATE,MIME_SVG_PRIMITIVE,MIME_TECHNICAL
from dmd.gui.primitives import PRIMITIVE_PRESET_SIZE,PrimitiveShape,primitive_footprint
from dmd.gui.workspaces.stack import WORKSPACES
from dmd.gui.workspaces.transform_controls import NumericTransformPanel,TransformCapabilities


class PrimitivePalette(QListWidget):
    def __init__(self,parent=None):
        super().__init__(parent);self.setDragEnabled(True);self.setObjectName("svgPrimitivePalette")
        icons={"RECTANGLE":"▭","TRIANGLE":"△","DIAMOND":"◇","L_SHAPE":"└","U_SHAPE":"∪"}
        for shape in icons:
            item=QListWidgetItem(f"{icons[shape]}  {shape.replace('_',' ').title()}");item.setData(Qt.ItemDataRole.UserRole,("REFERENCE",shape,0));self.addItem(item)
        for sides in (3,4,5,6,8,12):
            item=QListWidgetItem(f"⬡  Regular Polygon · {sides} sides");item.setData(Qt.ItemDataRole.UserRole,("REFERENCE","POLYGON",sides));self.addItem(item)
    def startDrag(self,_actions):
        item=self.currentItem()
        if not item:return
        kind,shape,sides=item.data(Qt.ItemDataRole.UserRole);primitive=PrimitiveShape(shape);width,height=PRIMITIVE_PRESET_SIZE[primitive];mime=DmdDropPayload(MIME_SVG_PRIMITIVE,f"primitive:{shape}:{sides}",kind,{"shape":shape,"sides":sides}).to_mime_data();pixmap=QPixmap(180,108);pixmap.fill(QColor(24,27,31,235));painter=QPainter(pixmap);painter.setRenderHint(QPainter.RenderHint.Antialiasing);points=primitive_footprint(primitive,(0,0),(width,height),sides or None);scale=min(156/width,68/height);ox=(180-width*scale)/2;oy=6;polygon=QPolygonF([QPointF(ox+x*scale,oy+y*scale) for x,y in points]);painter.setPen(QPen(QColor("#90a4ae"),2));painter.setBrush(QColor(120,144,156,45));painter.drawPolygon(polygon);painter.setPen(QColor("#eceff1"));painter.drawText(0,78,180,28,Qt.AlignmentFlag.AlignCenter,f"{shape.replace('_',' ').title()} · {width:g}×{height:g} u");painter.end();drag=QDrag(self);drag.setMimeData(mime);drag.setPixmap(pixmap);drag.setHotSpot(QPoint(pixmap.width()//2,pixmap.height()//2));drag.exec(Qt.DropAction.CopyAction)


class SemanticPalette(QListWidget):
    COLORS={"ROOM":"#4caf50","CORRIDOR":"#2196f3","VERTICAL_CONNECTOR":"#fdd835","SOLID":"#9e9e9e","VOID":"#ef5350","REFERENCE":"#78909c"}
    def __init__(self,parent=None):
        super().__init__(parent);self.setDragEnabled(True);self.setObjectName("svgSemanticPalette")
        for kind,color in self.COLORS.items():item=QListWidgetItem(kind.title());item.setData(Qt.ItemDataRole.UserRole,kind);item.setBackground(QColor(color));item.setForeground(QColor("#ffffff"));self.addItem(item)
    def startDrag(self,_actions):
        item=self.currentItem()
        if not item:return
        kind=item.data(Qt.ItemDataRole.UserRole);color=QColor(self.COLORS[kind]);mime=DmdDropPayload(MIME_SEMANTIC,f"semantic:{kind}",kind,{}).to_mime_data();pixmap=QPixmap(128,44);pixmap.fill(color);painter=QPainter(pixmap);painter.setPen(QColor("#ffffff"));painter.drawText(pixmap.rect(),Qt.AlignmentFlag.AlignCenter,kind.title());painter.end();drag=QDrag(self);drag.setMimeData(mime);drag.setPixmap(pixmap);drag.setHotSpot(QPoint(64,22));drag.exec(Qt.DropAction.CopyAction)


class TechnicalPalette(QListWidget):
    """DMD-native card palette; icons are generated vectorially, never emoji."""
    ITEMS=(("PLAYER_SPAWN","Player Spawn"),("POINT_LIGHT","Point Light"),("PROJECTED_LIGHT","Projected Light"),("VISPORTAL","Visportal"))
    def __init__(self,parent=None):
        super().__init__(parent);self.setObjectName("technicalEntityPalette");self.setDragEnabled(True);self.setViewMode(QListWidget.ViewMode.IconMode);self.setResizeMode(QListWidget.ResizeMode.Adjust);self.setMovement(QListWidget.Movement.Static);self.setGridSize(QSize(118,82));self.setIconSize(QSize(42,42));self.setSpacing(4)
        for kind,label in self.ITEMS:item=QListWidgetItem(self._icon(kind),label);item.setData(Qt.ItemDataRole.UserRole,kind);item.setToolTip(f"Drag {label} into an orthographic Brush viewport");self.addItem(item)
    @staticmethod
    def _icon(kind):
        pixmap=QPixmap(48,48);pixmap.fill(Qt.GlobalColor.transparent);p=QPainter(pixmap);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.setPen(QPen(QColor("#80cbc4"),3));p.setBrush(QColor(38,166,154,45))
        if kind=="PLAYER_SPAWN":p.drawEllipse(18,6,12,12);p.drawLine(24,18,24,38);p.drawLine(12,27,36,27);p.drawLine(24,38,15,46);p.drawLine(24,38,33,46)
        elif kind=="POINT_LIGHT":p.drawEllipse(12,12,24,24);[p.drawLine(24,2,24,8),p.drawLine(24,40,24,46),p.drawLine(2,24,8,24),p.drawLine(40,24,46,24)]
        elif kind=="PROJECTED_LIGHT":p.drawRect(6,15,14,18);p.drawLine(20,15,43,6);p.drawLine(20,33,43,42);p.drawLine(43,6,43,42)
        else:p.drawRect(8,5,32,38);p.drawLine(13,10,35,38);p.drawLine(35,10,13,38)
        p.end();return QIcon(pixmap)
    def startDrag(self,_actions):
        item=self.currentItem()
        if not item:return
        kind=item.data(Qt.ItemDataRole.UserRole);mime=DmdDropPayload(MIME_TECHNICAL,f"technical:{kind}",kind,{}).to_mime_data();drag=QDrag(self);drag.setMimeData(mime);drag.setPixmap(item.icon().pixmap(48,48));drag.setHotSpot(QPoint(24,24));drag.exec(Qt.DropAction.CopyAction)


class SvgCandidatePreview(QLabel):
    """Compact, draggable preview card for the transient physical candidate."""
    def __init__(self,parent=None):
        super().__init__("Load an SVG to preview");self.setObjectName("svgCandidateDragPreview");self.setAlignment(Qt.AlignmentFlag.AlignCenter);self.setMinimumHeight(112);self.setStyleSheet("QLabel { background:#181b1f; border:1px solid #455a64; border-radius:4px; color:#90a4ae; }");self._candidate=None;self._press=None
    def set_candidate(self,candidate,brush_count=0):
        self._candidate=candidate
        if candidate is None:self.clear();self.setText("Load an SVG to preview");return
        pixmap=QPixmap(220,104);pixmap.fill(QColor("#181b1f"));p=QPainter(pixmap);p.setRenderHint(QPainter.RenderHint.Antialiasing);all_points=[point for footprint in candidate.transformed() for point in footprint];xs=[v[0] for v in all_points];ys=[v[1] for v in all_points];width=max(max(xs)-min(xs),1e-9);height=max(max(ys)-min(ys),1e-9);scale=min(188/width,70/height);ox=(220-width*scale)/2;oy=7
        p.setPen(QPen(QColor("#26c6da"),2));p.setBrush(QColor(38,198,218,45))
        for footprint in candidate.transformed():p.drawPolygon(QPolygonF([QPointF(ox+(x-min(xs))*scale,oy+(y-min(ys))*scale) for x,y in footprint]))
        p.setPen(QColor("#eceff1"));p.drawText(0,80,220,20,Qt.AlignmentFlag.AlignCenter,f"{candidate.construction.title()} · {brush_count} brushes · drag to viewport");p.end();self.setPixmap(pixmap)
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:self._press=event.position().toPoint()
        super().mousePressEvent(event)
    def mouseMoveEvent(self,event):
        if self._candidate is None or self._press is None or not (event.buttons()&Qt.MouseButton.LeftButton):return
        if (event.position().toPoint()-self._press).manhattanLength()<QApplication.startDragDistance():return
        mime=DmdDropPayload(MIME_SVG_CANDIDATE,self._candidate.candidate_id,"SVG_CANDIDATE",{"source_path":self._candidate.source_path}).to_mime_data();drag=QDrag(self);drag.setMimeData(mime);drag.setPixmap(self.pixmap());drag.setHotSpot(QPoint(self.width()//2,self.height()//2));drag.exec(Qt.DropAction.CopyAction);self._press=None


class ContextualToolsPanel(QWidget):
    """One stable dock whose contents follow the active workspace."""
    brush_action_requested=Signal(str)
    svg_action_requested=Signal(str)
    svg_create_requested=Signal(str,str)
    svg_regular_polygon_requested=Signal(int)
    semantic_assign_requested=Signal(str)
    deck_action_requested=Signal(str)
    deck_selected=Signal(str)
    technical_quick_create_requested=Signal(str)
    def __init__(self,workspace,parent=None):
        super().__init__(parent);self.workspace=workspace;self.stack=QStackedWidget();self.pages={}
        svg=QWidget();svg_layout=QVBoxLayout(svg);svg_layout.setContentsMargins(6,6,6,6);svg_layout.addWidget(QLabel("SVG Tools"));svg_tabs=QTabWidget();create_page=QWidget();create_layout=QVBoxLayout(create_page);create_layout.addWidget(QLabel("Shapes · Structural Shapes"));self.primitive_palette=PrimitivePalette();self.primitive_palette.itemDoubleClicked.connect(self._palette_activated);create_layout.addWidget(self.primitive_palette,1);draw_polyline=QPushButton("Draw Polygon / Polyline");draw_polyline.setObjectName("drawPolylineButton");draw_polyline.setToolTip("Click nodes · click first node or Enter to close · Esc cancels");draw_polyline.clicked.connect(lambda:self.svg_action_requested.emit("begin_polyline"));create_layout.addWidget(draw_polyline);edit=QWidget();edit_layout=QVBoxLayout(edit)
        draw_shape=QPushButton("Draw Shape");draw_shape.setObjectName("drawShapeButton");draw_shape.setToolTip("Right-drag a closed Rectangle in the SVG XY plane; release is provisional");draw_shape.clicked.connect(workspace.views["SVG"].begin_draw_shape);self.accept_draw_vector=QPushButton("Accept Draw Shape");self.cancel_draw_vector=QPushButton("Cancel Draw Shape");self.accept_draw_vector.clicked.connect(workspace.views["SVG"].accept_draw_shape);self.cancel_draw_vector.clicked.connect(workspace.views["SVG"].cancel_draw_shape);self.accept_draw_vector.hide();self.cancel_draw_vector.hide();workspace.views["SVG"].draw_candidate_changed.connect(self.accept_draw_vector.setVisible);workspace.views["SVG"].draw_candidate_changed.connect(self.cancel_draw_vector.setVisible);create_layout.addWidget(draw_shape);create_layout.addWidget(self.accept_draw_vector);create_layout.addWidget(self.cancel_draw_vector)
        draw_shape.setToolTip("Left-drag a closed Rectangle in the SVG XY plane; live dimensions are shown; release is provisional")
        for text,key in (("Duplicate","duplicate"),("Mirror X","mirror_x"),("Mirror Y","mirror_y"),("Snap Connection","snap_connection"),("Corner Radius…","radius"),("Use Standard Curve Quality","approve_curve_approximation"),("Toggle Authoring Lock","toggle_authoring_lock")):
            button=QPushButton(text);button.clicked.connect(lambda checked=False,value=key:self.svg_action_requested.emit(value));edit_layout.addWidget(button)
        svg_transform=NumericTransformPanel(TransformCapabilities(("X","Y"),("Z",),("X","Y"),False),"svgTransform");precision=QGroupBox("Precision Transform");precision.setCheckable(True);precision.setChecked(False);precision_body=QWidget();precision_layout=QVBoxLayout(precision_body);precision_layout.setContentsMargins(0,0,0,0);precision_layout.addWidget(svg_transform);precision_box=QVBoxLayout(precision);precision_box.addWidget(precision_body);precision_body.hide();precision.toggled.connect(precision_body.setVisible);edit_layout.addWidget(precision);edit_layout.addStretch();semantic=QWidget();semantic_layout=QVBoxLayout(semantic);semantic_layout.addWidget(QLabel("Double-click assigns to selection.\nDrag a color directly onto a vector."));self.semantic_palette=SemanticPalette();self.semantic_palette.itemDoubleClicked.connect(lambda item:self.semantic_assign_requested.emit(item.data(Qt.ItemDataRole.UserRole)));semantic_layout.addWidget(self.semantic_palette);semantic_layout.addStretch();deck=QWidget();deck_layout=QVBoxLayout(deck);self.deck_current=QComboBox();self.deck_current.setObjectName("svgCurrentDeck");self.deck_current.currentIndexChanged.connect(lambda _index:self.deck_selected.emit(str(self.deck_current.currentData() or "")));self.deck_status=QLabel("No active Deck");self.deck_status.setObjectName("svgDeckStatus");self.deck_name=QLineEdit();self.deck_name.setPlaceholderText("Deck name");deck_layout.addWidget(QLabel("Current Deck"));deck_layout.addWidget(self.deck_current);deck_layout.addWidget(self.deck_status);deck_layout.addWidget(self.deck_name)
        for text,key,name in (("Create Deck from Selection","create","svgCreateDeckButton"),("Assign Selection","assign","svgAssignDeckButton"),("Remove Selection","remove","svgRemoveDeckButton"),("Rename Deck","rename","svgRenameDeckButton"),("Move Up","up","svgDeckUpButton"),("Move Down","down","svgDeckDownButton"),("Focus Deck","focus","svgFocusDeckButton"),("Show All Decks","show_all","svgShowAllDecksButton")):
            button=QPushButton(text);button.setObjectName(name);button.clicked.connect(lambda checked=False,value=key:self.deck_action_requested.emit(value));deck_layout.addWidget(button)
        deck_layout.addStretch();svg_tabs.addTab(create_page,"Create");svg_tabs.addTab(edit,"Edit");svg_tabs.addTab(semantic,"Semantic");svg_tabs.addTab(deck,"Deck");svg_layout.addWidget(svg_tabs);self.svg_transform=svg_transform;self.svg_tabs=svg_tabs;self.pages["SVG"]=svg

        assembly=QWidget();layout=QVBoxLayout(assembly);layout.setContentsMargins(6,6,6,6);layout.addWidget(QLabel("2.5D Extrusion"));self.assembly_selection=workspace.assembly_mode;layout.addWidget(workspace.assembly_status);layout.addWidget(workspace.extrusion_panel,1);self.pages["ASSEMBLY"]=assembly
        brush=QWidget();brush_layout=QVBoxLayout(brush);brush_layout.addWidget(QLabel("Brush Tools"));brush_tabs=QTabWidget();create_brush=QWidget();create_form=QVBoxLayout(create_brush);primitive=QGroupBox("Create in Viewport");primitive.setObjectName("drawBrushGroup");primitive_layout=QVBoxLayout(primitive);activate_brush=QPushButton("Draw Brush");activate_brush.setObjectName("drawBrushButton");activate_brush.clicked.connect(lambda:self._activate_brush_tool(workspace));draw_path=QPushButton("Draw Polygon / Polyline");draw_path.setObjectName("brushDrawPathButton");draw_path.setToolTip("Click the first node to close a shape; Enter keeps an open polyline");draw_path.clicked.connect(lambda:workspace.views["BRUSH"].begin_authored_path());select_tool=QPushButton("Return to Select");select_tool.clicked.connect(lambda:workspace.views["BRUSH"].set_authoring_tool("SELECT"));self.accept_authored_shape=QPushButton("Accept Shape / Path");self.accept_authored_shape.clicked.connect(workspace.views["BRUSH"].accept_authored_path);self.generate_authored_brush=QPushButton("Generate Brush from Closed Shape");self.generate_authored_brush.clicked.connect(workspace.views["BRUSH"].generate_authored_path_brush);self.cancel_authored_shape=QPushButton("Cancel Shape / Path");self.cancel_authored_shape.clicked.connect(workspace.views["BRUSH"].cancel_authored_path);self.accept_draw_brush=QPushButton("Accept Draw Brush");self.accept_draw_brush.setObjectName("acceptDrawBrushButton");self.accept_draw_brush.clicked.connect(workspace.views["BRUSH"].accept_draw_candidate);self.cancel_draw_brush=QPushButton("Cancel Draw Brush");self.cancel_draw_brush.setObjectName("cancelDrawBrushButton");self.cancel_draw_brush.clicked.connect(workspace.views["BRUSH"].cancel_draw_candidate)
        for control in (self.accept_authored_shape,self.generate_authored_brush,self.cancel_authored_shape,self.accept_draw_brush,self.cancel_draw_brush):control.hide()
        workspace.views["BRUSH"].draw_candidate_changed.connect(self.set_draw_candidate_active);workspace.views["BRUSH"].authored_path_changed.connect(self.set_authored_path_active)
        for control in (activate_brush,draw_path,select_tool,self.accept_authored_shape,self.generate_authored_brush,self.cancel_authored_shape,self.accept_draw_brush,self.cancel_draw_brush):primitive_layout.addWidget(control)
        create_form.addWidget(primitive);self.creation_options=QGroupBox("Draw Brush Settings");self.creation_options.setCheckable(True);self.creation_options.setChecked(False);creation_body=QWidget();creation_fields=QFormLayout(creation_body);self.brush_base_z=QDoubleSpinBox();self.brush_base_z.setRange(-100000,100000);self.brush_height=QDoubleSpinBox();self.brush_height.setRange(1,100000);self.brush_height.setValue(128);creation_fields.addRow("Base Z",self.brush_base_z);creation_fields.addRow("Height",self.brush_height);creation_layout=QVBoxLayout(self.creation_options);creation_layout.addWidget(creation_body);creation_body.hide();self.creation_options.toggled.connect(creation_body.setVisible);create_form.addWidget(self.creation_options)
        candidate=QGroupBox("Vector Import · SVG Candidate");candidate.setObjectName("svgBrushCandidateGroup");candidate_form=QFormLayout(candidate);self.svg_candidate_path=QLineEdit();self.svg_candidate_path.setObjectName("svgCandidatePath");self.svg_candidate_path.setReadOnly(True);self.svg_candidate_path.setPlaceholderText("No transient SVG loaded");candidate_form.addRow("Source",self.svg_candidate_path);load_candidate=QPushButton("Load SVG Candidate…");load_candidate.setObjectName("loadSvgCandidateButton");load_candidate.clicked.connect(lambda:self.brush_action_requested.emit("svg_candidate_load"));candidate_form.addRow(load_candidate)
        self.svg_candidate_construction=QComboBox();self.svg_candidate_construction.setObjectName("svgCandidateConstruction");self.svg_candidate_construction.addItems(("SOLID","HOLLOW"));candidate_form.addRow("Construction",self.svg_candidate_construction);self.svg_candidate_walls=QCheckBox("Walls");self.svg_candidate_floor=QCheckBox("Floor");self.svg_candidate_ceiling=QCheckBox("Ceiling")
        for control in (self.svg_candidate_walls,self.svg_candidate_floor,self.svg_candidate_ceiling):control.setChecked(True)
        component_row=QWidget();component_layout=QHBoxLayout(component_row);component_layout.setContentsMargins(0,0,0,0)
        for control in (self.svg_candidate_walls,self.svg_candidate_floor,self.svg_candidate_ceiling):component_layout.addWidget(control)
        candidate_form.addRow("Hollow parts",component_row);self.svg_candidate_wall_thickness=QDoubleSpinBox();self.svg_candidate_floor_thickness=QDoubleSpinBox();self.svg_candidate_ceiling_thickness=QDoubleSpinBox()
        for control,value in ((self.svg_candidate_wall_thickness,16),(self.svg_candidate_floor_thickness,8),(self.svg_candidate_ceiling_thickness,8)):control.setRange(.01,100000);control.setValue(value);control.setSuffix(" u")
        candidate_form.addRow("Wall thickness",self.svg_candidate_wall_thickness);candidate_form.addRow("Floor thickness",self.svg_candidate_floor_thickness);candidate_form.addRow("Ceiling thickness",self.svg_candidate_ceiling_thickness)
        self.svg_candidate_x=QDoubleSpinBox();self.svg_candidate_y=QDoubleSpinBox();self.svg_candidate_rotation=QDoubleSpinBox();self.svg_candidate_scale_x=QDoubleSpinBox();self.svg_candidate_scale_y=QDoubleSpinBox()
        for control in (self.svg_candidate_x,self.svg_candidate_y):control.setRange(-100000,100000);control.setSuffix(" u")
        self.svg_candidate_rotation.setRange(-3600,3600);self.svg_candidate_rotation.setSuffix("°");candidate_form.addRow("Move X",self.svg_candidate_x);candidate_form.addRow("Move Y",self.svg_candidate_y);candidate_form.addRow("Rotate Z",self.svg_candidate_rotation)
        for control in (self.svg_candidate_scale_x,self.svg_candidate_scale_y):control.setRange(-100,100);control.setSuffix(" % delta")
        candidate_form.addRow("Scale X",self.svg_candidate_scale_x);candidate_form.addRow("Scale Y",self.svg_candidate_scale_y);self.svg_candidate_mirror_x=QCheckBox("Mirror X");self.svg_candidate_mirror_y=QCheckBox("Mirror Y");mirror_row=QWidget();mirror_layout=QHBoxLayout(mirror_row);mirror_layout.setContentsMargins(0,0,0,0);mirror_layout.addWidget(self.svg_candidate_mirror_x);mirror_layout.addWidget(self.svg_candidate_mirror_y);candidate_form.addRow("Mirror",mirror_row)
        self.svg_candidate_preview=SvgCandidatePreview();candidate_form.insertRow(2,self.svg_candidate_preview);self.accept_candidate=QPushButton("Accept Candidate");self.accept_candidate.setObjectName("acceptSvgCandidateButton");self.accept_candidate.clicked.connect(lambda:self.brush_action_requested.emit("svg_candidate_accept"));self.clear_candidate=QPushButton("Cancel Candidate");self.clear_candidate.setObjectName("clearSvgCandidateButton");self.clear_candidate.clicked.connect(lambda:self.brush_action_requested.emit("svg_candidate_clear"));self.accept_candidate.hide();self.clear_candidate.hide();candidate_form.addRow(self.accept_candidate);candidate_form.addRow(self.clear_candidate);self.svg_candidate_status=QLabel("Import an SVG to create a transient candidate.");self.svg_candidate_status.setObjectName("svgCandidateStatus");self.svg_candidate_status.setWordWrap(True);candidate_form.addRow(self.svg_candidate_status)
        self.svg_candidate_options=QGroupBox("Detailed SVG Options");self.svg_candidate_options.setObjectName("svgCandidateDetailedOptions");self.svg_candidate_options.setCheckable(True);self.svg_candidate_options.setChecked(False);options_body=QWidget();options_form=QFormLayout(options_body)
        for label,control in (("Wall Thickness",self.svg_candidate_wall_thickness),("Floor Thickness",self.svg_candidate_floor_thickness),("Ceiling Thickness",self.svg_candidate_ceiling_thickness),("Move X",self.svg_candidate_x),("Move Y",self.svg_candidate_y),("Rotate Z",self.svg_candidate_rotation),("Scale X",self.svg_candidate_scale_x),("Scale Y",self.svg_candidate_scale_y),("Mirror",mirror_row)):
            old_label=candidate_form.labelForField(control)
            if old_label:old_label.hide()
            options_form.addRow(label,control)
        option_layout=QVBoxLayout(self.svg_candidate_options);option_layout.addWidget(options_body);options_body.setVisible(False);self.svg_candidate_options.toggled.connect(options_body.setVisible);candidate_form.addRow(self.svg_candidate_options);create_form.addWidget(candidate);create_form.addStretch();self._candidate_form=candidate_form;self._candidate_component_row=component_row;self._candidate_options_form=options_form;self.svg_candidate_construction.currentTextChanged.connect(self._candidate_visibility);self.svg_candidate_walls.toggled.connect(self._candidate_visibility);self.svg_candidate_floor.toggled.connect(self._candidate_visibility);self.svg_candidate_ceiling.toggled.connect(self._candidate_visibility);self._candidate_visibility()
        for control in (self.brush_base_z,self.brush_height,self.svg_candidate_wall_thickness,self.svg_candidate_floor_thickness,self.svg_candidate_ceiling_thickness,self.svg_candidate_x,self.svg_candidate_y,self.svg_candidate_rotation,self.svg_candidate_scale_x,self.svg_candidate_scale_y):control.valueChanged.connect(lambda _value:self.brush_action_requested.emit("svg_candidate_live_preview"))
        self.svg_candidate_construction.currentTextChanged.connect(lambda _value:self.brush_action_requested.emit("svg_candidate_live_preview"))
        for control in (self.svg_candidate_walls,self.svg_candidate_floor,self.svg_candidate_ceiling,self.svg_candidate_mirror_x,self.svg_candidate_mirror_y):control.toggled.connect(lambda _value:self.brush_action_requested.emit("svg_candidate_live_preview"))
        self.brush_transform=NumericTransformPanel(TransformCapabilities(("X","Y","Z"),("Z",),("X","Y","Z"),False),"brushTransform");self.brush_transform_reason=QLabel("Select a brush or physical group.");self.brush_transform_reason.setObjectName("brushTransformReason");self.brush_transform_reason.setWordWrap(True);edit_brush=QWidget();edit_brush_layout=QVBoxLayout(edit_brush);geometry=QGroupBox("Geometry");geometry_layout=QVBoxLayout(geometry);self.edit_reason=QLabel("Select one Brush, or a Face for Extrude.");self.edit_reason.setObjectName("brushEditReason")
        self.extrude_face_button=QPushButton("Extrude Face (E)");self.extrude_face_button.setObjectName("extrudeFaceButton");self.extrude_face_button.clicked.connect(lambda:self.brush_action_requested.emit("extrude_face"));self.clip_button=QPushButton("Clip");self.clip_button.setObjectName("clipButton");self.clip_button.clicked.connect(lambda:self.brush_action_requested.emit("begin_clip"));self.split_button=QPushButton("Split");self.split_button.setObjectName("splitButton");self.split_button.clicked.connect(lambda:self.brush_action_requested.emit("begin_split"));geometry_layout.addWidget(self.extrude_face_button);geometry_layout.addWidget(self.clip_button);geometry_layout.addWidget(self.split_button);geometry_layout.addWidget(self.edit_reason);self.clip_context=QGroupBox("Clip result");self.clip_context.setObjectName("clipContext");clip_layout=QVBoxLayout(self.clip_context)
        for text,key,name in (("Keep Front (F)","clip_keep_front","clipKeepFrontButton"),("Keep Back (B)","clip_keep_back","clipKeepBackButton"),("Keep Both (O)","clip_keep_both","clipKeepBothButton"),("Apply","clip_apply","clipApplyButton")):
            button=QPushButton(text);button.setObjectName(name);button.clicked.connect(lambda checked=False,value=key:self.brush_action_requested.emit(value));clip_layout.addWidget(button);setattr(self,name,button)
        self.clip_context.hide();edit_brush_layout.addWidget(geometry);edit_brush_layout.addWidget(self.clip_context);transform_group=QGroupBox("Precision Transform");transform_group.setCheckable(True);transform_group.setChecked(False);transform_body=QWidget();transform_body_layout=QVBoxLayout(transform_body);transform_body_layout.setContentsMargins(0,0,0,0);transform_body_layout.addWidget(self.brush_transform);transform_body_layout.addWidget(self.brush_transform_reason);transform_group_layout=QVBoxLayout(transform_group);transform_group_layout.addWidget(transform_body);transform_body.hide();transform_group.toggled.connect(transform_body.setVisible);edit_brush_layout.addWidget(transform_group);ownership=QGroupBox("Ownership / State");ownership_layout=QVBoxLayout(ownership)
        for text,key in (("Group / Ungroup","contextual_group"),("Lock / Unlock","contextual_lock")):
            button=QPushButton(text);button.clicked.connect(lambda checked=False,value=key:self.brush_action_requested.emit(value));ownership_layout.addWidget(button)
        edit_brush_layout.addWidget(ownership);edit_brush_layout.addStretch();csg=QWidget();csg_layout=QVBoxLayout(csg);csg_layout.addWidget(QLabel("Boolean · explicit roles are required only for Subtract"));self.csg_reason=QLabel("Select compatible individual Brushes.");self.csg_reason.setObjectName("csgSelectionReason");self.csg_target_label=QLabel("Target: not set");self.csg_target_label.setObjectName("csgTargetLabel");self.csg_cutter_label=QLabel("Cutter: not set");self.csg_cutter_label.setObjectName("csgCutterLabel");csg_layout.addWidget(self.csg_target_label);csg_layout.addWidget(self.csg_cutter_label)
        for text,key,name in (("Set Selection as Target","csg_set_target","csgTargetButton"),("Set Selection as Cutter","csg_set_cutter","csgCutterButton"),("Swap Target / Cutter","csg_swap","csgSwapButton"),("Subtract Target − Cutter","csg_subtract","csgSubtractButton"),("Intersect Selected","csg_intersect","csgIntersectButton"),("Union Selected","csg_merge","csgUnionButton")):
            button=QPushButton(text);button.setObjectName(name);button.clicked.connect(lambda checked=False,value=key:self.brush_action_requested.emit(value));csg_layout.addWidget(button);setattr(self,name,button)
        csg_layout.addWidget(self.csg_reason);shell_group=QGroupBox("Shell Construction");shell_group.setCheckable(True);shell_group.setChecked(False);shell_body=QWidget();shell_form=QFormLayout(shell_body)
        self.shell_thickness=QDoubleSpinBox();self.shell_thickness.setObjectName("shellThickness");self.shell_thickness.setRange(.01,100000);self.shell_thickness.setValue(16);self.shell_thickness.setSuffix(" u");shell_form.addRow("Thickness",self.shell_thickness);self.shell_button=QPushButton("Shell");self.shell_button.setObjectName("shellButton");self.shell_button.clicked.connect(lambda:self.brush_action_requested.emit("csg_shell"));shell_form.addRow(self.shell_button);shell_layout=QVBoxLayout(shell_group);shell_layout.addWidget(shell_body);shell_body.hide();shell_group.toggled.connect(shell_body.setVisible);csg_layout.addWidget(shell_group)
        csg_layout.addStretch();technical=QWidget();technical_layout=QVBoxLayout(technical);technical_layout.addWidget(QLabel("Drag into the viewport, or double-click to place inside the selected Brushes"));self.technical_palette=TechnicalPalette();self.technical_palette.itemDoubleClicked.connect(lambda item:self.technical_quick_create_requested.emit(item.data(Qt.ItemDataRole.UserRole)));technical_layout.addWidget(self.technical_palette,1)
        self.visportal_opening_button=QPushButton("Create Visportal from Opening");self.visportal_opening_button.setObjectName("visportalOpeningButton");self.visportal_opening_button.clicked.connect(lambda:self.brush_action_requested.emit("create_visportal_from_opening"));self.visportal_opening_button.setEnabled(False);technical_layout.addWidget(self.visportal_opening_button);self.visportal_opening_reason=QLabel("Select one resolved Opening to enable this contextual action.");self.visportal_opening_reason.setObjectName("visportalOpeningReason");self.visportal_opening_reason.setWordWrap(True);technical_layout.addWidget(self.visportal_opening_reason)
        self.auto_light_propose=QPushButton("Create Lighting Proposal");self.auto_light_propose.setObjectName("autoLightProposalButton");self.auto_light_propose.clicked.connect(lambda:self.brush_action_requested.emit("propose_auto_lights"));technical_layout.addWidget(self.auto_light_propose);self.auto_light_active=QWidget();active_layout=QHBoxLayout(self.auto_light_active);active_layout.setContentsMargins(0,0,0,0);accept_light=QPushButton("Accept");accept_light.setObjectName("acceptAutoLightButton");accept_light.clicked.connect(lambda:self.brush_action_requested.emit("accept_auto_lights"));cancel_light=QPushButton("Cancel");cancel_light.setObjectName("cancelAutoLightButton");cancel_light.clicked.connect(lambda:self.brush_action_requested.emit("cancel_auto_lights"));active_layout.addWidget(accept_light);active_layout.addWidget(cancel_light);self.auto_light_active.hide();technical_layout.addWidget(self.auto_light_active)
        technical_layout.addStretch();brush_tabs.addTab(create_brush,"Create");brush_tabs.addTab(edit_brush,"Edit");brush_tabs.addTab(csg,"CSG");brush_tabs.addTab(technical,"Technical");brush_layout.addWidget(brush_tabs);self.brush_tabs=brush_tabs;self.pages["BRUSH"]=brush
        spatial=self._page("3D Tools",("Frame Selection (F)","Frame All (Home)","RMB look in FREE · RMB pan otherwise · Wheel moves camera"));self.camera_fov=QDoubleSpinBox();self.camera_fov.setObjectName("cameraVerticalFov");self.camera_fov.setRange(20,120);self.camera_fov.setSuffix("° vertical");self.camera_fov.setValue(workspace.views["3D"].navigation.free.state.fov_y);self.camera_fov.valueChanged.connect(workspace.set_perspective_fov);spatial.layout().insertWidget(1,QLabel("Camera FOV"));spatial.layout().insertWidget(2,self.camera_fov);self.pages["3D"]=spatial
        for name in WORKSPACES:self.stack.addWidget(self.pages[name])
        self.scroll=QScrollArea();self.scroll.setObjectName("contextualToolsScroll");self.scroll.setWidgetResizable(True);self.scroll.setFrameShape(QScrollArea.Shape.NoFrame);self.scroll.setWidget(self.stack);outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.addWidget(self.scroll);workspace.changed.connect(self.set_workspace)
    @staticmethod
    def _form_visible(form,widget,visible):
        widget.setVisible(visible);label=form.labelForField(widget)
        if label:label.setVisible(visible)
    def _candidate_visibility(self,*_args):
        hollow=self.svg_candidate_construction.currentText()=="HOLLOW";self._candidate_component_row.setVisible(hollow);label=self._candidate_form.labelForField(self._candidate_component_row)
        if label:label.setVisible(hollow)
        for control,visible in ((self.svg_candidate_wall_thickness,hollow and self.svg_candidate_walls.isChecked()),(self.svg_candidate_floor_thickness,hollow and self.svg_candidate_floor.isChecked()),(self.svg_candidate_ceiling_thickness,hollow and self.svg_candidate_ceiling.isChecked())):self._form_visible(self._candidate_options_form,control,visible)
    def set_candidate_active(self,active):self.accept_candidate.setVisible(bool(active));self.clear_candidate.setVisible(bool(active))
    def set_draw_candidate_active(self,active):self.accept_draw_brush.setVisible(bool(active));self.cancel_draw_brush.setVisible(bool(active))
    def set_authored_path_active(self,provisional,closed):
        self.accept_authored_shape.setVisible(bool(provisional));self.cancel_authored_shape.setVisible(bool(provisional));self.generate_authored_brush.setVisible(bool(provisional and closed));self.generate_authored_brush.setEnabled(bool(provisional and closed));self.generate_authored_brush.setToolTip("Creates validated physical Brush geometry from this closed shape." if closed else "Close the path before generating a Brush.")
    def set_decks(self,project):
        current=project.editor_state.get("active_deck_id") if project else None;self.deck_current.blockSignals(True);self.deck_current.clear()
        if project:
            from dmd.project.deck_authoring import DeckAuthoringService
            service=DeckAuthoringService()
            for deck in sorted(project.decks,key=lambda value:(getattr(value,"index",getattr(value,"display_order",0) or 0),value.id)):self.deck_current.addItem(deck.name,deck.id)
            index=self.deck_current.findData(current)
            if index>=0:self.deck_current.setCurrentIndex(index)
            deck_id=str(self.deck_current.currentData() or "");members=service.members(project,deck_id) if deck_id else ();state=service.state(project,deck_id).value if deck_id else "NONE";self.deck_status.setText(f"{state} · {len(members)} member(s)")
            selected=next((deck for deck in project.decks if deck.id==deck_id),None);self.deck_name.setText(selected.name if selected else "")
        else:self.deck_status.setText("No active Deck");self.deck_name.clear()
        self.deck_current.blockSignals(False)
    def _palette_activated(self,item):
        _kind,shape,sides=item.data(Qt.ItemDataRole.UserRole)
        if shape=="POLYGON" and sides:self.svg_regular_polygon_requested.emit(int(sides))
        else:self.svg_create_requested.emit("REFERENCE",shape)
    @staticmethod
    def _page(title,lines):
        page=QWidget();layout=QVBoxLayout(page);layout.setContentsMargins(6,6,6,6);layout.addWidget(QLabel(title))
        for line in lines:layout.addWidget(QLabel(line))
        layout.addStretch();return page
    def set_workspace(self,name):
        if name in WORKSPACES:self.stack.setCurrentIndex(WORKSPACES.index(name))
    def _activate_brush_tool(self,workspace):workspace.views["BRUSH"].set_authoring_tool("BRUSH",self.brush_base_z.value(),self.brush_height.value())
    def set_csg_operands(self,target,cutter):
        self.csg_target_label.setText(f"Target: {target or 'not set'}");self.csg_cutter_label.setText(f"Cutter: {cutter or 'not set'}")
    def set_clip_context(self,active,split=False):
        self.clip_context.setTitle("Split result" if split else "Clip result");self.clip_context.setVisible(bool(active));self.clipKeepFrontButton.setVisible(not split);self.clipKeepBackButton.setVisible(not split);self.clipKeepBothButton.setVisible(not split)
    @staticmethod
    def _view_selector(view):
        combo=QComboBox();combo.setObjectName("spatialViewSelector");combo.addItems([item.value for item in SpatialView]);combo.currentTextChanged.connect(view.set_view);return combo
