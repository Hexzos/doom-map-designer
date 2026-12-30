"""Small modeless reference-generator tool; one parameter and commit route."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QVBoxLayout, QFormLayout, QHBoxLayout, QWidget, QScrollArea, QLabel, QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit, QPushButton

from dmd.core.generative.contracts import SemanticScope
from dmd.project.box_array import BoxArray, preset_parameters
from dmd.project.generation_regeneration import regeneration_set
from dmd.project.physical_editing import PhysicalEditingService


def selected_array_source(project, selected_ids):
    """Resolve explicit selection through existing ownership, never display labels."""
    sources = {}
    semantic = {obj.id: obj for obj in project.semantic_world.objects}
    physical = {obj.id: obj for obj in project.physical_world.objects}
    for selected_id in selected_ids:
        source = semantic.get(selected_id)
        if source is None:
            owner = physical.get(selected_id)
            if owner is None:
                try:
                    owner, _ = PhysicalEditingService().find(project, selected_id)
                except ValueError:
                    raise ValueError("Selection is unavailable. Select a Room, Corridor or Solid in Project.") from None
            source = semantic.get(owner.semantic_object_id)
            if source is None:
                raise ValueError("This brush has no Room, Corridor or Solid source. Select a source under Project > Decks.")
        if source.kind.upper() not in {"ROOM", "CORRIDOR", "SOLID"}:
            raise ValueError("Box Array needs a Room, Corridor or Solid; this selection has another type.")
        sources[source.id] = source
    if len(sources) != 1:
        raise ValueError("Select one Room, Corridor or Solid, or brushes belonging to the same source.")
    return next(iter(sources.values()))


class BoxArrayDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.controller = window.generation
        self.proposal_id = None
        self.targets = ()
        self.setWindowTitle("Box Array")
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.resize(360, 470)
        layout = QVBoxLayout(self)
        self.mode = QComboBox()
        self.mode.addItems(("Preset", "Advanced"))
        layout.addWidget(self.mode)
        self.workflow = QLabel("Box Array · 3D preview\nPreset fits boxes to a built interior. Advanced uses your dimensions and offsets.")
        self.workflow.setWordWrap(True)
        self.workflow.setToolTip("Available from any workspace; opens in 3D. To replace an existing Box Array, use Build > Regenerate Selected Box Array.")
        layout.addWidget(self.workflow)
        self.target = QLabel("")
        self.target.setWordWrap(True)
        layout.addWidget(self.target)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        form = QFormLayout(content)
        self.fields = {}
        self.advanced_rows = []
        for spec in BoxArray.definition.parameters:
            if spec.choices:
                field = QComboBox()
                for value in spec.choices:
                    field.addItem(str(value), value)
                field.currentIndexChanged.connect(self._invalidate)
            elif spec.value_type is int:
                field = QSpinBox()
                field.setRange(int(spec.minimum), int(spec.maximum))
                field.setValue(spec.default)
                field.valueChanged.connect(self._invalidate)
            else:
                field = QDoubleSpinBox()
                field.setDecimals(3)
                field.setRange(spec.minimum, spec.maximum)
                field.setValue(spec.default)
                field.valueChanged.connect(self._invalidate)
            self.fields[spec.name] = field
            label = QLabel(spec.name.replace("_", " ").title())
            form.addRow(label, field)
            if spec.name not in {"rows", "columns"}:
                self.advanced_rows.append((label, field))
        self.seed = QLineEdit("0")
        self.seed.textChanged.connect(self._invalidate)
        label = QLabel("Seed")
        form.addRow(label, self.seed)
        self.advanced_rows.append((label, self.seed))
        scroll.setWidget(content)
        layout.addWidget(scroll)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        actions = QHBoxLayout()
        self.preview_button = QPushButton("Preview")
        self.accept_button = QPushButton("Accept")
        self.cancel_button = QPushButton("Cancel")
        self.accept_button.setEnabled(False)
        for button in (self.preview_button, self.accept_button, self.cancel_button):
            actions.addWidget(button)
        layout.addLayout(actions)
        self.preview_button.clicked.connect(self.preview)
        self.accept_button.clicked.connect(self.commit)
        self.cancel_button.clicked.connect(self.reject)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self.controller.document.content_changed.connect(self._refresh)
        self.controller.document.project_changed.connect(self._invalidate)
        self.controller.grid.changed.connect(self._invalidate)
        self.window.selection.changed.connect(self._selection_changed)
        self._set_values(preset_parameters(self.controller.grid.value))
        self._mode_changed()
        self._selection_changed()

    def _selection_changed(self, *_):
        if self.targets:
            return
        self._invalidate()
        try:
            source = selected_array_source(self.controller.document.project, self.window.selection.selected_ids)
            self.target.setText(f"Source: {source.name} ({source.kind.title()})")
            if not any(o.semantic_object_id == source.id and not o.properties.get('generation')
                       for o in self.controller.document.project.physical_world.objects):
                self.target.setText(self.target.text() + " — source preview only; enclosure not built.")
            self.preview_button.setEnabled(True)
            self.preview_button.setToolTip("Preview new boxes inside this source in 3D.")
        except ValueError as exc:
            self.target.setText(str(exc))
            self.preview_button.setEnabled(False)
            self.preview_button.setToolTip(str(exc))
        self.status.clear()

    def _set_values(self, values):
        for name, value in values.items():
            field = self.fields[name]
            if isinstance(field, QComboBox):
                field.setCurrentIndex(field.findData(value))
            else:
                field.setValue(value)

    def parameters(self):
        return {name: field.currentData() if isinstance(field, QComboBox) else field.value()
                for name, field in self.fields.items()}

    def _mode_changed(self, *_):
        advanced = self.mode.currentText() == "Advanced"
        if not advanced:
            defaults = {s.name: s.default for s in BoxArray.definition.parameters}
            defaults.update(preset_parameters(self.controller.grid.value))
            self._set_values(defaults)
            self.seed.setText("0")
        for label, field in self.advanced_rows:
            label.setVisible(advanced)
            field.setVisible(advanced)
        self._invalidate()

    def set_regeneration(self, ids):
        ids, data = regeneration_set(self.controller.document.project, ids)
        if data["generator_id"] != BoxArray.definition.id or data["generator_version"] != BoxArray.definition.version:
            raise ValueError("Select a Box Array generated with the installed version.")
        self.targets = ids
        self.preview_button.setEnabled(True)
        self.mode.setCurrentText("Advanced")
        self._set_values(data["parameters"])
        self.seed.setText(str(data["seed"]))
        self.target.setText("Regenerate selected Box Array. Original geometry remains until Accept.")
        self.workflow.setText("Regenerate Box Array · 3D preview\nReplace the selected array. Preview, then Accept.")

    def _invalidate(self, *_):
        if self.proposal_id:
            self.controller.cancel(self.proposal_id)
            self.status.setText("Preview cleared. Check the position and preview again.")
        self.proposal_id = None
        if hasattr(self, "accept_button"):
            self.accept_button.setEnabled(False)

    def _refresh(self, *_):
        if self.proposal_id:
            assessment = self.controller.session.lifecycle.state(self.proposal_id)
            self.accept_button.setEnabled(assessment.ready_for_accept)
            if not assessment.ready_for_accept:
                self.status.setText("Preview is no longer current. Generate another Preview.")

    def preview(self):
        self._invalidate()
        try:
            seed = int(self.seed.text())
            if self.targets:
                proposal = self.controller.regenerate_selected(self.targets, self.parameters(), seed)
            else:
                project = self.controller.document.project
                source = selected_array_source(project, self.window.selection.selected_ids)
                built = any(o.semantic_object_id == source.id and not o.properties.get("generation")
                            for o in project.physical_world.objects)
                if built and self.mode.currentText() == "Preset":
                    from dmd.project.generation_interior import fit_interior_preset
                    fitted = fit_interior_preset(project, source.id, self.controller.grid.value,
                                                self.fields['rows'].value(), self.fields['columns'].value())
                    self._set_values(dict(fitted.parameters))
                    self.seed.setText("0")
                    size = " × ".join(f"{v:g}" for v in fitted.dimensions)
                    self.target.setText(f"Source: {source.name} — usable interior {size}; floor/ceiling support and {fitted.supporting_sides-2} boundary wall directions found. Openings remain clear.")
                proposal = self.controller.generate(BoxArray.definition.id, BoxArray.definition.version,
                    self.parameters(), scope=SemanticScope.SELECTED, deck_id=source.deck_id,
                    source_ids=(source.id,), seed=seed)
            self.proposal_id = proposal.id
            frame = self.controller.preview(proposal.id)
            self.accept_button.setEnabled(frame is not None)
            if frame is None:
                assessment = self.controller.session.lifecycle.state(proposal.id)
                from .placement_feedback import preview_error
                raise preview_error(self.window, assessment)
            self.window.workspace_actions["3D"].trigger()
            view = self.window.workspace.views["3D"]
            vertices = [v for wire in frame.wireframes for v in wire.vertices]
            bounds = tuple(min(v[i] for v in vertices) for i in range(3)) + tuple(max(v[i] for v in vertices) for i in range(3))
            # Presentation-only framing: do not persist camera state during Preview.
            if view.view_mode.value == "Perspective":
                view._frame_perspective(bounds)
            elif view.view_mode.value == "Free":
                view.navigation.free.frame_bounds(bounds)
            view.update()
            self.status.setText(f"{len(frame.wireframes)} boxes ready for review.")
        except (ValueError, TypeError, KeyError) as exc:
            self.status.setText(str(exc))
            if self.proposal_id is None:
                from .placement_feedback import details
                details(self.window, str(exc))

    def commit(self):
        if not self.proposal_id:
            return
        try:
            self.controller.accept(self.proposal_id)
            self.proposal_id = None
            if not self.window.construction.repeat_after(self):
                super().accept()
        except (ValueError, RuntimeError, KeyError) as exc:
            self.status.setText(str(exc))
            self.accept_button.setEnabled(False)

    def reject(self):
        self._invalidate()
        super().reject()
