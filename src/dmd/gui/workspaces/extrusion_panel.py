"""Reusable M14.10 Express/Manual 2.5D controls."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox,QDoubleSpinBox,QFormLayout,QGridLayout,QGroupBox,QHBoxLayout,QLabel,QLineEdit,QMessageBox,QPushButton,QScrollArea,QSizePolicy,QTabWidget,QVBoxLayout,QWidget
from dmd.gui.commands import DeleteDeckCommand,GeneratePhysicalGeometryCommand,RenameDeckCommand
from dmd.project import DEFAULT_HEIGHT_PRESET,DEFAULT_WALL_THICKNESS,HEIGHT_PRESETS,ConfigureExtrusionCommand,CreateDeckCommand,CreateDeckFromSelectionCommand,CreateDeckFromSelectionService,DeckPlacementPolicy,ExtrusionWorkflowService,PhysicalStatus,SetDeckBaseZCommand,derive_physical_status,preset_for_height,z_offset,relative_deck_base_z,performance_stage,performance_trace,project_performance_revision
from dmd.core.canonical_scale import WALL_THICKNESS_PRESETS

class ExtrusionPanel(QWidget):
    workspace_requested=Signal(str)
    operation_log=Signal(str)
    def __init__(self,selection,document,preview_view,parent=None):
        super().__init__(parent);self.selection=selection;self.document=document;self.preview_view=preview_view;self.project=None;self.current_proposal=None;self.last_performance_trace=None;self.service=ExtrusionWorkflowService();self.tabs=QTabWidget();self.express=QWidget();self.manual=QWidget();self.tabs.addTab(self.express,"Express / Auto");self.tabs.addTab(self.manual,"Manual / Advanced");self.deck=QComboBox();self.height_preset=QComboBox();self.height_preset.addItems([item.label for item in HEIGHT_PRESETS]);self.height_preset.setCurrentText(next(item.label for item in HEIGHT_PRESETS if item.key==DEFAULT_HEIGHT_PRESET));self.custom_height=self._spin(1,100000,128);self.custom_height.setVisible(False);self.thickness_preset=QComboBox();self.thickness_preset.addItems(("Thin · 8 u","Standard · 16 u","Thick · 32 u","Custom"));self.thickness_preset.setCurrentText("Standard · 16 u");self.thickness=self._spin(1,10000,DEFAULT_WALL_THICKNESS);self.summary=QLabel("No project");self.preview_button=QPushButton("Preview Brush Proposal");self.generate_button=QPushButton("GENERATE BRUSH GEOMETRY");self.generate_button.setObjectName("primaryGenerateBrushButton");self.generate_button.setMinimumHeight(52);self.generate_button.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed);self.generate_button.setToolTip("Commit the exact current PhysicalProposal shown by Preview");self.generate_button.setStyleSheet("QPushButton { font-weight: 700; font-size: 14px; padding: 10px; background: #1976d2; color: white; border: 1px solid #42a5f5; border-radius: 4px; } QPushButton:hover { background: #1e88e5; } QPushButton:disabled { background: #37474f; color: #90a4ae; border-color: #455a64; }");self.manual_generate=self.generate_button;self.view_brush=QPushButton("View Generated Brushes");self.view_brush.setEnabled(False)
        self.create_deck_z=self._spin(-100000,100000,0);self.create_deck_button=QPushButton("Create Deck");self.deck_name=QLineEdit();self.deck_name.setPlaceholderText("Deck name");self.rename_deck_button=QPushButton("Rename Deck");self.delete_deck_button=QPushButton("Delete Deck…");deck_actions=QHBoxLayout();deck_actions.addWidget(self.rename_deck_button);deck_actions.addWidget(self.delete_deck_button);self.proposal_physical=QLabel("2.5D Proposal · Not previewed\nPhysical World · Not generated");form=QFormLayout(self.express);form.addRow("Deck",self.deck);form.addRow("Deck Name",self.deck_name);form.addRow(deck_actions);form.addRow("New Deck Base Z",self.create_deck_z);form.addRow(self.create_deck_button);form.addRow("Height",self.height_preset);form.addRow("Custom Height",self.custom_height);form.addRow("Wall Preset",self.thickness_preset);form.addRow("Wall Thickness",self.thickness);form.addRow(self.summary);form.addRow(self.proposal_physical);form.addRow(self.preview_button)
        self.selected=QLabel("Selected: 0 objects");self.manual_preset=QComboBox();self.manual_preset.addItems([item.label for item in HEIGHT_PRESETS]);self.manual_preset.setCurrentText("Tall");self.manual_custom=self._spin(1,100000,160);self.manual_custom.setVisible(False);self.z_value=self._spin(-100000,100000,0);self.manual_thickness=self._spin(1,10000,DEFAULT_WALL_THICKNESS);self.deck_z=self._spin(-100000,100000,0);self.apply_deck_z_button=QPushButton("Apply Deck Base Z");self.apply_button=QPushButton("Apply to Selected");self.pending=QLabel("Configured: 0 / 0");self.review_pending=QPushButton("Review Pending");self.manual_preview=QPushButton("Preview Brush Proposal")
        manual=QFormLayout(self.manual);manual.addRow(self.selected);manual.addRow("Height",self.manual_preset);manual.addRow("Custom Height",self.manual_custom);manual.addRow("Z Offset",self.z_value);manual.addRow("Wall Thickness",self.manual_thickness);manual.addRow("Deck Base Z",self.deck_z);manual.addRow(self.apply_deck_z_button);manual.addRow(self.apply_button);manual.addRow(self.pending);row=QHBoxLayout();row.addWidget(self.review_pending);row.addWidget(self.manual_preview);manual.addRow(row)
        self.floor_ceiling_preset=QComboBox();self.floor_ceiling_preset.addItems(("Thin · 8 u","Standard · 16 u","Thick · 32 u","Custom"));self.floor_ceiling_preset.setCurrentText("Standard · 16 u");self.slab_thickness=self._spin(1,10000,16);self.reference_deck=QComboBox();self.placement=QComboBox();self.placement.addItems(("Manual Base Z","Above","Below"));self.margin_mode=QComboBox();self.margin_mode.addItems(("Auto · 16 u","Exact"));self.margin=self._spin(0,100000,16);self.apply_placement_button=QPushButton("Apply Vertical Placement");self.action_state=QLabel("Select a Deck.");self.action_state.setObjectName("extrusionActionState");self.advanced_toggle=QPushButton("Advanced ▸");self.advanced_toggle.setCheckable(True);self.create_deck_button.setText("+ Create Deck from Selection");self.primary=QWidget();primary=QFormLayout(self.primary);primary.addRow("Deck",self.deck);primary.addRow("Height",self.height_preset);primary.addRow("Wall",self.thickness_preset);primary.addRow("Floor / Ceiling",self.floor_ceiling_preset);primary.addRow(self.summary);primary.addRow(self.preview_button);primary.addRow(self.advanced_toggle)
        self.connection_finish=QComboBox();self.connection_finish.setObjectName("connectionFinishPreset");self.connection_finish.addItem("Room-Covered Straight","ROOM_COVERED_STRAIGHT");self.connection_finish.addItem("Diagonal Reveal","DIAGONAL_REVEAL");self.connection_finish.setToolTip("Room↔Corridor finish. Straight lets the Room wall conceal Corridor ends; Diagonal preserves the visible reveal.")
        self.tabs.setVisible(False);layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);self.legacy_heading=QLabel("2.5D — vertical configuration and physical proposal");layout.addWidget(self.legacy_heading);layout.addWidget(self.primary);layout.addWidget(self.tabs);layout.addStretch(1);layout.addWidget(self.view_brush);layout.addWidget(self.generate_button)
        self.height_preset.currentTextChanged.connect(lambda _value:(self._custom_visibility(),self._sync_height_exact(),self.invalidate_preview()));self.manual_preset.currentTextChanged.connect(lambda _value:(self._custom_visibility(),self.invalidate_preview()));self.thickness_preset.currentTextChanged.connect(lambda value:(self._thickness_preset_changed(value),self.invalidate_preview()));self.floor_ceiling_preset.currentTextChanged.connect(lambda value:(self._slab_preset_changed(value),self.invalidate_preview()));self.custom_height.valueChanged.connect(lambda value:(self._sync_height_preset(value),self.invalidate_preview()));self.thickness.valueChanged.connect(lambda value:(self._sync_thickness_preset(value),self.invalidate_preview()));self.slab_thickness.valueChanged.connect(lambda value:(self._sync_slab_preset(value),self.invalidate_preview()));self.deck.currentTextChanged.connect(lambda value:(self._deck_changed(value),self.invalidate_preview()));self.create_deck_button.clicked.connect(self.create_deck);self.rename_deck_button.clicked.connect(self.rename_deck);self.delete_deck_button.clicked.connect(self.delete_deck);self.preview_button.clicked.connect(self._preview_clicked);self.manual_preview.clicked.connect(self._preview_clicked);self.generate_button.clicked.connect(self._generate_clicked);self.apply_button.clicked.connect(self.apply_manual);self.apply_deck_z_button.clicked.connect(self.apply_deck_base_z);self.apply_placement_button.clicked.connect(self.apply_vertical_placement);self.review_pending.clicked.connect(self.select_pending);self.view_brush.clicked.connect(lambda:self.workspace_requested.emit("BRUSH"));selection.changed.connect(self._selection_changed);self._syncing_exact=False;self._install_progressive_layout()
    @staticmethod
    def _spin(low,high,value):widget=QDoubleSpinBox();widget.setRange(low,high);widget.setDecimals(3);widget.setValue(value);return widget
    @staticmethod
    def _scroll_page(widget):
        scroll=QScrollArea();scroll.setObjectName("extrusionSecondaryScroll");scroll.setWidgetResizable(True);scroll.setFrameShape(QScrollArea.Shape.NoFrame);scroll.setWidget(widget);return scroll
    def _install_progressive_layout(self):
        """Reparent existing authoritative controls into the production hierarchy."""
        legacy_primary=self.primary;self.legacy_heading.hide()
        old=self.layout()
        while old.count():old.takeAt(0)
        self.advanced_toggle.hide();self.manual_preview.hide();self.apply_button.hide();self.manual_preset.hide();self.manual_custom=self.custom_height;self.manual_thickness=self.thickness
        primary=QWidget();form=QGridLayout(primary);form.setContentsMargins(8,4,8,4);form.setHorizontalSpacing(10);form.setVerticalSpacing(6);legacy_primary.hide()
        for row,(label,control) in enumerate((("Deck",self.deck),("Height",self.height_preset),("Walls",self.thickness_preset),("Floor / Ceiling",self.floor_ceiling_preset))):control.setMinimumWidth(0);control.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed);form.addWidget(QLabel(label),row,0);form.addWidget(control,row,1)
        form.setColumnStretch(1,1);form.addWidget(self.summary,4,0,1,2)
        action=QWidget();actions=QVBoxLayout(action);actions.setContentsMargins(0,0,0,0);self.preview_button.setText("Preview Extrusion");self.generate_button.setText("Generate Brushes");actions.addWidget(self.preview_button);actions.addWidget(self.generate_button);actions.addWidget(self.action_state)
        advanced_page=QWidget();advanced=QFormLayout(advanced_page);advanced.addRow("Connection Finish",self.connection_finish);advanced.addRow("Exact Height",self.custom_height);advanced.addRow("Wall Thickness",self.thickness);advanced.addRow("Floor / Ceiling Thickness",self.slab_thickness);advanced.addRow("Object Z Offset",self.z_value);advanced.addRow("Reference Deck",self.reference_deck);advanced.addRow("Placement",self.placement);advanced.addRow("Margin",self.margin_mode);advanced.addRow("Exact Margin",self.margin);advanced.addRow("Manual Base Z",self.deck_z);advanced.addRow(self.apply_placement_button);advanced.addRow(QLabel("Exact overrides and presets edit one configuration."))
        self.advanced_group=QGroupBox("Advanced");self.advanced_group.setObjectName("extrusionAdvanced");self.advanced_group.setCheckable(True);self.advanced_group.setChecked(False);self.advanced_group.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum);advanced_scroll=self._scroll_page(advanced_page);advanced_scroll.setVisible(False);group_layout=QVBoxLayout(self.advanced_group);group_layout.addWidget(advanced_scroll);self.advanced_group.toggled.connect(advanced_scroll.setVisible);self.secondary_tabs=self.advanced_group;self.tabs=self.advanced_group;self.express=primary;self.manual=advanced_page
        font=self.font();font.setPointSize(max(8,font.pointSize()-1));self.setFont(font);self.preview_button.setMinimumHeight(34);action.setMinimumHeight(104);action.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed);old.addWidget(primary);old.addWidget(action);old.addWidget(self.advanced_group);old.addWidget(self.view_brush);old.addStretch(1);self.connection_finish.currentIndexChanged.connect(self.invalidate_preview);self.height_preset.currentTextChanged.connect(self._update_advanced_visibility);self.thickness_preset.currentTextChanged.connect(self._update_advanced_visibility);self.floor_ceiling_preset.currentTextChanged.connect(self._update_advanced_visibility);self.placement.currentTextChanged.connect(self._update_advanced_visibility);self.margin_mode.currentTextChanged.connect(self._update_advanced_visibility);self._update_advanced_visibility()
    @staticmethod
    def _field_visible(form,widget,visible):
        widget.setVisible(visible);label=form.labelForField(widget)
        if label:label.setVisible(visible)
    def _update_advanced_visibility(self,*_args):
        form=self.manual.layout();relative=self.placement.currentText() in {"Above","Below"};exact_margin=self.margin_mode.currentText()=="Exact"
        self._field_visible(form,self.custom_height,self.height_preset.currentText().lower().startswith("custom"));self._field_visible(form,self.thickness,self.thickness_preset.currentText()=="Custom");self._field_visible(form,self.slab_thickness,self.floor_ceiling_preset.currentText()=="Custom");self._field_visible(form,self.reference_deck,relative);self._field_visible(form,self.margin_mode,relative);self._field_visible(form,self.margin,relative and exact_margin);self._field_visible(form,self.deck_z,not relative)
    def _sync_height_exact(self):
        if getattr(self,"_syncing_exact",False):return
        try:value=self.service.resolve_height(self._key(self.height_preset))
        except (ValueError,StopIteration):return
        self._syncing_exact=True;self.custom_height.setValue(value);self._syncing_exact=False
    def _sync_height_preset(self,value):
        if getattr(self,"_syncing_exact",False):return
        self._syncing_exact=True;self.height_preset.setCurrentText(preset_for_height(value).label);self._syncing_exact=False
    def _sync_thickness_preset(self,value):
        if getattr(self,"_syncing_exact",False):return
        label=next((f"{key.title()} · {amount:g} u" for key,amount in WALL_THICKNESS_PRESETS.items() if amount==value),f"Custom · {value:g} u");self._syncing_exact=True
        if self.thickness_preset.findText(label)<0:self.thickness_preset.addItem(label)
        self.thickness_preset.setCurrentText(label);self._syncing_exact=False
    def _sync_slab_preset(self,value):
        if getattr(self,"_syncing_exact",False):return
        label=next((f"{key.title()} · {amount:g} u" for key,amount in WALL_THICKNESS_PRESETS.items() if amount==value),f"Custom · {value:g} u");self._syncing_exact=True
        if self.floor_ceiling_preset.findText(label)<0:self.floor_ceiling_preset.addItem(label)
        self.floor_ceiling_preset.setCurrentText(label);self._syncing_exact=False
    def _key(self,combo):return next(item.key for item in HEIGHT_PRESETS if item.label==combo.currentText())
    def _custom_visibility(self):self._update_advanced_visibility()
    def _thickness_preset_changed(self,text):
        key=text.split(" ·",1)[0].upper()
        if key in WALL_THICKNESS_PRESETS:self.thickness.setValue(WALL_THICKNESS_PRESETS[key])
    def _slab_preset_changed(self,text):
        key=text.split(" ·",1)[0].upper()
        if key in WALL_THICKNESS_PRESETS:self.slab_thickness.setValue(WALL_THICKNESS_PRESETS[key])
    def set_project(self,project):
        self.project=project;self.current_proposal=None;current=self.deck.currentData();self.deck.blockSignals(True);self.deck.clear()
        if project:
            for deck in project.decks:self.deck.addItem(deck.name,deck.id)
            if not project.decks:self.deck.addItem("Select a Deck in SVG Mode",None)
            index=self.deck.findData(current);self.deck.setCurrentIndex(index if index>=0 else 0)
        self.deck.blockSignals(False);self._sync_reference_decks();self.refresh();self._deck_changed()
    def _sync_reference_decks(self):
        current=self.reference_deck.currentData();target=self.deck_id();self.reference_deck.blockSignals(True);self.reference_deck.clear()
        if self.project:
            for deck in self.project.decks:
                if deck.id!=target:self.reference_deck.addItem(deck.name,deck.id)
        index=self.reference_deck.findData(current);self.reference_deck.setCurrentIndex(index if index>=0 else 0);self.reference_deck.blockSignals(False)
    def _sync_decks(self):
        current=self.deck.currentData();self.deck.blockSignals(True);self.deck.clear()
        for deck in self.project.decks:self.deck.addItem(deck.name,deck.id)
        index=self.deck.findData(current);self.deck.setCurrentIndex(index if index>=0 else 0);self.deck.blockSignals(False);self._sync_reference_decks();self._deck_changed()
    def deck_id(self):return self.deck.currentData()
    def create_deck(self):
        ids=self.selection.selected_ids
        manual=self.create_deck_z.value();policy=DeckPlacementPolicy.MANUAL if manual else DeckPlacementPolicy.AUTOMATIC_SAFE;proposal=CreateDeckFromSelectionService().propose(self.project,ids,policy,16,manual if policy is DeckPlacementPolicy.MANUAL else None,height=208);command=CreateDeckFromSelectionCommand(self.project,proposal,self.document.notify_content_changed)
        self.document.push(command);self._sync_decks();index=self.deck.findData(command.deck.id);self.deck.setCurrentIndex(index);self.operation_log.emit(f"Created {command.deck.name} from selection · Z {command.deck.base_z:g} · {len(ids)} object(s)");return command.deck
    def create_empty_deck(self):
        command=CreateDeckCommand(self.project,self.create_deck_z.value(),self.document.notify_content_changed);self.document.push(command);self._sync_decks();index=self.deck.findData(command.deck.id);self.deck.setCurrentIndex(index);self.operation_log.emit(f"Created empty {command.deck.name} · Z {command.deck.base_z:g}");return command.deck
    def _selection_changed(self,ids):
        deck_id=next((value for value in ids if self.project and any(deck.id==value for deck in self.project.decks)),None)
        if deck_id is not None:
            index=self.deck.findData(deck_id)
            if index>=0:self.deck.setCurrentIndex(index)
        self.refresh()
    def invalidate_preview(self):
        if self.current_proposal is not None:self.current_proposal=None;self.preview_view.set_brush_proposal(None);self.proposal_physical.setText("PREVIEW_STALE · Preview required again\nPhysical World · unchanged")
        self.generate_button.setEnabled(False)
        self.generate_button.setToolTip("Preview is outdated. Preview again before generating.")
        if self.deck_id() is not None:self.action_state.setText("Preview is outdated.")
    def _deck_changed(self,*_args):
        if self.project and self.deck_id() is not None:
            value=next(deck for deck in self.project.decks if deck.id==self.deck_id());self.deck_z.setValue(float(getattr(value,"base_z",0) or 0));self.deck_name.setText(value.name);semantic=next((obj for obj in self.service.eligible(self.project,self.deck_id()) if obj.properties.get("connection_finish")),None);finish=semantic.properties.get("connection_finish","ROOM_COVERED_STRAIGHT") if semantic else "ROOM_COVERED_STRAIGHT";index=self.connection_finish.findData(finish);self.connection_finish.blockSignals(True);self.connection_finish.setCurrentIndex(max(0,index));self.connection_finish.blockSignals(False)
        else:self.deck_name.clear()
        self._sync_reference_decks()
        self.refresh()
    def rename_deck(self):
        command=RenameDeckCommand(self.project,self.deck_id(),self.deck_name.text(),self.document.notify_content_changed);self.document.push(command);self._sync_decks();return command
    def delete_deck(self,confirm_contents=False):
        deck_id=self.deck_id()
        try:command=DeleteDeckCommand(self.project,deck_id,False,self.document.notify_content_changed)
        except ValueError as error:
            if not str(error).startswith("DECK_CONTAINS_CONTENTS"):raise
            if not confirm_contents:
                answer=QMessageBox.question(self,"Delete Deck and Contents","This Deck owns project contents. Delete the Deck and all owned objects?",QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
                if answer is not QMessageBox.StandardButton.Yes:return None
            command=DeleteDeckCommand(self.project,deck_id,True,self.document.notify_content_changed)
        self.document.push(command);self.current_proposal=None;self.selection.clear();self._sync_decks();return command
    def _preview_clicked(self):
        self.operation_log.emit(f"2.5D Preview started · deck {self.deck.currentText()}")
        try:self.preview();self.operation_log.emit(f"2.5D Preview success · {self.summary.text()}")
        except Exception as error:self.operation_log.emit(f"2.5D Preview ERROR · {type(error).__name__}: {error}");self.summary.setText(f"Preview failed · {error}")
    def _generate_clicked(self):
        self.operation_log.emit(f"Physical Generate started · deck {self.deck.currentText()}")
        try:result=self.generate();self.operation_log.emit(f"Physical Generate success · {len(result.semantic_ids)} semantic objects")
        except Exception as error:self.operation_log.emit(f"Physical Generate ERROR · {type(error).__name__}: {error}");self.summary.setText(f"Generate failed · {error}")
    def refresh(self):
        if not self.project:return
        value=self.service.summary(self.project,self.deck_id());ready=len(value.eligible_ids)-len(value.blocked_ids);eligible=self.service.eligible(self.project,self.deck_id());generated=any(obj.generated_object_ids for obj in eligible);stale=any(obj.generated_object_ids and derive_physical_status(obj) is PhysicalStatus.PHYSICAL_STALE for obj in eligible)
        self.generate_button.setText("Regenerate Brushes" if stale else "Generate Brushes");valid=self.deck_id() is not None and bool(eligible) and self.custom_height.value()>0 and self.thickness.value()>0 and self.slab_thickness.value()>0;self.preview_button.setEnabled(valid);self.generate_button.setEnabled(valid and self.current_proposal is not None and self.current_proposal.can_commit)
        attention=len(value.blocked_ids);self.summary.setText(f"{self.deck.currentText()} · {ready} ready"+(f" · {attention} blocked" if attention else ""));self.selected.setText(f"Selected: {len(self.selection.selected_ids)} objects");self.pending.setText(f"Configured: {len(value.configured_ids)} / {len(value.eligible_ids)} · {len(value.pending_ids)} pending");self.review_pending.setEnabled(bool(value.pending_ids))
        if self.deck_id() is None:self.action_state.setText("Select a Deck.")
        elif not eligible and attention:self.action_state.setText("Reference only. In Design, select a shape and assign Room, Corridor or Solid under Semantic.")
        elif not eligible:self.action_state.setText("The selected Deck has no extrudable geometry.")
        elif not valid:self.action_state.setText("Height or thickness is invalid.")
        elif self.current_proposal is None:self.action_state.setText("Preview the extrusion before generating.")
        elif not self.current_proposal.can_commit:self.action_state.setText("Resolve the errors shown in Problems.")
        else:self.action_state.setText(f"Ready · {self.current_proposal.proposed_brush_count} proposed brushes")
        if len(self.selection.selected_ids)==1:
            try:
                obj=self.project.semantic_world.get(self.selection.primary_id);self.z_value.setValue(z_offset(self.project,obj))
                if obj.properties.get("extrusion_configured") and obj.height>0:
                    self.height_preset.setCurrentText(preset_for_height(obj.height).label);self.custom_height.setValue(obj.height);self.thickness.setValue(obj.thickness or DEFAULT_WALL_THICKNESS);self.slab_thickness.setValue(float(obj.properties.get("floor_thickness",obj.thickness or DEFAULT_WALL_THICKNESS)))
            except ValueError:pass
    def apply_express(self):
        if self.deck_id() is None:raise ValueError("CREATE_OR_SELECT_DECK_REQUIRED")
        changes=self.service.express_changes(self.project,self.deck_id(),self._key(self.height_preset),self.custom_height.value(),self.thickness.value(),self.slab_thickness.value(),self.connection_finish.currentData());self.document.push(ConfigureExtrusionCommand(self.project,changes,self.document.notify_content_changed,"Configure Deck Extrusion"));self._sync_decks();return changes
    def apply_manual(self):
        if self.deck_id() is None:raise ValueError("CREATE_OR_SELECT_DECK_REQUIRED")
        changes=self.service.manual_changes(self.project,self.selection.selected_ids,self._key(self.manual_preset),self.manual_custom.value(),self.z_value.value(),self.manual_thickness.value());changes={key:{**value,"deck_id":self.deck_id()} for key,value in changes.items()};self.document.push(ConfigureExtrusionCommand(self.project,changes,self.document.notify_content_changed,"Manual 2.5D — Apply to Selected"));self._sync_decks();return changes
    def apply_deck_base_z(self):
        self.document.push(SetDeckBaseZCommand(self.project,self.deck_id(),self.deck_z.value(),self.document.notify_content_changed))
    def apply_vertical_placement(self):
        if self.deck_id() is None:raise ValueError("SELECT_A_DECK")
        mode=self.placement.currentText().upper()
        if mode.startswith("MANUAL"):value=self.deck_z.value()
        else:
            reference=self.reference_deck.currentData()
            if reference is None:raise ValueError("SELECT_REFERENCE_DECK")
            margin=16.0 if self.margin_mode.currentText().startswith("Auto") else self.margin.value();outer=self.custom_height.value()+2*self.slab_thickness.value();value=relative_deck_base_z(self.project,reference,self.deck_id(),mode,outer,margin)
        self.document.push(SetDeckBaseZCommand(self.project,self.deck_id(),value,self.document.notify_content_changed));self.deck_z.setValue(value);self.invalidate_preview();self.operation_log.emit(f"Deck placement · {mode} · Base Z {value:g}");return value
    def preview(self):
        trace=None
        with performance_trace("PREVIEW",project_performance_revision(self.project),len(self.selection.selected_ids),deck_id=self.deck_id()) as trace:
            with performance_stage("normalization",input_count=len(self.selection.selected_ids)):
                self.apply_express()
            proposal=self.service.proposal(self.project,self.deck_id());self.current_proposal=proposal
            with performance_stage("viewport",output_count=proposal.proposed_brush_count):self.preview_view.preview_scene=self.service.preview(self.project,self.deck_id());self.preview_view.set_brush_proposal(proposal);self.preview_view.update()
        self.last_performance_trace=trace;self.operation_log.emit(trace.format())
        self.proposal_physical.setText(f"Preview valid · {proposal.proposed_brush_count if proposal else 0} Brushes");self.summary.setText(f"{self.deck.currentText()} · preview valid");self.generate_button.setEnabled(bool(proposal and proposal.can_commit));self.action_state.setText(f"Ready · {proposal.proposed_brush_count} proposed brushes" if proposal and proposal.can_commit else "Resolve the errors shown in Problems.");self.generate_button.setToolTip("Generate exactly this preview." if proposal and proposal.can_commit else "Resolve the blocking problems before generating.");return self.preview_view.preview_scene
    def generate(self):
        summary=self.service.summary(self.project,self.deck_id())
        if summary.pending_ids:self.apply_express()
        proposal=self.current_proposal
        if proposal is None:raise RuntimeError("PREVIEW_STALE: Preview required again")
        if proposal.deck_id!=self.deck_id():raise RuntimeError("PREVIEW_STALE:DECK_CHANGED")
        if not proposal.can_commit:
            details="; ".join(f"{item.object_id}: {item.code}" for item in proposal.diagnostics if item.severity=="ERROR") or "; ".join(proposal.conflicts)
            raise RuntimeError("Generate blocked · "+(details or "proposal contains invalid geometry"))
        action="Regenerate" if any(obj.generated_object_ids for obj in self.service.eligible(self.project,self.deck_id())) else "Generate";trace=None
        with performance_trace("GENERATE",project_performance_revision(self.project),len(proposal.affected_ids),deck_id=self.deck_id()) as trace:
            command=GeneratePhysicalGeometryCommand(self.project,proposal,self.document.notify_content_changed,f"{action} Deck — {self.deck.currentText()}");self.document.push(command)
        self.last_performance_trace=trace;self.operation_log.emit(trace.format());self.current_proposal=None;self.view_brush.setEnabled(True);self.refresh();self.proposal_physical.setText("Brushes generated from the validated preview");self.summary.setText(f"{self.deck.currentText()} · {len(command.result.semantic_ids)} generated objects");self.action_state.setText("Generated · source Deck is now authoritative/locked");return command.result
    def select_pending(self):
        values=self.service.summary(self.project,self.deck_id()).pending_ids;self.selection.set_selection(values);return values
