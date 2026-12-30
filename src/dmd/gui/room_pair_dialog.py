from PySide6.QtWidgets import QDialog,QPushButton,QLabel,QSpinBox,QVBoxLayout
from .commands.room_pair import RoomPairCommand
from dmd.project.xyz import revision


class RoomPairDialog(QDialog):
    def __init__(self,w,operation):
        super().__init__(w)
        self.w=w
        self.operation=operation
        self.token=None
        self.setWindowTitle("Align Rooms" if operation=="Joint" else "Connect Rooms")
        layout=QVBoxLayout(self)
        layout.addWidget(QLabel("Select two rooms or, for Connect, Shift+click two facing walls in Face mode. Amber shows original geometry. Magenta shows the result. Physical edit only. Use another free wall to extend the layout."))
        self.offset=QSpinBox()
        self.offset.setRange(-256,256)
        self.offset.setToolTip('0 finds the nearest clear passage. Other values are exact grid steps from the centre.')
        if operation=="Connect":
            layout.addWidget(QLabel("Slide passage (0 = Auto, other values in grid steps)"))
            layout.addWidget(self.offset)
            self.offset.valueChanged.connect(self.preview)
        else:
            self.offset.hide()
        self.status=QLabel()
        layout.addWidget(self.status)
        for label,slot in [('Preview',self.preview),('Accept',self.commit),('Cancel',self.reject)]:
            b=QPushButton(label)
            b.clicked.connect(slot)
            layout.addWidget(b)
            if label=='Accept':self.accept_button=b
        for signal in (w.selection.changed,w.selection.component_changed,w.grid.changed,w.document.content_changed):
            signal.connect(self.invalidate)

    def invalidate(self,*_):
        if self.token is not None:
            self.w.construction.view.set_generation_preview(None)
            self.status.setText("Selection, grid or project changed. Preview again.")
        self.token=None
        self.accept_button.setEnabled(False)

    def stamp(self):
        return (revision(self.w.document.project),self.w.selection.selected_ids,
                self.w.grid.value,self.offset.value(),self.faces())

    def faces(self):
        if self.w.construction.view.selection_mode=="FACE" and self.operation=="Connect":
            return self.w.selection.selected_components
        return ()

    def prepare(self,p):
        if self.w.construction.view.selection_mode=="FACE" and self.operation=="Connect" and len(self.faces())!=2:
            raise ValueError("Click one wall, then Shift+click the facing wall in the other room.")
        return RoomPairCommand(p,self.w.selection.selected_ids,self.operation,self.w.grid.value,
                               None,(self.offset.value()*self.w.grid.value or None) if self.operation=="Connect" else 0,self.faces())

    def preview(self,*_):
        self.invalidate()
        try:
            command=self.prepare(self.w.document.project)
            frame=command.frame()
            self.token=self.stamp(),frame
            self.w.construction.view.set_generation_preview(frame)
            self.status.setText(command.description)
            self.accept_button.setEnabled(True)
        except (ValueError,KeyError,TypeError,IndexError) as exc:
            self.status.setText(str(exc))

    def commit(self):
        if self.token is None:return
        stamp,frame=self.token
        def prepare(p):
            if stamp!=self.stamp():
                raise ValueError("The project changed. Preview again.")
            cmd=self.prepare(p)
            if cmd.frame()!=frame:
                raise ValueError("The geometry changed. Preview again.")
            return cmd
        try:
            cmd=self.w.document.push_prepared(prepare)
        except (ValueError,KeyError,TypeError,IndexError) as exc:
            self.invalidate()
            self.status.setText(str(exc))
            return
        self.invalidate()
        self.w.selection.clear_component()
        self.w.selection.set_selection(cmd.group_ids)
        self.accept()

    def reject(self):
        self.invalidate()
        super().reject()
