from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QFormLayout, QLabel, QLineEdit, QPlainTextEdit, QTreeWidget, QTreeWidgetItem, QUndoView, QVBoxLayout, QWidget

from dmd.gui.commands import PositionVectorObjectCommand,RenameObjectCommand,ResizeVectorObjectCommand,RotateVectorObjectCommand,ScaleVectorObjectCommand,SvgAuthoringPropertyCommand,push_compound_property
from dmd.project import CONSTRUCTION_TYPES,SEMANTIC_TYPES,AuthoringReadinessService,BrushSafetyService,EditableGeometryService,LocationService,PhysicalEditingService,PlaneSolidService,SealSafetyService,authoring_revision,derive_physical_status,display_kind,effective_authoring_locked,import_for_object,physical_provenance


TREE_GROUPS = (
    ("Architecture", (("ROOM", "Rooms"), ("CORRIDOR", "Corridors"), ("SOLID", "Solids"))),
    ("Connections", (("OPENING", "Openings"), ("DOOR", "Doors"))),
    ("Traversal", (("STAIR", "Stairs"), ("LIFT", "Lifts"), ("MOVING_PLATFORM", "Moving Platforms"), ("CRAWLSPACE", "Crawlspaces"))),
    ("Planning", (("SHAFT", "Shafts"), ("VOID", "Voids"), ("REFERENCE", "References"))),
)


class ProjectPanel(QWidget):
    def __init__(self, selection, parent=None):
        super().__init__(parent);self.selection=selection;self.project=None;self.tree=QTreeWidget();self.tree.setHeaderLabels(["Project"]);self.tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection);layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.addWidget(self.tree);self.tree.itemSelectionChanged.connect(self._tree_changed);selection.changed.connect(self._selection_changed)
    def set_project(self,project):
        self.project=project;selected=self.selection.selected_ids;self.tree.blockSignals(True);self.tree.clear()
        if project is None:self.tree.blockSignals(False);return
        sources=QTreeWidgetItem(self.tree,["Sources"])
        for source in project.sources:
            sessions=[value for value in project.imports if value.source_id==source.id];state=sessions[0].state.value if sessions else "SOURCE";marker="🔒" if state=="COMMITTED" else "?" if state=="IMPORTED" else "●"
            item=QTreeWidgetItem(sources,[f"{marker} {source.filename or source.path} [{state}]"]);item.setData(0,Qt.ItemDataRole.UserRole,source.id)
            for session in sessions:child=QTreeWidgetItem(item,[f"Import [{session.state.value}]"]);child.setToolTip(0,session.id)
        locations=QTreeWidgetItem(self.tree,["Locations"])
        for zone in LocationService().all(project):
            item=QTreeWidgetItem(locations,[zone.display_name]);item.setToolTip(0,f"{zone.internal_name} · {len(zone.member_object_ids)} object(s)")
        unresolved=[]
        for deck in project.decks:
            z=getattr(deck,"base_z",getattr(deck,"reference_z","?"));deck_item=QTreeWidgetItem(self.tree,[deck.name]);deck_item.setToolTip(0,f"Deck ID {deck.id} · Base Z {z}");deck_item.setData(0,Qt.ItemDataRole.UserRole+1,deck.id);deck_objects=[obj for obj in project.semantic_world.objects if obj.deck_id==deck.id]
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
        physical_root=QTreeWidgetItem(self.tree,["Physical World"]);manual_root=QTreeWidgetItem(physical_root,["Manual Physical"]);editing=PhysicalEditingService()
        for physical in sorted(project.physical_world.objects,key=lambda value:value.name):
            parent=manual_root if physical_provenance(physical).value=="MANUAL_PHYSICAL" else physical_root;group=QTreeWidgetItem(parent,[f"{physical.name} · Physical ({len(physical.brushes)})"]);group.setData(0,Qt.ItemDataRole.UserRole,physical.id);group.setToolTip(0,f"{physical_provenance(physical).value} · {physical.id}")
            for index,brush_id in enumerate(editing.brush_ids(physical)):
                child=QTreeWidgetItem(group,[f"Brush {index+1}"]);child.setData(0,Qt.ItemDataRole.UserRole,brush_id);child.setToolTip(0,brush_id)
        self.tree.expandToDepth(2);self.tree.blockSignals(False);self._selection_changed(selected)
    @staticmethod
    def _object_item(parent,obj,prefix=""):
        item=QTreeWidgetItem(parent,[prefix+obj.name]);item.setData(0,Qt.ItemDataRole.UserRole,obj.id);item.setToolTip(0,f"{display_kind(obj.kind)} · {obj.id}");return item
    def item_for_id(self,object_id):
        root=self.tree.invisibleRootItem();stack=[root.child(index) for index in range(root.childCount())]
        while stack:
            item=stack.pop()
            if item.data(0,Qt.ItemDataRole.UserRole)==object_id:return item
            stack.extend(item.child(index) for index in range(item.childCount()))
        return None
    def _tree_changed(self):
        ids=[item.data(0,Qt.ItemDataRole.UserRole) for item in self.tree.selectedItems() if item.data(0,Qt.ItemDataRole.UserRole)];semantic={obj.id for obj in self.project.semantic_world.objects} if self.project else set();physical={obj.id for obj in self.project.physical_world.objects} if self.project else set();brushes={ref.id for ref in PhysicalEditingService().refs(self.project)} if self.project else set();allowed=semantic|physical|brushes;self.selection.set_selection(value for value in ids if value in allowed)
    def _selection_changed(self,ids):
        self.tree.blockSignals(True);self.tree.clearSelection()
        for object_id in ids:
            item=self.item_for_id(object_id)
            if item:item.setSelected(True);self.tree.scrollToItem(item)
        self.tree.blockSignals(False)


class InspectorPanel(QWidget):
    def __init__(self,selection,document,parent=None):
        super().__init__(parent);self.selection=selection;self.document=document;self.project=None;self.objects=[];self.object=None;self.title=QLabel("No Selection");self.name=QLineEdit();self.semantic=QComboBox();self.semantic.addItems(("UNRESOLVED",)+SEMANTIC_TYPES);self.source=QLabel("—");self.source_id=QLabel("—");self.geometry_origin=QLabel("—");self.resolution=QLabel("—");self.confidence=QLabel("—");self.source_state=QLabel("—");self.deck=QComboBox();self.construction=QComboBox();self.construction.addItems(CONSTRUCTION_TYPES);self.height=self._spin();self.thickness=self._spin();self.base_z=self._spin(-100000,100000);self.x=self._spin(-100000,100000);self.y=self._spin(-100000,100000);self.width=self._spin();self.geometry_height=self._spin();self.rotation=self._spin(-360000,360000);self.scale_x=self._spin(-1000,1000);self.scale_y=self._spin(-1000,1000);self.geometry_status=QLabel("—");self.brush_status=QLabel("Not evaluated");self.status=QLabel("—");self.warnings=QLabel("—");self.persistent_id=QLabel("—")
        form=QFormLayout(self)
        for label,widget in ((None,self.title),("Name",self.name),("Semantic Type",self.semantic),("Source",self.source),("Source ID",self.source_id),("Geometry origin",self.geometry_origin),("Resolution",self.resolution),("Confidence",self.confidence),("Source state",self.source_state),("Deck",self.deck),("Construction",self.construction),("Height",self.height),("Thickness",self.thickness),("Base Z",self.base_z),("X",self.x),("Y",self.y),("Width",self.width),("Geometry Height",self.geometry_height),("Rotation",self.rotation),("Scale X",self.scale_x),("Scale Y",self.scale_y),("Geometry",self.geometry_status),("Brush Safe",self.brush_status),("Ready for Assembly",self.status),("Warnings",self.warnings),("Persistent DMD ID",self.persistent_id)):form.addRow(widget) if label is None else form.addRow(label,widget)
        selection.changed.connect(self.refresh);self.name.editingFinished.connect(self._rename);self.semantic.currentTextChanged.connect(lambda value:self.apply_property("kind",value));self.deck.currentTextChanged.connect(lambda value:self.apply_property("deck_id",value));self.construction.currentTextChanged.connect(lambda value:self.apply_property("construction",value));self.height.editingFinished.connect(lambda:self.apply_property("height",self.height.value()));self.thickness.editingFinished.connect(lambda:self.apply_property("thickness",self.thickness.value()));self.base_z.editingFinished.connect(lambda:self.apply_property("base_z",self.base_z.value()));self.x.editingFinished.connect(lambda:self.apply_transform("position"));self.y.editingFinished.connect(lambda:self.apply_transform("position"));self.width.editingFinished.connect(lambda:self.apply_transform("resize"));self.geometry_height.editingFinished.connect(lambda:self.apply_transform("resize"));self.rotation.editingFinished.connect(lambda:self.apply_transform("rotation"));self.scale_x.editingFinished.connect(lambda:self.apply_transform("scale"));self.scale_y.editingFinished.connect(lambda:self.apply_transform("scale"));self._enabled(False)
    @staticmethod
    def _spin(minimum=0,maximum=100000):widget=QDoubleSpinBox();widget.setRange(minimum,maximum);widget.setDecimals(3);return widget
    def set_project(self,project):self.project=project;self.refresh(self.selection.selected_ids)
    def refresh(self,ids=None):
        ids=tuple(ids if ids is not None else self.selection.selected_ids);self.objects=[];self.object=None
        if self.project is None or not ids:self.title.setText("No Selection");self._enabled(False);return
        physical=self._physical_selection(ids)
        if physical:
            obj,index,brush_id=physical;report=PlaneSolidService().analyze(obj.brushes[index]);metrics=report.metrics;self.title.setText("BRUSH");self.name.setText(obj.name);self.source.setText(physical_provenance(obj).value);self.source_id.setText(str(obj.properties.get("semantic_source_id") or obj.semantic_object_id or "—"));self.geometry_origin.setText(str(obj.properties.get("original_provenance",obj.properties.get("provenance","MANUAL_PHYSICAL"))));self.resolution.setText(str(obj.properties.get("structural_rebuild_unit_id","—")));self.confidence.setText("Physical World authoritative");self.source_state.setText("DIVERGED" if obj.properties.get("physical_manual_divergence") else "CURRENT");self.geometry_status.setText(report.status.value);self.brush_status.setText(f"{len(obj.brushes[index].planes)} planes · {obj.brushes[index].material}");self.status.setText(str(obj.properties.get("structural_status","SAFE")));self.warnings.setText(str(obj.properties.get("leak_risk","None")));self.persistent_id.setText(brush_id)
            if metrics:self.x.setValue(metrics.bounds[0]);self.y.setValue(metrics.bounds[1]);self.width.setValue(metrics.bounds[3]-metrics.bounds[0]);self.geometry_height.setValue(metrics.bounds[4]-metrics.bounds[1]);self.base_z.setValue(metrics.bounds[2]);self.height.setValue(metrics.bounds[5]-metrics.bounds[2])
            self._enabled(False);return
        self.objects=[self.project.semantic_world.get(value) for value in ids];self.object=self.objects[0] if len(self.objects)==1 else None;widgets=(self.name,self.semantic,self.deck,self.construction,self.height,self.thickness,self.base_z,self.x,self.y,self.width,self.geometry_height,self.rotation,self.scale_x,self.scale_y)
        for widget in widgets:widget.blockSignals(True)
        self.deck.clear();self.deck.addItems([item.id for item in self.project.decks])
        if len(self.objects)>1:
            self.title.setText(f"{len(self.objects)} Objects");self.name.setText("");self._set_shared(self.semantic,"kind",display_kind);self._set_shared(self.deck,"deck_id");self._set_shared(self.construction,"construction");self._set_shared(self.height,"height");self._set_shared(self.thickness,"thickness");self._set_shared(self.base_z,"base_z");self.source.setText("Multiple imports");self.source_id.setText("Mixed");self.geometry_origin.setText("Mixed");self.resolution.setText("Mixed");self.confidence.setText("Mixed");self.source_state.setText("Mixed");self.persistent_id.setText("Multiple");results=[AuthoringReadinessService().evaluate(self.project,obj) for obj in self.objects];self.geometry_status.setText("Mixed");self.brush_status.setText("Mixed");self.status.setText("YES" if all(result.ready for result in results) else "NO");self.warnings.setText(f"{sum(len(result.diagnostics) for result in results)} issue(s)");self._enabled(all(not effective_authoring_locked(self.project,obj) for obj in self.objects),multi=True)
        else:
            obj=self.object;result=AuthoringReadinessService().evaluate(self.project,obj);geometry=EditableGeometryService().validate(obj);session=import_for_object(self.project,obj);source=next((item for item in self.project.sources if item.id==obj.source_id),None);kind=display_kind(obj.kind);self.title.setText(kind.replace("_"," "));self.name.setText(obj.name);self.semantic.setCurrentText(kind if kind in SEMANTIC_TYPES else "UNRESOLVED");self.deck.setCurrentText(obj.deck_id);self.construction.setCurrentText(obj.construction);self.height.setValue(obj.height);self.thickness.setValue(obj.thickness);self.base_z.setValue(obj.base_z);metrics=geometry.metrics
            if metrics:self.x.setValue(metrics.bounds[0]);self.y.setValue(metrics.bounds[1]);self.width.setValue(metrics.width);self.geometry_height.setValue(metrics.height)
            brush=BrushSafetyService().evaluate(self.project,obj);seal=SealSafetyService().evaluate(self.project,obj);physical=derive_physical_status(obj,brush.status.value)
            self.rotation.setValue(float(obj.properties.get("rotation_degrees",0)));self.scale_x.setValue(float(obj.properties.get("scale_x",1)));self.scale_y.setValue(float(obj.properties.get("scale_y",1)));self.source.setText(source.filename if source else "DMD");self.source_id.setText(obj.source_object_id or "—");self.geometry_origin.setText("Modified in DMD" if obj.properties.get("geometry_modified_in_dmd") else "Native DMD authoring" if source is None else "Imported");self.resolution.setText(str(obj.properties.get("semantic_source","USER REVIEW")));self.confidence.setText(str(obj.properties.get("confidence","Not provided")));self.source_state.setText(f"{session.state.value if session else 'NATIVE'} · r{authoring_revision(obj)} · {physical.value}");self.geometry_status.setText("SVG Valid" if geometry.valid else "INVALID: "+", ".join(item.code for item in geometry.diagnostics));self.brush_status.setText(f"{brush.status.value} · Seal {seal.status.value}");self.status.setText("YES" if result.ready and brush.status.value!="BLOCKED" else "NO");self.warnings.setText("; ".join([item.message for item in result.diagnostics]+[item.message for item in brush.diagnostics]+[item.message for item in seal.diagnostics]) or "None");self.persistent_id.setText(obj.id);self._enabled(not effective_authoring_locked(self.project,obj))
            if kind=="REFERENCE":
                for widget in (self.deck,self.construction,self.height,self.thickness,self.base_z):widget.setEnabled(False)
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
        if self.object is None:return
        obj=self.object;callback=self._changed
        if operation=="position":command=PositionVectorObjectCommand(self.project,obj.id,self.x.value(),self.y.value(),callback)
        elif operation=="resize":command=ResizeVectorObjectCommand(self.project,obj.id,self.width.value(),self.geometry_height.value(),callback)
        elif operation=="rotation":command=RotateVectorObjectCommand(self.project,obj.id,self.rotation.value()-float(obj.properties.get("rotation_degrees",0)),callback)
        elif operation=="scale":command=ScaleVectorObjectCommand(self.project,obj.id,self.scale_x.value()/float(obj.properties.get("scale_x",1)),self.scale_y.value()/float(obj.properties.get("scale_y",1)),callback)
        else:raise ValueError(operation)
        if getattr(command,"new",None)!=getattr(command,"old",None):self.document.push(command)


class ImportReviewPanel(QWidget):
    def __init__(self,selection,parent=None):
        super().__init__(parent);self.selection=selection;self.project=None;self.summary=QLabel("No active project");self.tree=QTreeWidget();self.tree.setHeaderLabels(["State","Source","Semantic","Confidence","Deck","Construction","Height","Thickness","Base Z","Diagnostic"]);layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.addWidget(self.summary);layout.addWidget(self.tree);self.tree.itemActivated.connect(self._activate)
    def set_project(self,project):
        self.project=project;self.tree.clear()
        if project is None:self.summary.setText("No active project");return
        service=AuthoringReadinessService();results=[service.evaluate(project,obj) for obj in project.semantic_world.objects];ready=sum(result.ready for result in results);blocked=len(results)-ready;self.summary.setText(f"{len(results)} objects · {ready} ready · {blocked} blocked")
        for obj,result in zip(project.semantic_world.objects,results):
            source=obj.source_object_id or "DMD";confidence=str(obj.properties.get("confidence","USER"));message="; ".join(item.message for item in result.diagnostics) or "Ready for Assembly";item=QTreeWidgetItem(self.tree,[result.status.value,source,obj.kind,confidence,obj.deck_id,obj.construction,f"{obj.height:g}",f"{obj.thickness:g}",f"{obj.base_z:g}",message]);item.setData(0,Qt.ItemDataRole.UserRole,obj.id)
    def _activate(self,item,_column):
        object_id=item.data(0,Qt.ItemDataRole.UserRole)
        if object_id:self.selection.select(object_id)


class ProblemsPanel(QTreeWidget):
    diagnostic_activated=Signal(str)
    def __init__(self,parent=None):super().__init__(parent);self.setHeaderLabels(["Severity","Object","Message"]);self.itemActivated.connect(lambda item,_column:self.diagnostic_activated.emit(item.data(0,Qt.ItemDataRole.UserRole) or ""))
    def set_diagnostics(self,diagnostics):
        self.clear()
        for diagnostic in diagnostics:item=QTreeWidgetItem(self,[diagnostic.get("severity","INFO"),diagnostic.get("object",""),diagnostic.get("message","")]);item.setData(0,Qt.ItemDataRole.UserRole,diagnostic.get("object_id"))


class OutputPanel(QPlainTextEdit):
    def __init__(self,parent=None):super().__init__(parent);self.setReadOnly(True)
    def write(self,message):self.appendPlainText(message)


class HistoryPanel(QUndoView):
    def __init__(self,stack,parent=None):super().__init__(stack,parent);self.setEmptyLabel("Saved State")
