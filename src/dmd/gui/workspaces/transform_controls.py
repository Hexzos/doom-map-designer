"""Shared compact numeric transform controls for authoring workspaces."""

from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDoubleSpinBox, QGridLayout, QGroupBox, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget
from dmd.core.world_coordinates import DMD_WORLD_COORDINATE_LIMIT


@dataclass(frozen=True)
class TransformCapabilities:
    position_axes: tuple[str, ...] = ()
    rotation_axes: tuple[str, ...] = ()
    scale_axes: tuple[str, ...] = ()
    supports_reset: bool = False


class TransformAxisControl(QWidget):
    """One axis row. Slider range is convenience only; the field is authoritative."""

    committed = Signal(float)
    previewed = Signal(float)

    def __init__(self, axis, unit, minimum, maximum, neutral=0.0, parent=None):
        super().__init__(parent)
        self.axis = axis
        self.neutral = float(neutral)
        self._updating = False
        self.label = QLabel(axis)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(round(minimum * 10), round(maximum * 10))
        self.slider.setObjectName(f"transform{axis}Slider")
        self.field = QDoubleSpinBox()
        self.field.setDecimals(4)
        self.field.setRange(-1_000_000_000, 1_000_000_000)
        self.field.setSuffix(f" {unit}")
        self.field.setKeyboardTracking(False)
        self.field.setObjectName(f"transform{axis}Value")
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label, 0, 0)
        layout.addWidget(self.slider, 0, 1)
        layout.addWidget(self.field, 0, 2)
        self.slider.valueChanged.connect(self._slider_changed)
        self.slider.sliderMoved.connect(lambda value: self.previewed.emit(value / 10.0))
        self.slider.sliderReleased.connect(lambda: self.committed.emit(self.field.value()))
        self.field.editingFinished.connect(lambda: self.committed.emit(self.field.value()))

    def _slider_changed(self, value):
        if self._updating:
            return
        self._updating = True
        self.field.setValue(value / 10.0)
        self._updating = False

    def set_value(self, value, mixed=False):
        self._updating = True
        self.field.setSpecialValueText("Mixed" if mixed else "")
        if mixed:
            self.field.setMinimum(-1_000_000_000)
            self.field.setValue(self.field.minimum())
        else:
            self.field.setValue(float(value))
            visual = max(self.slider.minimum(), min(self.slider.maximum(), round(float(value) * 10)))
            self.slider.setValue(visual)
        self._updating = False


class NumericTransformPanel(QWidget):
    """Capability-driven transform UI shared by SVG, Brush and future 3D contexts."""

    transform_requested = Signal(str, str, float)
    transform_preview_requested = Signal(str, str, float)
    reset_requested = Signal()

    def __init__(self, capabilities, object_prefix="transform", parent=None):
        super().__init__(parent)
        self.capabilities = capabilities
        self.controls = {}
        self.setObjectName(f"{object_prefix}Panel")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        specs = (
            ("POSITION", capabilities.position_axes, "u", -512, 512),
            ("ROTATION", capabilities.rotation_axes, "°", 0, 359.9),
            ("SCALE", capabilities.scale_axes, "%", -100, 100),
        )
        for operation, axes, unit, low, high in specs:
            if not axes:
                continue
            group = QGroupBox(operation.title())
            group.setObjectName(f"{object_prefix}{operation.title()}Group")
            group_layout = QVBoxLayout(group)
            for axis in axes:
                key = f"{operation}:{axis}"
                row = TransformAxisControl(axis, unit, low, high)
                if operation=="POSITION":row.field.setRange(-DMD_WORLD_COORDINATE_LIMIT,DMD_WORLD_COORDINATE_LIMIT)
                row.slider.setObjectName(f"{object_prefix}{operation.title()}{axis}Slider")
                row.field.setObjectName(f"{object_prefix}{operation.title()}{axis}Value")
                row.committed.connect(lambda value, op=operation, ax=axis: self.transform_requested.emit(op, ax, value))
                row.previewed.connect(lambda value, op=operation, ax=axis: self.transform_preview_requested.emit(op, ax, value))
                self.controls[key] = row
                group_layout.addWidget(row)
            outer.addWidget(group)
        self.reset_button = QPushButton("Reset Transform")
        self.reset_button.setObjectName(f"{object_prefix}ResetTransform")
        self.reset_button.setVisible(capabilities.supports_reset)
        self.reset_button.clicked.connect(self.reset_requested)
        outer.addWidget(self.reset_button)
        outer.addStretch()

    def set_values(self, values, mixed=()):
        mixed = set(mixed)
        for key, control in self.controls.items():
            control.set_value(values.get(key, control.neutral), key in mixed)

    def set_available(self, available):
        self.setEnabled(bool(available))
