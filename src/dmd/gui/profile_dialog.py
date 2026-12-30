"""Manual geometry tools hosted by the existing Edit Geometry inspector."""
from dataclasses import replace
from PySide6.QtWidgets import (QDialog,QLabel,QComboBox,QFormLayout,QVBoxLayout,
                               QPushButton,QSpinBox,QPlainTextEdit)
from dmd.project.profiles import OPTIONS,Profile,footprint,profile,propose,reconstruct,specs
from dmd.project.xyz import extract,validate_edit


class ProfileDialog(QDialog):
    def __init__(self,w,family):
        super().__init__(w)
        self.w=w
        self.profile_family=family
        self.vertex=family=="vertex"
        self.ctrl=w.generation
        self.pending=None
        self.source=None
        self.setWindowTitle("Edit vertex" if self.vertex else "Profile & extrude")
        layout=QVBoxLayout(self)
        layout.addWidget(QLabel("Select one independent brush. Only planar faces can move."
                                if self.vertex else "Create a solid. Origin and corners must be on grid."))
        self.form=QFormLayout()
        layout.addLayout(self.form)
        self.kind=QComboBox()
        self.kind.addItems(["Offset","Absolute"] if self.vertex else list(OPTIONS))
        self.form.addRow("Position" if self.vertex else "Section",self.kind)
        self.choice=QComboBox()
        if not self.vertex:
            self.choice.addItems(["Z","X","Y"])
            self.choice.setToolTip("Z uses X,Y. X uses Y,Z. Y uses X,Z.")
        self.form.addRow("Vertex XYZ" if self.vertex else "Extrude along",self.choice)
        self.fields={}
        defaults={} if self.vertex else {s.name:s.default for k in OPTIONS for s in specs(k)}
        if not self.vertex:
            self.text=QPlainTextEdit("0 0\n128 0\n128 96\n0 96")
            self.text.setMaximumHeight(140)
            self.form.addRow("Closed U V pairs",self.text)
            self.text.textChanged.connect(self.clear)
            self.copy=QPushButton("Edit as custom outline")
            self.copy.clicked.connect(self.custom)
            self.form.addRow(self.copy)
            self.outline=QPushButton("Copy selected outline")
            self.outline.clicked.connect(self.load_outline)
            self.form.addRow(self.outline)
            self.origin_id="Contour"
            self.text.textChanged.connect(self.reset_origin)
            defaults["depth"]=64
        for k,value in {**defaults,"X":0,"Y":0,"Z":0}.items():
            field=QSpinBox()
            field.setRange(-65536,65536)
            field.setValue(value)
            field.valueChanged.connect(self.clear)
            self.form.addRow(k.capitalize(),field)
            self.fields[k]=field
        self.status=QLabel()
        layout.addWidget(self.status)
        for label,slot in (("Preview",self.preview),("Accept",self.commit),("Cancel",self.reject)):
            button=QPushButton(label)
            button.clicked.connect(slot)
            layout.addWidget(button)
            if label=="Accept":
                self.accept_button=button
        self.kind.currentTextChanged.connect(self.refresh)
        self.choice.currentIndexChanged.connect(self.clear)
        self.connections=[(w.selection.changed,self.refresh),(w.selection.component_changed,self.refresh),(w.grid.changed,self.refresh),
                          (w.document.content_changed,self.refresh),(w.document.project_changed,self.reject),
                          (w.workspace.spatial_view.currentTextChanged,self.clear)]
        for signal,slot in self.connections:
            signal.connect(slot)
        self.finished.connect(self.detach)
        self.refresh()

    def detach(self,*_):
        for signal,slot in self.connections:
            signal.disconnect(slot)
        self.clear()

    def clear(self,*_):
        self.pending=None
        self.ctrl.present_xyz()
        self.accept_button.setEnabled(False)
        self.status.setText("Preview to check geometry and grid.")

    def refresh(self,*_):
        self.clear()
        for key,field in self.fields.items():
            field.setSingleStep(1 if key=="steps" else int(self.w.grid.value))
        if self.vertex:
            self.choice.clear()
            self.source=None
            try:
                src=extract(self.w.document.project,self.w.selection.selected_ids)
                if len(src.pieces)!=1:
                    raise ValueError("Select one manual brush.")
                ref=self.w.selection.selected_component
                if len(self.w.selection.selected_components)>1:
                    raise ValueError("Select only one component.")
                self.source=src
                for i,v in enumerate(src.vertices):
                    self.choice.addItem(f"{i+1}   "+", ".join(f"{x:g}" for x in v))
                if ref and ref.component_type=="VERTEX" and ref.brush_id==src.keys[0][1]:
                    self.choice.setCurrentIndex(ref.topology_index)
            except ValueError as exc:
                self.status.setText(str(exc))
        else:
            kind=self.kind.currentText()
            visible={s.name for s in specs(kind)}|{"depth","X","Y","Z"}
            for key,field in self.fields.items():
                self.form.setRowVisible(field,key in visible)
            self.form.setRowVisible(self.text,kind=="Custom")
            self.form.setRowVisible(self.copy,kind!="Custom")

    def reset_origin(self):
        self.origin_id="Contour"

    def load_outline(self):
        self.clear()
        try:
            ids=self.w.selection.selected_ids
            if len(ids)!=1:
                raise ValueError("Select one closed outline.")
            section,axis,base=Profile.from_selection(self.w.document.project,ids[0])
            if int(base)!=base or abs(base)>65536:
                raise ValueError("The base is outside the supported integer range.")
            self.text.setPlainText("\n".join(f"{x} {y}" for x,y in section.points))
            self.origin_id=section.source
            self.choice.setCurrentText(axis)
            for key in "XYZ":
                self.fields[key].setValue(int(base) if key==axis else 0)
            self.kind.setCurrentText("Custom")
        except ValueError as exc:
            self.status.setText(str(exc))

    def section(self):
        kind=self.kind.currentText()
        if kind=="Custom":
            lines=self.text.toPlainText().splitlines()
            return Profile.custom(footprint([tuple(map(float,line.split())) for line in lines if line.strip()]),self.origin_id)
        return profile(kind,**{s.name:self.fields[s.name].value() for s in specs(kind)})

    def custom(self):
        try:
            self.text.setPlainText("\n".join(f"{x} {y}" for x,y in self.section().points))
            self.kind.setCurrentText("Custom")
        except ValueError as exc:
            self.status.setText(str(exc))

    def preview(self):
        self.clear()
        p=self.w.document.project
        step=self.w.grid.value
        ids=tuple(self.w.selection.selected_ids)
        xyz=tuple(self.fields[k].value() for k in "XYZ")
        try:
            if self.vertex:
                src=self.source
                i=self.choice.currentIndex()
                if not src or i<0 or extract(p,ids)!=src:
                    raise ValueError("Select one manual brush again.")
                pivot=src.vertices[i]
                delta=tuple(a-b for a,b in zip(xyz,pivot)) if self.kind.currentIndex() else xyz
                request=dict(vertex=i,delta=delta)
                target=reconstruct(src,**request)
                validate_edit(p,src,target,step,self.ctrl.reservations())
                self.pending=(src,request,step)
            else:
                request=(self.section(),self.choice.currentText(),self.fields["depth"].value(),xyz)
                target=propose(p,*request,step,self.ctrl.reservations())
                src=replace(target,pieces=(),vertices=())
                pivot=xyz
                self.pending=(target,request,step,ids)
            self.ctrl.present_xyz(src,target,pivot)
            self.status.setText(f"Preview ready · {len(target.pieces)} brush(es) · Grid {step}")
            self.accept_button.setEnabled(True)
        except (ValueError,RuntimeError,OverflowError) as exc:
            self.clear()
            self.status.setText(str(exc))

    def commit(self):
        if not self.pending:
            return
        try:
            accept=self.ctrl.accept_xyz if self.vertex else self.ctrl.accept_profile
            accept(*self.pending)
            self.accept()
        except (ValueError,RuntimeError) as exc:
            self.clear()
            self.status.setText(str(exc))
