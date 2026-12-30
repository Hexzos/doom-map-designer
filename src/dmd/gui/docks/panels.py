from PySide6.QtCore import QSize,QTimer,Qt, Signal
from PySide6.QtGui import QColor,QDrag,QIcon,QPainter,QPixmap
from PySide6.QtWidgets import QAbstractScrollArea,QComboBox,QDoubleSpinBox,QFileDialog,QFormLayout,QHBoxLayout,QLabel,QLineEdit,QListWidget,QListWidgetItem,QPlainTextEdit,QPushButton,QScrollArea,QSizePolicy,QSplitter,QTreeWidget,QTreeWidgetItem,QUndoView,QVBoxLayout,QTabWidget,QWidget

from dmd.gui.commands import MoveVisportalTechnicalCommand,PositionVectorObjectCommand,RenameObjectCommand,ResizeVectorObjectCommand,RotateVectorObjectCommand,ScaleVectorObjectCommand,SetLightRadiusCommand,SetTechnicalPropertiesCommand,SvgAuthoringPropertyCommand,TransformPhysicalBrushesCommand,TransformPhysicalGroupsCommand,TransformTechnicalEntityCommand,push_compound_property
from dmd.project import CONSTRUCTION_TYPES,SEMANTIC_TYPES,AuthoringReadinessService,BrushSafetyService,EditableGeometryService,LocationService,PhysicalEditingService,PlaneSolidService,SealSafetyService,authoring_revision,derive_physical_status,display_kind,effective_authoring_locked,import_for_object,physical_provenance
from dmd.materials import MaterialRegistry
from dmd.materials.coverage import CATEGORIES,coverage_hint
from dmd.gui.drop_router import DmdDropPayload,MIME_MATERIAL
from dmd.project.semantic_identity import effective_semantic_name


TREE_GROUPS = (
    ("Architecture", (("ROOM", "Rooms"), ("CORRIDOR", "Corridors"), ("SOLID", "Solids"))),
    ("Connections", (("OPENING", "Openings"), ("DOOR", "Doors"))),
    ("Traversal", (("VERTICAL_CONNECTOR", "Vertical Connectors"), ("STAIR", "Stairs"), ("LIFT", "Lifts"), ("MOVING_PLATFORM", "Moving Platforms"), ("CRAWLSPACE", "Crawlspaces"))),
    ("Planning", (("SHAFT", "Shafts"), ("VOID", "Voids"), ("REFERENCE", "References"))),
)


class ProjectPanel(QWidget):
    def __init__(self, selection, parent=None):
        super().__init__(parent);self.selection=selection;self.project=None;self.tree=QTreeWidget();self.tree.setHeaderLabels(["Project"]);self.tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection);layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.addWidget(self.tree);self.tree.itemSelectionChanged.connect(self._tree_changed);selection.changed.connect(self._selection_changed)
    def set_project(self,project):
        self.project=project;selected=self.selection.selected_ids;self.tree.blockSignals(True);self.tree.clear()
        if project is None:self.tree.blockSignals(False);return
        sources=QTreeWidgetItem(self.tree,["Sources"])
        authored=QTreeWidgetItem(sources,["Authored Geometry [PROJECT_NATIVE]"])
        authored.setToolTip(0,"Project-owned DMD geometry · no external SVG required")
        for obj in sorted((value for value in project.semantic_world.objects if value.source_id is None),key=lambda value:value.name):
            self._object_item(authored,obj)
        for source in project.sources:
            sessions=[value for value in project.imports if value.source_id==source.id];state=sessions[0].state.value if sessions else "SOURCE";marker="🔒" if state=="COMMITTED" else "?" if state=="IMPORTED" else "●"
            item=QTreeWidgetItem(sources,[f"{marker} {source.filename or source.path} [{state}]"]);item.setData(0,Qt.ItemDataRole.UserRole,source.id)
            for session in sessions:child=QTreeWidgetItem(item,[f"Import [{session.state.value}]"]);child.setToolTip(0,session.id)
        meshes=QTreeWidgetItem(self.tree,["Imported Meshes"])
        for mesh in sorted(project.imported_meshes,key=lambda value:value.name):
            source=next((value for value in project.sources if value.id==mesh.source_id),None);missing=" · Missing Source" if source and not source.is_available(project.document_path) else "";state="Visible" if mesh.visible else "Hidden"
            item=QTreeWidgetItem(meshes,[f"{mesh.name} · {state}{missing}"]);item.setData(0,Qt.ItemDataRole.UserRole,mesh.id);item.setToolTip(0,f"IMPORTED_SOURCE_GEOMETRY · {len(mesh.mesh.vertices)} vertices · {len(mesh.mesh.faces)} faces")
        locations=QTreeWidgetItem(self.tree,["Locations"])
        for zone in LocationService().all(project):
            item=QTreeWidgetItem(locations,[zone.display_name]);item.setToolTip(0,f"{zone.internal_name} · {len(zone.member_object_ids)} object(s)")
        unresolved=[];decks_root=QTreeWidgetItem(self.tree,["Decks"])
        for deck in sorted(project.decks,key=lambda value:(getattr(value,"index",getattr(value,"display_order",0) or 0),value.id)):
            from dmd.project.deck_authoring import DeckAuthoringService
            service=DeckAuthoringService();deck_objects=list(service.members(project,deck.id));state=service.state(project,deck.id).value;order=getattr(deck,"index",getattr(deck,"display_order",0));base=getattr(deck,"base_z",getattr(deck,"reference_z",0) or 0);label=f"{deck.name} · {state} · {len(deck_objects)}";deck_item=QTreeWidgetItem(decks_root,[label]);deck_item.setToolTip(0,f"Deck ID {deck.id} · authoring order {order} · physical Base Z {base:g}");deck_item.setData(0,Qt.ItemDataRole.UserRole,deck.id);deck_item.setData(0,Qt.ItemDataRole.UserRole+1,deck.id)
            for group_name,categories in TREE_GROUPS:
                category_items=[]
                for kind,label in categories:
                    objects=sorted((obj for obj in deck_objects if display_kind(obj.kind)==kind and obj.properties.get("semantic_resolved") is not False),key=lambda obj:obj.name)
                    if objects:category_items.append((label,objects))
                if category_items:
                    group=QTreeWidgetItem(deck_item,[group_name])
                    for label,objects in category_items:
                        category=QTreeWidgetItem(group,[label])
                        for obj in objects:self._object_item(category,obj)
            unresolved.extend(obj for obj in deck_objects if display_kind(obj.kind) not in SEMANTIC_TYPES or obj.properties.get("semantic_resolved") is False)
        if unresolved:
            root=QTreeWidgetItem(self.tree,["Unresolved"])
            for obj in sorted(unresolved,key=lambda value:value.name):self._object_item(root,obj,"? ")
        physical_root=QTreeWidgetItem(self.tree,["Brushes"]);manual_root=QTreeWidgetItem(physical_root,["Manual"]);editing=PhysicalEditingService()
        for physical in sorted(project.physical_world.objects,key=lambda value:value.name):
            semantic=next((item for item in project.semantic_world.objects if item.id==physical.semantic_object_id),None);display_name=effective_semantic_name(semantic,1) if semantic is not None else physical.name
            parent=manual_root if physical_provenance(physical).value=="MANUAL_PHYSICAL" else physical_root;group=QTreeWidgetItem(parent,[f"{display_name} · {len(physical.brushes)} Brush(es)"]);group.setData(0,Qt.ItemDataRole.UserRole,physical.id);group.setToolTip(0,f"{physical_provenance(physical).value} · {physical.id}")
            for index,brush_id in enumerate(editing.brush_ids(physical)):
                child=QTreeWidgetItem(group,[f"Brush {index+1}"]);child.setData(0,Qt.ItemDataRole.UserRole,brush_id);child.setToolTip(0,brush_id)
        openings_root=QTreeWidgetItem(self.tree,["Structural Openings"])
        for opening in project.physical_world.openings:
            item=QTreeWidgetItem(openings_root,[f"{opening.get('source','?')} ↔ {opening.get('target','?')} · {opening.get('type','OPENING')}"]);item.setData(0,Qt.ItemDataRole.UserRole,opening.get("id"));item.setToolTip(0,f"Resolved structural opening · {opening.get('bounds','bounds unavailable')}")
        technical=QTreeWidgetItem(self.tree,["Technical"]);branches={kind:QTreeWidgetItem(technical,[label]) for kind,label in (("PLAYER_SPAWN","Player Spawns"),("LIGHT","Lights"),("VISPORTAL","Visportals"))}
        for entity in project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()):item=QTreeWidgetItem(branches.get(entity.get("kind"),technical),[f"{entity.get('name')} · {entity.get('light_type',entity.get('kind'))}"]);item.setData(0,Qt.ItemDataRole.UserRole,entity.get("id"));item.setToolTip(0,str(entity))
        self.tree.expandToDepth(2);self.tree.blockSignals(False);self._selection_changed(selected)
    @staticmethod
    def _object_item(parent,obj,prefix=""):
        item=QTreeWidgetItem(parent,[prefix+effective_semantic_name(obj,1)]);item.setData(0,Qt.ItemDataRole.UserRole,obj.id);item.setToolTip(0,f"{display_kind(obj.kind)} · {obj.id}");return item
    def item_for_id(self,object_id):
        root=self.tree.invisibleRootItem();stack=[root.child(index) for index in range(root.childCount())]
        while stack:
            item=stack.pop()
            if item.data(0,Qt.ItemDataRole.UserRole)==object_id:return item
            stack.extend(item.child(index) for index in range(item.childCount()))
        return None
    def _tree_changed(self):
        ids=[item.data(0,Qt.ItemDataRole.UserRole) for item in self.tree.selectedItems() if item.data(0,Qt.ItemDataRole.UserRole)];semantic={obj.id for obj in self.project.semantic_world.objects} if self.project else set();physical={obj.id for obj in self.project.physical_world.objects} if self.project else set();brushes={ref.id for ref in PhysicalEditingService().refs(self.project)} if self.project else set();technical={item.get("id") for item in self.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",())} if self.project else set();openings={item.get("id") for item in self.project.physical_world.openings} if self.project else set();meshes={item.id for item in self.project.imported_meshes} if self.project else set();decks={item.id for item in self.project.decks} if self.project else set();allowed=semantic|physical|brushes|technical|openings|meshes|decks;self.selection.set_selection(value for value in ids if value in allowed)
    def _selection_changed(self,ids):
        self.tree.blockSignals(True);self.tree.clearSelection()
        for object_id in ids:
            item=self.item_for_id(object_id)
            if item:item.setSelected(True);self.tree.scrollToItem(item)
        self.tree.blockSignals(False)


class InspectorPanel(QWidget):
    def __init__(self,selection,document,parent=None):
        super().__init__(parent);self.selection=selection;self.document=document;self.project=None;self.objects=[];self.object=None;self.technical_target=None;self.physical_targets=();self.title=QLabel("No Selection");self.name=QLineEdit();self.semantic=QComboBox();self.semantic.addItems(("UNRESOLVED",)+SEMANTIC_TYPES);self.source=QLabel("—");self.source_id=QLabel("—");self.geometry_origin=QLabel("—");self.resolution=QLabel("—");self.confidence=QLabel("—");self.source_state=QLabel("—");self.deck=QComboBox();self.construction=QComboBox();self.construction.addItems(CONSTRUCTION_TYPES);self.height=self._spin();self.thickness=self._spin();self.base_z=self._spin(-100000,100000);self.x=self._spin(-100000,100000);self.y=self._spin(-100000,100000);self.width=self._spin();self.geometry_height=self._spin();self.rotation=self._spin(-360000,360000);self.scale_x=self._spin(-1000,1000);self.scale_y=self._spin(-1000,1000);self.technical_classname=QLabel("—");self.technical_yaw=self._spin(-360000,360000);self.light_radius_x=self._spin(.001,100000);self.light_radius_y=self._spin(.001,100000);self.light_radius_z=self._spin(.001,100000);self.technical_properties=QLabel("—");self.physical_x=self._spin(-100000,100000);self.physical_y=self._spin(-100000,100000);self.physical_z=self._spin(-100000,100000);self.physical_rotate_x=self._spin(-360000,360000);self.physical_rotate_y=self._spin(-360000,360000);self.physical_rotate_z=self._spin(-360000,360000);self.physical_scale_x=self._spin(-1000,1000);self.physical_scale_y=self._spin(-1000,1000);self.physical_scale_z=self._spin(-1000,1000);self.metric_summary=QLabel("Engine units are authoritative");self.geometry_status=QLabel("—");self.brush_status=QLabel("Not evaluated");self.status=QLabel("—");self.warnings=QLabel("—");self.persistent_id=QLabel("—")
        for widget in (self.height,self.thickness,self.base_z,self.x,self.y,self.width,self.geometry_height):widget.setSuffix(" u")
        self.setMinimumSize(0,0);self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored);self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);self.scroll.setFrameShape(QScrollArea.Shape.NoFrame);self.scroll.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustIgnored);self.content=QWidget();self.content.setMinimumSize(0,0);self.content.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Preferred);self.scroll.setWidget(self.content);outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);self.advanced_button=QPushButton("Advanced / Diagnostics");self.advanced_button.setCheckable(True);outer.addWidget(self.advanced_button);outer.addWidget(self.scroll);form=QFormLayout(self.content)
        for label,widget in ((None,self.title),("Name",self.name),("Classname",self.technical_classname),("Yaw / Angle",self.technical_yaw),("Radius X",self.light_radius_x),("Radius Y",self.light_radius_y),("Radius Z",self.light_radius_z),("Technical Properties",self.technical_properties),("Semantic Type",self.semantic),("Source",self.source),("Source ID",self.source_id),("Geometry origin",self.geometry_origin),("Resolution",self.resolution),("Confidence",self.confidence),("Source state",self.source_state),("Deck",self.deck),("Construction",self.construction),("Height",self.height),("Thickness",self.thickness),("Base Z",self.base_z),("X",self.x),("Y",self.y),("Width",self.width),("Geometry Height",self.geometry_height),("Metric",self.metric_summary),("Rotation",self.rotation),("Scale X",self.scale_x),("Scale Y",self.scale_y),("Bounds Min X",self.physical_x),("Bounds Min Y",self.physical_y),("Bounds Min Z",self.physical_z),("Rotate ΔX",self.physical_rotate_x),("Rotate ΔY",self.physical_rotate_y),("Rotate ΔZ",self.physical_rotate_z),("Scale ×X",self.physical_scale_x),("Scale ×Y",self.physical_scale_y),("Scale ×Z",self.physical_scale_z),("Geometry",self.geometry_status),("Brush Safe",self.brush_status),("Ready for Assembly",self.status),("Warnings",self.warnings),("Persistent DMD ID",self.persistent_id)):form.addRow(widget) if label is None else form.addRow(label,widget)
        self.physical_widgets=(self.physical_x,self.physical_y,self.physical_z,self.physical_rotate_x,self.physical_rotate_y,self.physical_rotate_z,self.physical_scale_x,self.physical_scale_y,self.physical_scale_z);self._physical_form=form
        self.advanced_widgets=(self.source_id,self.geometry_origin,self.resolution,self.confidence,self.source_state,self.geometry_status,self.brush_status,self.persistent_id);self.advanced_button.toggled.connect(lambda checked:self._show_advanced(form,checked));self._show_advanced(form,False)
        selection.changed.connect(self.refresh);self.name.editingFinished.connect(self._rename);self.technical_yaw.editingFinished.connect(self._apply_technical_yaw);self.light_radius_x.editingFinished.connect(self._apply_light_radius);self.light_radius_y.editingFinished.connect(self._apply_light_radius);self.light_radius_z.editingFinished.connect(self._apply_light_radius);self.semantic.currentTextChanged.connect(lambda value:self.apply_property("kind",value));self.deck.currentTextChanged.connect(lambda value:self.apply_property("deck_id",value));self.construction.currentTextChanged.connect(lambda value:self.apply_property("construction",value));self.height.editingFinished.connect(lambda:self.apply_property("height",self.height.value()));self.thickness.editingFinished.connect(lambda:self.apply_property("thickness",self.thickness.value()));self.base_z.editingFinished.connect(self._apply_base_z);self.x.editingFinished.connect(lambda:self.apply_transform("position"));self.y.editingFinished.connect(lambda:self.apply_transform("position"));self.width.editingFinished.connect(lambda:self.apply_transform("resize"));self.geometry_height.editingFinished.connect(lambda:self.apply_transform("resize"));self.rotation.editingFinished.connect(lambda:self.apply_transform("rotation"));self.scale_x.editingFinished.connect(lambda:self.apply_transform("scale"));self.scale_y.editingFinished.connect(lambda:self.apply_transform("scale"));self.physical_x.editingFinished.connect(lambda:self._apply_physical_position(0));self.physical_y.editingFinished.connect(lambda:self._apply_physical_position(1));self.physical_z.editingFinished.connect(lambda:self._apply_physical_position(2));self.physical_rotate_x.editingFinished.connect(lambda:self._apply_physical_rotation("X"));self.physical_rotate_y.editingFinished.connect(lambda:self._apply_physical_rotation("Y"));self.physical_rotate_z.editingFinished.connect(lambda:self._apply_physical_rotation("Z"));self.physical_scale_x.editingFinished.connect(self._apply_physical_scale);self.physical_scale_y.editingFinished.connect(self._apply_physical_scale);self.physical_scale_z.editingFinished.connect(self._apply_physical_scale);self._show_physical(False);self._enabled(False)
    @staticmethod
    def _spin(minimum=0,maximum=100000):widget=QDoubleSpinBox();widget.setRange(minimum,maximum);widget.setDecimals(3);return widget
    def _show_advanced(self,form,visible):
        for widget in self.advanced_widgets:
            widget.setVisible(visible);label=form.labelForField(widget)
            if label:label.setVisible(visible)
    def set_project(self,project):self.project=project;self.refresh(self.selection.selected_ids)
    def refresh(self,ids=None):
        ids=tuple(ids if ids is not None else self.selection.selected_ids);self.objects=[];self.object=None;self.technical_target=None;self.physical_targets=();self._show_physical(False)
        if self.project is None or not ids:self.title.setText("No Selection");self._enabled(False);return
        mesh=next((item for item in self.project.imported_meshes if item.id in ids),None)
        if mesh:
            source=next((item for item in self.project.sources if item.id==mesh.source_id),None);self.title.setText("IMPORTED MESH · "+mesh.name);self.name.setText(mesh.name);self.source.setText("OBJ · SOURCE ONLY");self.source_id.setText(source.path if source else mesh.source_id);self.geometry_origin.setText("IMPORTED_SOURCE_GEOMETRY");self.source_state.setText("AVAILABLE" if source and source.is_available(self.project.document_path) else "MISSING SOURCE");self.confidence.setText(f"{len(mesh.mesh.vertices)} vertices · {len(mesh.mesh.faces)} faces");self.persistent_id.setText(mesh.id);self.x.setValue(mesh.transform.position[0]);self.y.setValue(mesh.transform.position[1]);self.base_z.setValue(mesh.transform.position[2]);self.rotation.setValue(mesh.transform.rotation[2]);self.scale_x.setValue(mesh.transform.scale[0]);self.scale_y.setValue(mesh.transform.scale[1]);self.status.setText("Source/reference only · excluded from MAP");self.warnings.setText("; ".join(mesh.metadata.get("warnings",())) or "None");self._enabled(False);return
        technical=next((item for item in self.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()) if item.get("id") in ids),None)
        if technical:
            self.technical_target=technical["id"];origin=technical.get("origin",(0,0,0));kind=technical.get("kind");title="PLAYER SPAWN" if kind=="PLAYER_SPAWN" else "VISPORTAL" if kind=="VISPORTAL" else f"{technical.get('light_type','Technical').title()} LIGHT";self.title.setText(title);self.name.setText(technical.get("name",""));self.technical_classname.setText(technical.get("classname","—"));self.technical_yaw.setValue(float(technical.get("angle",0)));radius=technical.get("light_radius",(1,1,1));self.light_radius_x.setValue(radius[0]);self.light_radius_y.setValue(radius[1]);self.light_radius_z.setValue(radius[2]);special={key:technical[key] for key in ("reference_bounds","bounds","light_target","light_right","light_up","light_start","light_end","texture","_color") if key in technical};self.technical_properties.setText(str(special) or "—");self.source.setText("TECHNICAL");self.source_id.setText("Brushes / Technical");self.geometry_origin.setText("USER TRANSFORM" if technical.get("placement_source") else "MANUAL");self.confidence.setText("Engine spawnargs");self.source_state.setText("LOCKED" if technical.get("locked") else "EDITABLE");self.persistent_id.setText(technical["id"]);self.status.setText("YES");self.warnings.setText("None");self.x.setValue(origin[0]);self.y.setValue(origin[1]);self.base_z.setValue(origin[2]);self._enabled(False);editable=not technical.get("locked");self.x.setEnabled(editable);self.y.setEnabled(editable);self.base_z.setEnabled(editable);self.technical_yaw.setEnabled(editable and (kind=="PLAYER_SPAWN" or technical.get("light_type")=="PROJECTED"));point=kind=="LIGHT" and technical.get("light_type")=="POINT"
            for widget in (self.light_radius_x,self.light_radius_y,self.light_radius_z):widget.setEnabled(editable and point)
            return
        physical_ids={obj.id for obj in self.project.physical_world.objects};physical_ids.update(ref.id for ref in PhysicalEditingService().refs(self.project))
        group_ids={obj.id for obj in self.project.physical_world.objects}
        if ids and all(value in physical_ids for value in ids) and (len(ids)>1 or ids[0] in group_ids):
            self.physical_targets=ids;reports=[];service=PhysicalEditingService();group_ids={obj.id for obj in self.project.physical_world.objects}
            for value in ids:
                if value in group_ids:reports.extend(PlaneSolidService().analyze(brush) for brush in next(obj for obj in self.project.physical_world.objects if obj.id==value).brushes)
                else:
                    obj,index=service.find(self.project,value);reports.append(PlaneSolidService().analyze(obj.brushes[index]))
            metrics=[report.metrics for report in reports if report.metrics]
            if not metrics:self.title.setText("INVALID PHYSICAL SELECTION");self._enabled(False);return
            bounds=(min(item.bounds[0] for item in metrics),min(item.bounds[1] for item in metrics),min(item.bounds[2] for item in metrics),max(item.bounds[3] for item in metrics),max(item.bounds[4] for item in metrics),max(item.bounds[5] for item in metrics));self.title.setText("BRUSH" if len(ids)==1 else f"{len(ids)} Physical Groups / Brushes");self.geometry_status.setText("SAFE" if all(report.status.value=="SAFE" for report in reports) else "BLOCKED");self.brush_status.setText(f"{len(reports)} convex Brush(es)");self.persistent_id.setText(ids[0] if len(ids)==1 else "Multiple");self._set_physical_values(bounds);self._enabled(False);self._show_physical(True);return
        physical=self._physical_selection(ids)
        if physical:
            obj,index,brush_id=physical;report=PlaneSolidService().analyze(obj.brushes[index]);metrics=report.metrics;self.title.setText("BRUSH");self.name.setText(obj.name);self.source.setText(physical_provenance(obj).value);self.source_id.setText(str(obj.properties.get("semantic_source_id") or obj.semantic_object_id or "—"));self.geometry_origin.setText(str(obj.properties.get("original_provenance",obj.properties.get("provenance","MANUAL_PHYSICAL"))));self.resolution.setText(str(obj.properties.get("structural_rebuild_unit_id","—")));self.confidence.setText("Brush geometry authoritative");self.source_state.setText("DIVERGED" if obj.properties.get("physical_manual_divergence") else "CURRENT");self.geometry_status.setText(report.status.value);self.brush_status.setText(f"{len(obj.brushes[index].planes)} planes · {obj.brushes[index].material}");self.status.setText(str(obj.properties.get("structural_status","SAFE")));self.warnings.setText(str(obj.properties.get("leak_risk","None")));self.persistent_id.setText(brush_id)
            if metrics:self.x.setValue(metrics.bounds[0]);self.y.setValue(metrics.bounds[1]);self.width.setValue(metrics.bounds[3]-metrics.bounds[0]);self.geometry_height.setValue(metrics.bounds[4]-metrics.bounds[1]);self.base_z.setValue(metrics.bounds[2]);self.height.setValue(metrics.bounds[5]-metrics.bounds[2])
            self._enabled(False);return
        semantic_ids={item.id for item in self.project.semantic_world.objects}
        if not all(value in semantic_ids for value in ids):
            self.title.setText("Selection no longer exists");self._enabled(False);return
        self.objects=[self.project.semantic_world.get(value) for value in ids];self.object=self.objects[0] if len(self.objects)==1 else None;widgets=(self.name,self.semantic,self.deck,self.construction,self.height,self.thickness,self.base_z,self.x,self.y,self.width,self.geometry_height,self.rotation,self.scale_x,self.scale_y)
        for widget in widgets:widget.blockSignals(True)
        self.deck.clear();self.deck.addItems([item.id for item in self.project.decks])
        if len(self.objects)>1:
            self.title.setText(f"{len(self.objects)} Objects");self.name.setText("");self._set_shared(self.semantic,"kind",display_kind);self._set_shared(self.deck,"deck_id");self._set_shared(self.construction,"construction");self._set_shared(self.height,"height");self._set_shared(self.thickness,"thickness");self._set_shared(self.base_z,"base_z");self.source.setText("Multiple imports");self.source_id.setText("Mixed");self.geometry_origin.setText("Mixed");self.resolution.setText("Mixed");self.confidence.setText("Mixed");self.source_state.setText("Mixed");self.persistent_id.setText("Multiple");results=[AuthoringReadinessService().evaluate(self.project,obj) for obj in self.objects];self.geometry_status.setText("Mixed");self.brush_status.setText("Mixed");self.status.setText("YES" if all(result.ready for result in results) else "NO");self.warnings.setText(f"{sum(len(result.diagnostics) for result in results)} issue(s)");self._enabled(all(not effective_authoring_locked(self.project,obj) for obj in self.objects),multi=True)
        else:
            obj=self.object;result=AuthoringReadinessService().evaluate(self.project,obj);geometry=EditableGeometryService().validate(obj);session=import_for_object(self.project,obj);source=next((item for item in self.project.sources if item.id==obj.source_id),None);kind=display_kind(obj.kind);self.title.setText(kind.replace("_"," "));self.name.setText(obj.name);self.semantic.setCurrentText(kind if kind in SEMANTIC_TYPES else "UNRESOLVED");self.deck.setCurrentText(obj.deck_id);self.construction.setCurrentText(obj.construction);self.height.setValue(obj.height);self.thickness.setValue(obj.thickness);self.base_z.setValue(obj.base_z);metrics=geometry.metrics
            if metrics:
                from dmd.core.canonical_scale import units_to_meters
                self.x.setValue(metrics.bounds[0]);self.y.setValue(metrics.bounds[1]);self.width.setValue(metrics.width);self.geometry_height.setValue(metrics.height);self.metric_summary.setText(f"W {units_to_meters(metrics.width):.2f} m · D {units_to_meters(metrics.height):.2f} m · H {units_to_meters(obj.height):.2f} m")
            brush=BrushSafetyService().evaluate(self.project,obj);seal=SealSafetyService().evaluate(self.project,obj);physical=derive_physical_status(obj,brush.status.value)
            self.rotation.setValue(float(obj.properties.get("rotation_degrees",0)));self.scale_x.setValue(float(obj.properties.get("scale_x",1)));self.scale_y.setValue(float(obj.properties.get("scale_y",1)));self.source.setText(source.filename if source else "Project Native");self.source_id.setText(obj.source_object_id or obj.properties.get("authoring_source","—"));self.geometry_origin.setText("Modified in DMD" if obj.properties.get("geometry_modified_in_dmd") else "Native DMD authoring" if source is None else "Imported");self.resolution.setText(str(obj.properties.get("semantic_source","USER REVIEW")));self.confidence.setText(str(obj.properties.get("confidence","Not provided")));self.source_state.setText(f"{session.state.value if session else 'NATIVE'} · r{authoring_revision(obj)} · {physical.value}");self.geometry_status.setText("SVG Valid" if geometry.valid else "INVALID: "+", ".join(item.code for item in geometry.diagnostics));self.brush_status.setText(f"{brush.status.value} · Seal {seal.status.value}");self.status.setText("YES" if result.ready and brush.status.value!="BLOCKED" else "NO");self.warnings.setText("; ".join([item.message for item in result.diagnostics]+[item.message for item in brush.diagnostics]+[item.message for item in seal.diagnostics]) or "None");self.persistent_id.setText(obj.id);self._enabled(not effective_authoring_locked(self.project,obj))
            if kind=="REFERENCE":
                for widget in (self.deck,self.construction,self.height,self.thickness,self.base_z):widget.setEnabled(False)
            elif kind=="VOID":self.thickness.setEnabled(False)
            elif kind not in {"ROOM","CORRIDOR","SOLID","CRAWLSPACE","SHAFT"}:self.construction.setEnabled(False);self.thickness.setEnabled(False)
        for widget in widgets:widget.blockSignals(False)
    def _physical_selection(self,ids):
        if len(ids)!=1:return None
        value=ids[0];service=PhysicalEditingService()
        try:
            obj,index=service.find(self.project,value);return obj,index,value
        except ValueError:
            obj=next((item for item in self.project.physical_world.objects if item.id==value),None)
            if obj and obj.brushes:return obj,0,service.brush_ids(obj)[0]
            return None
    def _set_shared(self,widget,attribute,transform=lambda value:value):
        values={transform(getattr(obj,attribute)) for obj in self.objects}
        if isinstance(widget,QComboBox):
            if len(values)==1:widget.setCurrentText(str(next(iter(values))))
            else:widget.insertItem(0,"Mixed");widget.setCurrentIndex(0)
        elif len(values)==1:widget.setValue(next(iter(values)));widget.setToolTip("")
        else:widget.setValue(0);widget.setToolTip("Mixed")
    def _enabled(self,value,multi=False):
        self.name.setEnabled(value and not multi)
        for widget in (self.semantic,self.deck,self.construction,self.height,self.thickness,self.base_z,self.x,self.y,self.width,self.geometry_height,self.rotation,self.scale_x,self.scale_y):widget.setEnabled(value)
    def _show_physical(self,visible):
        for widget in self.physical_widgets:
            widget.setVisible(visible);label=self._physical_form.labelForField(widget)
            if label:label.setVisible(visible)
            widget.setEnabled(visible)
    def _set_physical_values(self,bounds):
        for widget in self.physical_widgets:widget.blockSignals(True)
        self.physical_x.setValue(bounds[0]);self.physical_y.setValue(bounds[1]);self.physical_z.setValue(bounds[2]);self.physical_rotate_x.setValue(0);self.physical_rotate_y.setValue(0);self.physical_rotate_z.setValue(0);self.physical_scale_x.setValue(1);self.physical_scale_y.setValue(1);self.physical_scale_z.setValue(1)
        for widget in self.physical_widgets:widget.blockSignals(False)
    def _physical_command(self,operation,values):
        if not self.physical_targets:raise ValueError("PHYSICAL_SELECTION_EMPTY")
        groups={obj.id for obj in self.project.physical_world.objects};ids=tuple(self.physical_targets);callback=self._changed
        return TransformPhysicalGroupsCommand(self.project,ids,operation,values,callback) if all(value in groups for value in ids) else TransformPhysicalBrushesCommand(self.project,ids,operation,values,callback)
    def _physical_bounds(self):
        service=PhysicalEditingService();groups={obj.id:obj for obj in self.project.physical_world.objects};reports=[]
        for value in self.physical_targets:
            if value in groups:reports.extend(PlaneSolidService().analyze(brush) for brush in groups[value].brushes)
            else:
                obj,index=service.find(self.project,value);reports.append(PlaneSolidService().analyze(obj.brushes[index]))
        metrics=[report.metrics for report in reports if report.metrics]
        if not metrics:raise ValueError("PHYSICAL_SELECTION_INVALID")
        return min(item.bounds[0] for item in metrics),min(item.bounds[1] for item in metrics),min(item.bounds[2] for item in metrics),max(item.bounds[3] for item in metrics),max(item.bounds[4] for item in metrics),max(item.bounds[5] for item in metrics)
    def _apply_physical_position(self,_axis):
        if not self.physical_targets:return
        bounds=self._physical_bounds();target=(self.physical_x.value(),self.physical_y.value(),self.physical_z.value());delta=tuple(target[index]-bounds[index] for index in range(3))
        if any(abs(value)>1e-9 for value in delta):self.document.push(self._physical_command("MOVE",delta))
    def _apply_physical_rotation(self,axis):
        if not self.physical_targets:return
        widget={"X":self.physical_rotate_x,"Y":self.physical_rotate_y,"Z":self.physical_rotate_z}[axis];angle=widget.value()
        if abs(angle)>1e-9:self.document.push(self._physical_command("ROTATE",(angle,axis)))
    def _apply_physical_scale(self):
        if not self.physical_targets:return
        values=(self.physical_scale_x.value(),self.physical_scale_y.value(),self.physical_scale_z.value())
        if any(abs(value-1)>1e-9 for value in values):self.document.push(self._physical_command("SCALE",values))
    def _changed(self):self.document.notify_content_changed();self.refresh()
    def _rename(self):
        if self.object and self.name.text()!=self.object.name:self.document.push(RenameObjectCommand(self.project,self.object.id,self.name.text(),self._changed))
    def apply_property(self,name,value):
        if not self.objects or value in {"","Mixed","UNRESOLVED"}:return
        if len(self.objects)>1:push_compound_property(self.document,self.project,[obj.id for obj in self.objects],name,value,self._changed)
        else:
            obj=self.objects[0];comparison=display_kind(obj.kind) if name=="kind" else getattr(obj,name)
            if value!=comparison:self.document.push(SvgAuthoringPropertyCommand(self.project,obj.id,name,value,self._changed))
    def apply_transform(self,operation):
        if self.technical_target and operation=="position":
            from dmd.project.technical_authoring import find_technical
            entity=find_technical(self.project,self.technical_target);target=(self.x.value(),self.y.value(),self.base_z.value())
            try:self.document.push(MoveVisportalTechnicalCommand(self.project,self.technical_target,target,self._changed) if entity.get("kind")=="VISPORTAL" else TransformTechnicalEntityCommand(self.project,self.technical_target,target,self._changed))
            except ValueError as error:self.source.setText(f"Move blocked: {error}")
            return
        if self.object is None:return
        obj=self.object;callback=self._changed
        if operation=="position":command=PositionVectorObjectCommand(self.project,obj.id,self.x.value(),self.y.value(),callback)
        elif operation=="resize":command=ResizeVectorObjectCommand(self.project,obj.id,self.width.value(),self.geometry_height.value(),callback)
        elif operation=="rotation":command=RotateVectorObjectCommand(self.project,obj.id,self.rotation.value()-float(obj.properties.get("rotation_degrees",0)),callback)
        elif operation=="scale":command=ScaleVectorObjectCommand(self.project,obj.id,self.scale_x.value()/float(obj.properties.get("scale_x",1)),self.scale_y.value()/float(obj.properties.get("scale_y",1)),callback)
        else:raise ValueError(operation)
        if getattr(command,"new",None)!=getattr(command,"old",None):self.document.push(command)
    def _apply_base_z(self):
        if self.technical_target:self.apply_transform("position")
        else:self.apply_property("base_z",self.base_z.value())
    def _apply_technical_yaw(self):
        if not self.technical_target:return
        from dmd.project.technical_authoring import find_technical
        entity=find_technical(self.project,self.technical_target);current=float(entity.get("angle",0))
        if entity.get("kind")=="PLAYER_SPAWN" and abs(self.technical_yaw.value()-current)>1e-9:self.document.push(SetTechnicalPropertiesCommand(self.project,self.technical_target,{"angle":self.technical_yaw.value()},self._changed,"Set Player Yaw"))
    def _apply_light_radius(self):
        if self.technical_target:self.document.push(SetLightRadiusCommand(self.project,self.technical_target,(self.light_radius_x.value(),self.light_radius_y.value(),self.light_radius_z.value()),self._changed))


class ImportReviewPanel(QWidget):
    def __init__(self,selection,parent=None):
        super().__init__(parent);self.selection=selection;self.project=None;self.summary=QLabel("No active project");self.tree=QTreeWidget();self.tree.setHeaderLabels(["State","Source","Semantic","Confidence","Deck","Construction","Height","Thickness","Base Z","Diagnostic"]);layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.addWidget(self.summary);layout.addWidget(self.tree);self.tree.itemActivated.connect(self._activate)
    def set_project(self,project):
        self.project=project;self.tree.clear()
        if project is None:self.summary.setText("No active project");return
        service=AuthoringReadinessService();results=[service.evaluate(project,obj) for obj in project.semantic_world.objects];ready=sum(result.ready for result in results);blocked=len(results)-ready;self.summary.setText(f"{len(results)} objects · {ready} ready · {blocked} blocked")
        for obj,result in zip(project.semantic_world.objects,results):
            source=obj.source_object_id or "DMD";confidence=str(obj.properties.get("confidence","USER"));connections=[r for r in project.semantic_world.relationships if r.get("contract")=="SVG_AUTHORING_V2" and obj.id in {r.get("source_id"),r.get("target_id")}];connection_text="; ".join(f"Connection {r.get('relationship')}"+(f" ({r.get('gap_mm'):g} mm)" if r.get("gap_mm") is not None else "") for r in connections);message="; ".join(filter(None,("; ".join(item.message for item in result.diagnostics),connection_text))) or "Ready for Assembly";item=QTreeWidgetItem(self.tree,[result.status.value,source,obj.kind,confidence,obj.deck_id,obj.construction,f"{obj.height:g}",f"{obj.thickness:g}",f"{obj.base_z:g}",message]);item.setData(0,Qt.ItemDataRole.UserRole,obj.id)
        for mesh in project.imported_meshes:
            source=next((value for value in project.sources if value.id==mesh.source_id),None);available=bool(source and source.is_available(project.document_path));message=f"{len(mesh.mesh.vertices)} vertices · {len(mesh.mesh.faces)} faces · {mesh.axis_conversion} · scale {mesh.scale_factor:g}"+("" if available else " · Missing Source; embedded mesh retained");item=QTreeWidgetItem(self.tree,["SOURCE ONLY" if available else "MISSING SOURCE",source.filename if source else mesh.source_id,"IMPORTED_MESH","OBJ","—","—","—","—",f"{mesh.transform.position[2]:g}",message]);item.setData(0,Qt.ItemDataRole.UserRole,mesh.id)
        self.summary.setText(f"{len(results)} authored · {len(project.imported_meshes)} imported mesh(es) · {ready} ready · {blocked} blocked")
    def _activate(self,item,_column):
        object_id=item.data(0,Qt.ItemDataRole.UserRole)
        if object_id:self.selection.select(object_id)


class ProblemsPanel(QTreeWidget):
    diagnostic_activated=Signal(str)
    def __init__(self,parent=None):super().__init__(parent);self.setHeaderLabels(["Severity","Object","Message"]);self.itemActivated.connect(lambda item,_column:self.diagnostic_activated.emit(item.data(0,Qt.ItemDataRole.UserRole) or ""))
    def set_diagnostics(self,diagnostics):
        self.clear()
        for diagnostic in diagnostics:item=QTreeWidgetItem(self,[diagnostic.get("severity","INFO"),diagnostic.get("object",""),diagnostic.get("message","")]);item.setData(0,Qt.ItemDataRole.UserRole,diagnostic.get("object_id"))


class MaterialCards(QListWidget):
    """Thumbnail-card browser and canonical material drag source."""
    def __init__(self,parent=None):super().__init__(parent);self.setDragEnabled(True);self.setObjectName("materialThumbnailBrowser");self.setViewMode(QListWidget.ViewMode.IconMode);self.setResizeMode(QListWidget.ResizeMode.Adjust);self.setMovement(QListWidget.Movement.Static);self.setIconSize(QSize(96,72));self.setGridSize(QSize(132,112))
    def startDrag(self,_actions):
        item=self.currentItem();material=item.data(Qt.ItemDataRole.UserRole) if item else None
        if not material:return
        drag=QDrag(self);drag.setMimeData(DmdDropPayload(MIME_MATERIAL,f"material:{material}","MATERIAL",{"material":material}).to_mime_data());drag.setPixmap(item.icon().pixmap(64,64));drag.exec(Qt.DropAction.CopyAction)


class MaterialBrowserPanel(QWidget):
    """Non-modal VFS-backed browser with in-memory PK4 image previews."""
    material_requested=Signal(str)
    game_path_requested=Signal(str)
    scan_completed=Signal(object)
    def __init__(self,parent=None,document=None):
        super().__init__(parent);self.project=None;self.registry=MaterialRegistry();self._preview_cache={};self._entries_by_folder={};self._thumbnail_generation=0
        self.game_path=QLineEdit();self.game_path.setObjectName("doom3GamePath");self.game_path.setPlaceholderText("Doom 3 installation directory");self.browse_game=QPushButton("Browse…");self.browse_game.setObjectName("browseDoom3GamePath")
        self.game_setup=QWidget();path_layout=QHBoxLayout(self.game_setup);path_layout.setContentsMargins(0,0,0,0);path_layout.addWidget(QLabel("Game Path"));path_layout.addWidget(self.game_path,1);path_layout.addWidget(self.browse_game)
        self.search=QLineEdit();self.search.setPlaceholderText("Search materials…");self.current=QLabel("Current: _emptyname");self.summary=QLabel("Game content unavailable");self.summary.setObjectName("materialBrowserState")
        self.preview=QLabel("Select a material to preview");self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter);self.preview.setMinimumHeight(96)
        self.folders=QTreeWidget();self.folders.setObjectName("materialFolderTree");self.folders.setHeaderLabels(["Folders"]);self.folders.setMinimumWidth(150)
        self.list=MaterialCards();browser=QSplitter(Qt.Orientation.Horizontal);browser.setObjectName("materialAssetBrowser");browser.addWidget(self.folders);browser.addWidget(self.list);browser.setStretchFactor(1,1)
        self.reload_button=QPushButton("Rescan");self.assign_button=QPushButton("Assign to Selection");self.assign_button.setToolTip("Select a material and compatible Brush target.");actions=QHBoxLayout();actions.addWidget(self.reload_button);actions.addStretch(1);actions.addWidget(self.assign_button)
        self.texture_selector=QWidget();layout=QVBoxLayout(self.texture_selector);layout.addWidget(self.game_setup);layout.addWidget(self.current);layout.addWidget(self.search);layout.addWidget(self.summary);layout.addWidget(self.preview);layout.addWidget(browser,1);layout.addLayout(actions)
        from dmd.gui.surface_mapping_panel import SurfaceMappingPanel
        self.mapping=SurfaceMappingPanel(document,self);self.tabs=QTabWidget();self.tabs.setObjectName("materialsTabs")
        self.tabs.addTab(self.texture_selector,"Textures");self.tabs.addTab(self.mapping,"Texture Mapping")
        outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.addWidget(self.tabs)
        self.search.textChanged.connect(self.refresh);self.reload_button.clicked.connect(self.reload);self.browse_game.clicked.connect(self._browse_game_path);self.assign_button.clicked.connect(self.assign);self.list.itemDoubleClicked.connect(lambda _item:self.assign());self.list.currentItemChanged.connect(self._preview);self.folders.currentItemChanged.connect(self._folder_changed)
    def set_project(self,project,game_root=None,local_profile=None):
        self.project=project;self.game_path.setText(str(game_root or ""));profile={**project.authoring_profile,**(local_profile or {})} if project else {};self.registry=MaterialRegistry.from_profile(profile,game_root) if project else MaterialRegistry();self.reload()
    def reload(self):
        report=self.registry.reload();self._preview_cache.clear();state="Error" if any(item.severity=="ERROR" for item in report.diagnostics) and not report.materials_indexed else "Partial" if report.diagnostics else "Ready";self.summary.setText(f"{state} · {report.materials_indexed} materials");self.game_setup.setVisible(not bool(report.materials_indexed));self.refresh();self.scan_completed.emit(report)
    def _browse_game_path(self):
        path=QFileDialog.getExistingDirectory(self,"Choose Doom 3 installation",self.game_path.text())
        if path:self.game_path.setText(path);self.game_path_requested.emit(path)
    def refresh(self,*_args):
        entries=[entry for entry in self.registry.search(self.search.text()) if self.registry.is_texture_entry(entry)];self._entries_by_folder={"":entries};self.folders.blockSignals(True);self.folders.clear();roots={}
        for category in CATEGORIES:
            members=[entry for entry in entries if entry.coverage==category]
            if not members:continue
            item=QTreeWidgetItem(self.folders,[category]);item.setData(0,Qt.ItemDataRole.UserRole,category);item.setToolTip(0,coverage_hint(category));roots[category]=item;self._entries_by_folder[category]=members
        for entry in entries:
            parts=entry.name.replace("\\","/").split("/")[:-1];path=entry.coverage;parent=roots[path]
            for name in parts:
                path=f"{path}/{name}".strip("/");self._entries_by_folder.setdefault(path,[]).append(entry);item=roots.get(path)
                if item is None:item=QTreeWidgetItem(parent,[name]);item.setData(0,Qt.ItemDataRole.UserRole,path);roots[path]=item
                parent=item
        self.folders.blockSignals(False);self.folders.expandToDepth(1);first=self.folders.topLevelItem(0);self.folders.setCurrentItem(first) if first else self._show_entries(entries)
        if self.project:self.current.setText("Current: "+self.project.materials.get("current","_emptyname"))
    def _folder_changed(self,item,_previous=None):
        path=item.data(0,Qt.ItemDataRole.UserRole) if item else "";self._show_entries(self._entries_by_folder.get(path,()))
    def _show_entries(self,entries):
        self._thumbnail_generation+=1;generation=self._thumbnail_generation;self.list.clear();placeholder=self._placeholder()
        for entry in entries:
            item=QListWidgetItem(QIcon(placeholder),entry.name.rsplit("/",1)[-1]);item.setData(Qt.ItemDataRole.UserRole,entry.name);item.setToolTip(f"{entry.name}\n{entry.coverage}\n{coverage_hint(entry.coverage)}\n{entry.coverage_reason}\n{entry.preview_state}");self.list.addItem(item)
        QTimer.singleShot(0,lambda:self._load_visible_thumbnails(generation))
    def _placeholder(self):
        pixmap=QPixmap(96,72);pixmap.fill(QColor("#30343a"));painter=QPainter(pixmap);painter.setPen(QColor("#87909a"));painter.drawRect(0,0,95,71);painter.drawText(pixmap.rect(),Qt.AlignmentFlag.AlignCenter,"Material");painter.end();return pixmap
    def _load_visible_thumbnails(self,generation):
        if generation!=self._thumbnail_generation:return
        viewport=self.list.viewport().rect();loaded=0
        for index in range(self.list.count()):
            item=self.list.item(index)
            if not self.list.visualItemRect(item).intersects(viewport) and loaded>=24:continue
            self._thumbnail(item,preview=False);loaded+=1
            if loaded>=32:break
    def _thumbnail(self,item,preview=True):
        material=item.data(Qt.ItemDataRole.UserRole);entry=self.registry.resolve(material);cached=self._preview_cache.get(material)
        if cached is None:
            from dmd.materials.texture_preview import decode_texture_pixmap
            data=self.registry.preview_bytes(entry.name) if entry else None;pixmap=decode_texture_pixmap(data,entry.preview_image if entry else "");loaded=not pixmap.isNull()
            if loaded:cached=pixmap.scaled(192,144,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation);self._preview_cache[material]=cached
        if cached is not None:item.setIcon(QIcon(cached));self.preview.setPixmap(cached) if preview else None;return True
        if preview:self.preview.setText(f"Preview unavailable · {entry.preview_state if entry else 'MATERIAL_NOT_FOUND'}")
        return False
    def assign(self):
        item=self.list.currentItem()
        if not item:return
        material=item.data(Qt.ItemDataRole.UserRole)
        if not material:return
        self.current.setText("Current: "+material);self.material_requested.emit(material)
    def set_assignment_scope(self,text,enabled):self.assign_button.setText(str(text));self.assign_button.setEnabled(bool(enabled));self.assign_button.setToolTip(str(text) if enabled else "Select a compatible Brush or Brush Face target.")
    def _preview(self,item,_previous=None):
        if not item:self.preview.setText("No preview");return
        self._thumbnail(item,preview=True)


class OutputPanel(QPlainTextEdit):
    def __init__(self,parent=None):super().__init__(parent);self.setReadOnly(True)
    def write(self,message):self.appendPlainText(message)


class HistoryPanel(QUndoView):
    def __init__(self,stack,parent=None):super().__init__(stack,parent);self.setEmptyLabel("Saved State")
