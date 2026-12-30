from PySide6.QtWidgets import QComboBox,QDialog,QDialogButtonBox,QDoubleSpinBox,QFormLayout,QLabel

from dmd.project import AXIS_CONVERSIONS,ObjImportService

class ObjImportDialog(QDialog):
    """Compact explicit OBJ review; no project mutation occurs in this dialog."""
    def __init__(self,path,parent=None):
        super().__init__(parent);self.path=path;self.service=ObjImportService();self.setWindowTitle("Import OBJ · Review");self.axis=QComboBox();self.axis.addItems(AXIS_CONVERSIONS);self.scale=QDoubleSpinBox();self.scale.setRange(.000001,1000000);self.scale.setDecimals(6);self.scale.setValue(1);self.summary=QLabel();self.summary.setWordWrap(True);buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout=QFormLayout(self);layout.addRow("File",QLabel(str(path)));layout.addRow("Axis Conversion",self.axis);layout.addRow("Scale Factor",self.scale);layout.addRow(self.summary);layout.addRow(buttons);self.axis.currentTextChanged.connect(self.refresh);self.scale.valueChanged.connect(self.refresh);self.preview=None;self.refresh()
    def refresh(self,*_args):
        try:
            self.preview=self.service.parse(self.path,self.axis.currentText(),self.scale.value());p=self.preview;bounds=" ".join(f"{value:g}" for value in p.bounds) if p.bounds else "—";self.summary.setText(f"Vertices: {p.vertex_count}\nFaces: {p.face_count}\nObjects: {len(p.objects)}\nGroups: {len(p.groups)}\nMaterials: {len(p.materials)}\nBounds: {bounds}\nWarnings: {len(p.warnings)}\n\nImported Source Geometry · excluded from Doom 3 MAP export")
        except ValueError as exc:self.preview=None;self.summary.setText(str(exc))
    def accept(self):
        if self.preview is not None:super().accept()
