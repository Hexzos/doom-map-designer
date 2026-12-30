"""Physical face interaction using the existing 3D picker and generation frame."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor,QPen
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QFormLayout,QLabel,QComboBox,
                               QPushButton,QDoubleSpinBox,QHBoxLayout)
from dmd.gui.viewports.spatial_navigation import SpatialView
from dmd.project.faces import resolve,normal,cardinal,displaced,anchored
from dmd.project.xyz import validate_edit


class FaceDialog(QDialog):
    def __init__(self,w):
        super().__init__(w)
        self.w=w
        self.view=w.workspace.views['3D']
        self.ctrl=w.generation
        self.active=self.hover=self.source=self.pending=self.component=None
        self.busy=False
        self.setWindowTitle("Edit Face / Anchor Copy")
        self.setMinimumWidth(420)
        self.resize(470,480)
        layout=QVBoxLayout(self)
        def label(text):
            item=QLabel(text)
            item.setWordWrap(True)
            item.setMinimumHeight(3*self.fontMetrics().lineSpacing()+4)
            item.setTextFormat(Qt.TextFormat.PlainText)
            layout.addWidget(item)
            return item
        label("Click a visible face in Perspective. Move changes one plane. Anchor places a separate copy. Esc cancels.")
        self.info=label("Select a face to begin.")
        form=QFormLayout()
        layout.addLayout(form)
        self.form=form
        def choice(title,options):
            box=QComboBox()
            box.addItems(options)
            form.addRow(title,box)
            box.currentIndexChanged.connect(self.preview)
            return box
        self.faces=QComboBox()
        self.faces.setToolTip("Click a brush first. Choose another side here if it is hidden.")
        form.addRow("Face on brush",self.faces)
        self.faces.activated.connect(self.other_face)
        self.mode=choice("Operation",["Move along normal","Absolute plane position"])
        self.axis=choice("Rotate about",list("XYZ"))
        self.degrees=choice("Degrees",["0","90","180","270"])
        self.fields=[]
        for name in ("Offset","Second offset"):
            field=QDoubleSpinBox()
            field.setDecimals(5)
            field.setRange(-1000000,1000000)
            field.setKeyboardTracking(False)
            field.valueChanged.connect(self.preview)
            form.addRow(name,field)
            self.fields.append(field)
        self.fields[0].setValue(w.grid.value)
        self.anchor=QPushButton("Use face as copy source")
        self.anchor.clicked.connect(self.pin)
        layout.addWidget(self.anchor)
        self.status=label("")
        buttons=QHBoxLayout()
        layout.addLayout(buttons)
        self.accept_button=QPushButton("Accept")
        for b,fn in [(QPushButton("Preview"),self.preview),(self.accept_button,self.commit),
                     (QPushButton("Cancel"),self.reject)]:
            b.setAutoDefault(False)
            b.clicked.connect(fn)
            buttons.addWidget(b)
        self.links=[(w.selection.changed,self.reset_face),(w.selection.component_changed,self.select),
                    (w.document.content_changed,self.invalidate),(w.document.project_changed,self.reject),
                    (w.grid.changed,self.preview)]
        for signal,fn in self.links:
            signal.connect(fn)
        self.finished.connect(self.detach)
        self.view.face_tool=self
        self.view.update()
        self.select(w.selection.selected_component)

    def pick(self,point,click):
        hit=(self.view._exact_hit(point,unique=True) if self.view.view_mode in
             (SpatialView.FREE,SpatialView.PERSPECTIVE) else None)
        self.hover=hit[3] if hit else None
        self.view.update()
        if click:
            if self.hover:
                self.w.selection.select_component(self.hover)
            else:
                self.w.selection.clear_component()
                self.reset_face()
                self.status.setText("Choose Perspective and click inside one face, away from shared edges.")

    def paint(self,painter):
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for _,poly,_,ref,_world in self.view._geometry_hits:
            if ref is None:
                continue
            selected=ref==self.component
            if not selected and ref!=self.hover:
                continue
            painter.setPen(QPen(QColor("#ffc56e" if selected else "#ffffff"),3 if selected else 2))
            painter.drawPolygon(poly)
            if not selected or self.source:
                painter.drawText(poly.boundingRect().center(),"Support" if selected else "Click face")
            if selected and self.active:
                center=self.active.center
                a=self.view._project(center)
                b=self.view._project(tuple(x+32*n for x,n in zip(center,normal(self.active.plane))))
                if a is not None and b is not None:
                    painter.setPen(QPen(QColor("#edf6ff"),2))
                    painter.drawLine(a,b)
                    caption=" + Normal"
                    if self.pending and not self.source:
                        offset=self.pending[3]['offset']
                        caption=f"  {offset:+g} u along normal"
                    painter.drawText(b,caption)
        painter.restore()

    def reset_face(self,*_):
        if self.busy:return
        self.faces.clear()
        self.active=self.component=None
        self.info.setText("Click a support face." if self.source else "Click one visible face.")
        self.preview()

    def invalidate(self,*_):
        self.source=None
        self.reset_face()

    def detach(self,*_):
        if self.view.face_tool is not self:return
        self.view.face_tool=None
        self.ctrl.present_xyz()
        for signal,fn in self.links:
            signal.disconnect(fn)

    def select(self,ref):
        if self.busy:return
        self.reset_face()
        if not ref or ref.component_type!='FACE' or len(self.w.selection.selected_components)!=1:return
        try:
            p=self.w.document.project
            face=resolve(p,ref)
            obj=next(o for o in p.physical_world.objects if o.id==ref.physical_object_id)
            self.active,self.component=face,ref
            for i,plane in enumerate(face.selection.pieces[0].planes):
                self.faces.addItem(f"{i+1}   Normal {normal(plane)}")
            self.faces.setCurrentIndex(face.index)
            self.info.setText(f"{obj.name} / Brush {face.selection.keys[0][2]+1} / Face {face.index+1}\n"
                              f"Normal {normal(face.plane)}   Material {face.surface.material}")
            self.info.setToolTip(f"Plane {face.plane}   Surface {face.surface}")
            self.preview()
        except (ValueError,RuntimeError,IndexError) as exc:
            self.error(exc)

    def other_face(self,index):
        if not self.component or index<0:return
        from dataclasses import replace
        ref=self.component
        self.w.selection.select_component(replace(ref,topology_index=index,
                                                 component_id=f"{ref.brush_id}:face:{index}"))

    def pin(self):
        if not self.source and self.active:
            record=self.active.selection.source.read()['records'][0]
            if record['owner']:
                self.status.setText("Use an independent manual brush as source. Built faces can support a copy.")
                return
        self.source_ref = None if self.source else self.component
        self.source=None if self.source else self.active
        self.reset_face()
        for field in self.fields:field.setValue(0)

    def error(self,exc):
        self.w.output_panel.write(f"Face operation: {exc}")
        self.status.setText("Face edit blocked. Select an unlocked face or reduce the offset. See Output.")

    def show_details(self,*_):
        if not hasattr(self,'advanced'):
            return
        show=self.advanced.isChecked()
        self.advanced.setText('Back to offset' if show else 'Advanced…')
        self.plane_details.setVisible(show)
        self.info.setVisible(not show)
        if not self.active:
            self.plane_details.setText('Select a face to inspect its plane.')
            return
        f=self.active
        n=normal(f.plane)
        self.info.setText(f'Face {f.index+1}  ·  Normal {n}')
        position=f'Plane d     {f.plane.d:g}'
        for i,axis in enumerate('XYZ'):
            if abs(n[i])==1:
                position=f'Position {axis}     {-f.plane.d/n[i]:g} u'
        self.plane_details.setText(f'PLANE DETAILS  ·  READ ONLY\n\nNormal     {n}\n{position}\n'
                                   f'Grid     {self.w.grid.value:g} u\nMaterial     {f.surface.material}')
        self.plane_details.setToolTip(self.info.toolTip())

    def preview(self,*_):
        if not hasattr(self,'status') or self.busy:return
        self.show_details()
        self.ctrl.present_xyz()
        self.pending=None
        self.accept_button.setEnabled(False)
        copy=bool(self.source)
        self.anchor.setText("Choose a different source" if copy else "Use face as copy source")
        self.anchor.setEnabled(copy or (self.active is not None and
            not self.active.selection.source.read()['reference']))
        if copy:
            self.anchor.setText(f"Source face {self.source.index+1} {normal(self.source.plane)} | Change source")
        self.form.setRowVisible(self.mode,not copy)
        for widget in (self.axis,self.degrees,self.fields[1]):
            self.form.setRowVisible(widget,copy)
        grid=self.w.grid.value
        for field in self.fields:field.setSingleStep(grid)
        self.status.setText(f"Grid {grid} • "+("Select a support on another brush." if copy else "Select a face."))
        if not self.active:return
        try:
            p=self.w.document.project
            face=self.active
            if resolve(p,self.component)!=face:
                raise ValueError("Document changed. Select the face again.")
            n=normal(face.plane)
            j=cardinal(n)
            if copy:
                axes="XYZ".replace("XYZ"[j],"")
                for field,axis in zip(self.fields,axes):
                    self.form.labelForField(field).setText(f"Offset {axis}")
                request=dict(axis=self.axis.currentText(),degrees=int(self.degrees.currentText()),
                             offset=tuple(f.value() for f in self.fields))
                target,delta=anchored(p,self.source,face,**request,grid=grid,reservations=self.ctrl.reservations())
                pivot=tuple(x+y for x,y in zip(self.source.center,delta))
                source=self.source.selection
            else:
                if face.selection.source.read()['reference']:
                    raise ValueError("Reference only. Open Dimensions & Position to extract a temporary copy.")
                if face.selection.source.read()['records'][0]['owner']:
                    raise ValueError("Protected built face. Use Wall Shaping or Floor & Ceiling. You can select it as support.")
                absolute=self.mode.currentIndex()
                position=-face.plane.d/n[j]
                self.form.labelForField(self.fields[0]).setText(
                    f"Target {'XYZ'[j]} (now {position:g})" if absolute else "Offset (+ outward)")
                value=self.fields[0].value()
                request=dict(face=face,offset=(value-position)*n[j] if absolute else value)
                source=face.selection
                target=displaced(source,**request)
                validate_edit(p,source,target,grid,self.ctrl.reservations())
                pivot=face.center
            self.ctrl.present_xyz(source,target,pivot)
            self.pending=(self.component,face,self.source,request,grid)
            self.accept_button.setEnabled(True)
            self.status.setText(f"Grid {grid} • Preview ready. Dashed magenta shows the result. Adjust or Accept.")
        except (ValueError,RuntimeError,KeyError) as exc:
            self.error(exc)

    def commit(self):
        if not self.pending:return
        self.busy=True
        try:
            original = self.source
            self.ctrl.accept_face(*self.pending)
            self.w.statusBar().showMessage("Geometry confirmed. Undo is available.",5000)
            if original and self.w.construction.repeat.isChecked():
                self.source = None
                try:
                    fresh = resolve(self.w.document.project, self.source_ref)
                    if fresh.selection.pieces == original.selection.pieces and fresh.selection.keys == original.selection.keys:
                        self.source = fresh
                except (ValueError, KeyError, IndexError):
                    pass
                self.busy = False
                self.reset_face()
                return
            self.accept()
        except (ValueError,RuntimeError,KeyError) as exc:
            self.ctrl.present_xyz()
            self.pending=None
            self.accept_button.setEnabled(False)
            self.error(exc)
        finally:
            self.busy=False
