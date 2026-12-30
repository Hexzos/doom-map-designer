"""Wall tool binding. Candidate keys are existing group and Brush IDs."""
from PySide6.QtCore import QObject, QEvent, Qt, QTimer
from dmd.project.structural_replacement import structural_target, is_wall_role


def candidates(project):
    for group in project.physical_world.objects:
        for number, (bid,role) in enumerate(zip(group.properties.get('brush_ids',()),
                                                 group.properties.get('brush_roles',())),1):
            if not is_wall_role(role):
                continue
            key = group.id, bid
            try:
                structural_target(project,key)
                owner = project.semantic_world.get(group.semantic_object_id)
            except (KeyError, ValueError):
                continue
            yield key, f"{owner.name} / {role} / Component {number}"


class WallContext(QObject):
    def __init__(self, dialog):
        super().__init__(dialog)
        self.closed = False
        self.dialog = dialog
        dialog.context = self
        self.view = dialog.window.workspace.views['3D']
        self.view.installEventFilter(self)
        self.timer = QTimer(self, singleShot=True, interval=220)
        self.timer.timeout.connect(dialog.preview)
        self.entries = {}
        self.busy = False
        combo = dialog.components
        combo.clear()
        combo.setPlaceholderText("Pick a wall in 3D or choose its owner and component")
        for key,label in candidates(dialog.window.document.project):
            self.entries[key] = combo.count()
            combo.addItem(label,key)
        combo.setCurrentIndex(-1)
        dialog.preview_button.setEnabled(False)
        combo.currentIndexChanged.connect(self.choose)
        for field in dialog.fields.values():
            field.valueChanged.connect(self.changed)
        dialog.window.selection.changed.connect(self.selection)
        dialog.window.grid.changed.connect(self.grid_changed)
        dialog.window.document.project_changed.connect(dialog.reject)
        dialog.window.document.content_changed.connect(self.stop)
        dialog.finished.connect(self.finish)
        dialog.status.setText("Select one wall. Amber marks the original, magenta the inward change. Esc cancels.")
        if not self.entries:
            dialog.status.setText("No eligible walls. Build a Room or Corridor first. Locked or edited groups are protected.")
        self.selection()

    def stop(self,*_):
        self.timer.stop()

    def finish(self,*_):
        if self.closed:
            return
        self.closed = True
        w = self.dialog.window
        w.document.project_changed.disconnect(self.dialog.reject)
        w.selection.changed.disconnect(self.selection)
        w.grid.changed.disconnect(self.grid_changed)
        w.document.content_changed.disconnect(self.stop)
        self.stop()
        self.busy=True
        self.view.removeEventFilter(self)
        self.view.wall_hover=None
        self.view.update()

    def grid_changed(self,*_):
        self.stop()
        for field in self.dialog.fields.values():
            field.setSingleStep(self.dialog.window.grid.value)
        self.dialog.status.setText("Grid changed. Check dimensions and preview again.")

    def selection(self,*_):
        if self.busy:
            return
        self.stop()
        selected = tuple(self.dialog.window.selection.selected_ids)
        matches = [i for (_,bid),i in self.entries.items() if selected == (bid,)]
        index = matches[0] if len(matches)==1 else -1
        if index >= 0 and index == self.dialog.components.currentIndex():
            self.choose(index)
        else:
            self.dialog.components.setCurrentIndex(index)
        if not matches and selected and self.entries:
            self.dialog.status.setText("Pick an individual built wall in 3D or choose its owner in the list.")

    def changed(self,*_):
        if not self.busy:
            self.initialized = self.user_values = True
        if not self.busy and self.dialog.components.currentIndex() >= 0:
            self.dialog.status.setText("Updating preview...")
            self.timer.start()

    def choose(self,index):
        self.stop()
        d = self.dialog
        d.preview_button.setEnabled(index >= 0)
        if index < 0:
            return
        self.busy = True
        try:
            if not getattr(self,'initialized',False):
                step = d.window.grid.value
                for field in d.fields.values():
                    field.setValue(max(step,round(field.value()/step)*step))
                self.initialized = True
            d.preview()
            if not d.resize_wall and not getattr(self,'user_values',False) and not d.accept_button.isEnabled():
                step=d.window.grid.value
                for offset in (step, 0, 2*step):
                    for name,field in d.fields.items():
                        field.setValue(offset if name.startswith('offset') else step)
                    d.preview()
                    if d.accept_button.isEnabled():
                        break
        finally:
            self.busy = False

    def eventFilter(self,obj,event):
        if not self.dialog.isVisible():
            return False
        if event.type() in (QEvent.Type.MouseMove,QEvent.Type.Leave):
            hit=self.view._exact_hit(event.position()) if event.type()==QEvent.Type.MouseMove else None
            key=(hit[2],hit[3].brush_id) if hit and hit[3] else None
            hover=(key,self.dialog.components.itemText(self.entries[key])) if key in self.entries else None
            if hover!=getattr(self.view,'wall_hover',None):
                self.view.wall_hover=hover
                self.view.update()
        if event.type()==QEvent.Type.KeyPress and event.key()==Qt.Key.Key_Escape:
            self.dialog.reject()
            return True
        if event.type()==QEvent.Type.MouseButtonPress and event.button()==Qt.MouseButton.LeftButton:
            self.stop()
            self.dialog.invalidate()
            self.view.repaint()
            point = event.position()
            key = None
            if self.view.view_mode.value in ("Perspective","Free","Top"):
                from dmd.project.placement_context import eligible_surface
                try:
                    hits = self.view._ordered_hits(point,self.view._camera_ray(point),placement=True)
                    group,_,_,_,ref = eligible_surface(self.view.project,hits,"WALL",None,False)
                    key = group.id,ref.brush_id
                except (ValueError,KeyError,IndexError):
                    pass
            else:
                hit = self.view._exact_hit(point,unique=True)
                key = (hit[2],hit[3].brush_id) if hit and hit[3] else None
            index = self.entries.get(key,-1)
            combo = self.dialog.components
            if index == combo.currentIndex():
                self.choose(index)
            else:
                combo.setCurrentIndex(index)
            if index < 0:
                self.dialog.status.setText("Not an eligible wall. Choose a wall by owner in the list.")
            return True
        return False
