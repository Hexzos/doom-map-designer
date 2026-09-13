"""Materials mapping panel; presets and custom sizes share surface commands."""
from dataclasses import replace
from PySide6.QtWidgets import QWidget,QFormLayout,QVBoxLayout,QLabel,QDoubleSpinBox,QPushButton,QComboBox,QGroupBox,QScrollArea
from dmd.gui.commands.surface_commands import SetSurfaceStateCommand
from dmd.gui.viewports.brush_surface_item import texture_axes
from dmd.project.physical_editing import PhysicalEditingService,PlaneSolidService

TEXTURE_SIZE_PRESETS=(("Small · more repeats",64),("Medium",128),("Large",256),("Extra Large",512),("Very Large · fewer repeats",1024))

class SurfaceMappingPanel(QWidget):
    def __init__(self,document=None,parent=None):
        super().__init__(parent);self.setObjectName("surfaceMappingPanel")
        self.document=document;self.targets=();self._context=None
        outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        body=QWidget();form=QFormLayout(body);self.scroll.setWidget(body);outer.addWidget(self.scroll)
        self.scope=QLabel();self.scope.setWordWrap(True);form.addRow(self.scope)
        hint=QLabel("Choose a texture size. Larger presets repeat the image less often.");hint.setWordWrap(True);form.addRow(hint)
        self.preset=QComboBox();self.preset.setObjectName("textureSizePreset")
        for label,size in TEXTURE_SIZE_PRESETS:self.preset.addItem(label,size)
        self.preset.setCurrentIndex(1);form.addRow("Size to apply",self.preset)
        self.apply_size=QPushButton("Apply Preset");self.apply_size.setObjectName("applyTextureSize")
        self.apply_size.clicked.connect(lambda:self._apply_size(self.preset.currentData(),self.preset.currentData()));form.addRow(self.apply_size)
        self.fit=QPushButton("Fit Once on Each Face");self.fit.setObjectName("fitTextureFaces")
        self.fit.setToolTip("One image across each face. May stretch the image to match the face.")
        self.fit.clicked.connect(self._fit);form.addRow(self.fit)
        self.advanced=QGroupBox("Advanced");self.advanced.setObjectName("textureMappingAdvanced");self.advanced.setCheckable(True);self.advanced.setChecked(False)
        advanced_layout=QVBoxLayout(self.advanced);self.advanced_body=QWidget();custom=QFormLayout(self.advanced_body);advanced_layout.addWidget(self.advanced_body)
        explanation=QLabel("Custom size per repeat, in units. X/Y are texture axes (U/V), not object dimensions. Range: 1–65536 u.");explanation.setWordWrap(True);custom.addRow(explanation)
        self.size_u=QDoubleSpinBox();self.size_v=QDoubleSpinBox()
        for name,widget in (("textureSizeU",self.size_u),("textureSizeV",self.size_v)):
            widget.setObjectName(name);widget.setRange(1,65536);widget.setDecimals(3);widget.setSuffix(" u");widget.setValue(128)
        custom.addRow("X / Width",self.size_u);custom.addRow("Y / Height",self.size_v)
        self.apply_custom=QPushButton("Apply Custom Size");self.apply_custom.setObjectName("applyCustomTextureSize")
        self.apply_custom.clicked.connect(lambda:self._apply_size(self.size_u.value(),self.size_v.value()));custom.addRow(self.apply_custom)
        self.advanced_body.hide();self.advanced.toggled.connect(self.advanced_body.setVisible);form.addRow(self.advanced)
        self.status=QLabel("No changes until Apply or Fit.");self.status.setWordWrap(True);form.addRow(self.status)
        self.set_context((), "Select an unlocked Brush, group or Face.")
    def set_context(self,targets,reason=""):
        targets=tuple(targets);key=(id(self.document.project) if self.document else None,targets,reason)
        changed=key!=self._context;self._context=key;self.targets=targets
        enabled=bool(targets and self.document and not reason)
        self.scope.setText(reason or f"{len(targets)} faces · mapping is applied separately to each face")
        for widget in (self.apply_size,self.apply_custom,self.fit):
            widget.setEnabled(enabled);widget.setToolTip(reason if not enabled else ("One image per face; may stretch." if widget is self.fit else "Apply to the current Brush / Face selection."))
        self.preset.setEnabled(enabled);self.size_u.setEnabled(enabled);self.size_v.setEnabled(enabled)
        if changed:self.status.setText("No changes until Apply or Fit.")
        if not enabled:return
        service=PhysicalEditingService();surfaces=[]
        for brush_id,index in targets:
            obj,i=service.find(self.document.project,brush_id);surfaces.append(obj.brushes[i].surfaces[index])
        for axis,widget in (("scale_u",self.size_u),("scale_v",self.size_v)):
            values={abs(1/getattr(surface,axis)) for surface in surfaces if getattr(surface,axis)}
            if len(values)==1:widget.setValue(next(iter(values)));widget.setToolTip("Current size per repeat.")
            else:widget.setToolTip("Selection has mixed sizes. Apply Custom sets the chosen value on every target.")
    def _apply_size(self,u,v):
        if not self.targets or self.document is None or not self.apply_size.isEnabled():return
        command=SetSurfaceStateCommand(self.document.project,self.targets,lambda s:replace(s,scale_u=(1 if s.scale_u>=0 else -1)/u,scale_v=(1 if s.scale_v>=0 else -1)/v,provenance="USER_OVERRIDE"),"Texture Repeat Size",self.document.notify_content_changed)
        self.document.push(command);self.status.setText("Size applied · one Undo step.")
    def _fit(self):
        if not self.targets or self.document is None:return
        try:
            command=SetSurfaceStateCommand(self.document.project,self.targets,lambda s:s,"Fit Texture on Faces",self.document.notify_content_changed)
            service=PhysicalEditingService();result=[]
            for brush_id,index in self.targets:
                obj,i=service.find(self.document.project,brush_id);brush=obj.brushes[i];plane=brush.planes[index]
                report=PlaneSolidService().analyze(brush)
                if not report.metrics:raise ValueError("Face geometry is not valid.")
                points=[p for p in report.metrics.vertices if abs(sum(p[j]*n for j,n in enumerate((plane.a,plane.b,plane.c)))+plane.d)<1e-5]
                axes=texture_axes(plane);bounds=[(min(sum(p[j]*a[j] for j in range(3)) for p in points),max(sum(p[j]*a[j] for j in range(3)) for p in points)) for a in axes]
                if any(high-low<=1e-8 for low,high in bounds):raise ValueError("Face has no usable texture area.")
                (lo_u,hi_u),(lo_v,hi_v)=bounds;su,sv=1/(hi_u-lo_u),1/(hi_v-lo_v)
                result.append(replace(brush.surfaces[index],scale_u=su,scale_v=sv,shift_u=-lo_u*su,shift_v=-lo_v*sv,rotation=0,provenance="FIT"))
            command.new=result;self.document.push(command);self.status.setText("One image fitted to each face · one Undo step.")
        except ValueError as error:self.status.setText(str(error))
