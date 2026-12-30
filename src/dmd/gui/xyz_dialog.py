"""Contextual XYZ editor and non-destructive reference inspection."""
from PySide6.QtCore import QTimer
from dmd.gui.viewports.spatial_navigation import SpatialView
from PySide6.QtWidgets import (QDialog, QLabel, QComboBox, QDoubleSpinBox,
                               QFormLayout, QHBoxLayout, QVBoxLayout, QPushButton)
from dmd.project.xyz import extract, grid_check, validate_edit, revision


def fmt(values):
    return ', '.join(f'{v:.8g}' for v in values)


def grid_message(selection,step):
    state,delta = grid_check(selection.vertices,step)
    if state=='GRID_ALIGNED':
        return 'Already on grid.'
    if state=='TRANSLATION_COMPATIBLE':
        return 'One shared move can align it. Add XYZ ('+fmt(delta)+').'
    if state=='DIMENSIONALLY_INCOMPATIBLE':
        return 'Moving alone cannot align these dimensions or gaps. Choose another size or subset.'
    return 'Grid compatibility could not be checked.'


class XYZDialog(QDialog):
    def __init__(self,window):
        super().__init__(window)
        self.w = window
        self.ctrl = window.generation
        self.view = window.workspace.views['3D']
        camera = self.view.navigation.states[SpatialView.PERSPECTIVE]
        self.camera = (camera.target,camera.position,camera.distance)
        self.ref = bool(window.document.project.physical_world.extensions.get('dmd.brush-replica'))
        self.setWindowTitle('Extract reference copy' if self.ref else 'Dimensions & Position')
        self.resize(510,420)
        layout = QVBoxLayout(self)
        def label(text):
            widget = QLabel(text)
            widget.setWordWrap(True)
            layout.addWidget(widget)
            return widget
        label('Reference only. Normalize moves the pivot to zero on a temporary copy. No installation or source edits.'
              if self.ref else 'Select independent manual brushes in 3D. Amber is original, magenta is proposed. Esc cancels.')
        self.info = label('')
        form = QFormLayout()
        layout.addLayout(form)
        def choice(title,names,tip):
            field = QComboBox()
            field.addItems(names)
            field.setToolTip(tip)
            field.setAccessibleName(title)
            form.addRow(title,field)
            return field
        self.mode = choice('Operation',['Normalize copy','Relative move','Rotate'] if self.ref else
                           ['Relative move','Absolute position','Resize','Rotate'],
                           'Move by a distance, position the pivot, or rotate the selection rigidly.')
        self.anchor = choice('Pivot / fixed anchor',['Center','Minimum','Maximum'],
                             'A shared point on the original world bounds. Resize keeps this point fixed.')
        self.axis = choice('World axis',list('XYZ'),'Rotate around this axis through the pivot.')
        self.angle = choice('Degrees',['90','180','270'],'Positive right-handed rotation.')
        self.fields = []
        for axis in 'XYZ':
            field = QDoubleSpinBox()
            field.setDecimals(8)
            field.setRange(-10000000,10000000)
            field.setKeyboardTracking(False)
            form.addRow(axis,field)
            self.fields.append(field)
            field.valueChanged.connect(self.invalidate)
        self.form = form
        self.status = label('')
        self.status.setAccessibleName('Preview status')
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.accept_button = QPushButton('Accept')
        self.accept_button.setVisible(not self.ref)
        for button,slot in ((QPushButton('Preview'),self.preview),(self.accept_button,self.commit),
                            (QPushButton('Close copy' if self.ref else 'Cancel'),self.reject)):
            buttons.addWidget(button)
            button.clicked.connect(slot)
            button.setAutoDefault(False)
        self.timer = QTimer(self,singleShot=True,interval=220)
        self.timer.timeout.connect(self.preview)
        self.mode.currentIndexChanged.connect(self.configure)
        self.anchor.currentIndexChanged.connect(self.anchor_changed)
        self.axis.currentIndexChanged.connect(self.invalidate)
        self.angle.currentIndexChanged.connect(self.invalidate)
        self.connections = [(window.selection.changed,self.select),(window.grid.changed,self.grid_change),
                            (window.document.content_changed,self.select),(window.document.project_changed,self.reject)]
        for signal,slot in self.connections:
            signal.connect(slot)
        self.finished.connect(self.detach)
        self.closed = self.busy = False
        self.select()

    def clear(self):
        self.timer.stop()
        self.accept_button.setEnabled(False)
        self.pending = None
        self.ctrl.present_xyz()

    def detach(self,*_):
        if self.closed:
            return
        self.closed = True
        if self.ref:
            camera = self.view.navigation.states[SpatialView.PERSPECTIVE]
            camera.target,camera.position,camera.distance = self.camera
            self.view.update()
        self.clear()
        for signal,slot in self.connections:
            signal.disconnect(slot)

    def grid_change(self,*_):
        if self.closed:
            return
        self.clear()
        for field in self.fields:
            field.setSingleStep(self.w.grid.value)
        if not self.source:return
        self.status.setText(f'Grid changed to {self.w.grid.value}. Check values and preview again.')
        self.info.setText(self.info.text().split('Grid ')[0]+f'Grid {self.w.grid.value}\n'+
                          self.info.text().partition('\n')[2])

    def select(self,*_):
        if self.busy or self.closed:
            return
        self.clear()
        self.source = None
        self.info.clear()
        self.mode.setEnabled(False)
        self.anchor.setEnabled(False)
        for field in (self.axis,self.angle,*self.fields):
            self.form.setRowVisible(field,False)
        try:
            self.source = extract(self.w.document.project,self.w.selection.selected_ids)
            self.mode.setEnabled(True)
            self.anchor.setEnabled(True)
            self.configure()
        except ValueError as exc:
            self.error(exc)

    def anchor_changed(self,*_):
        if self.source:
            values=[f.value() for f in self.fields]
            self.configure()
            if self.mode.currentText() != 'Absolute position':
                for field,value in zip(self.fields,values):
                    field.setValue(value)

    def configure(self,*_):
        if not self.source:
            return
        mode = self.mode.currentText()
        pivot = self.source.pivot(self.anchor.currentText())
        step = self.w.grid.value
        self.info.setText(f'{len(self.source.keys)} selected • Doom units • Grid {step}\n'
            f'World bounds (min → max) {fmt(self.source.bounds[:3])} → {fmt(self.source.bounds[3:])}\n'
            f'World XYZ size {fmt(self.source.size)} (envelope, not local axes)\nPivot XYZ {fmt(pivot)}')
        self.form.setRowVisible(self.axis,mode in ('Rotate','Normalize copy'))
        self.form.setRowVisible(self.angle,mode in ('Rotate','Normalize copy'))
        if mode=='Rotate' and self.angle.currentText()=='0':
            self.angle.setCurrentText('90')
        if mode=='Normalize copy' and self.angle.findText('0')<0:
            self.angle.insertItem(0,'0')
            self.angle.setCurrentIndex(0)
        initial = {'Resize':self.source.size,'Absolute position':pivot}.get(mode,(0,0,0))
        prefix = {'Resize':'Target size','Absolute position':'Target pivot'}.get(mode,'Move by')
        for i,field in enumerate(self.fields):
            self.form.setRowVisible(field,mode!='Rotate')
            if mode=='Normalize copy':
                prefix='Local pivot'
            title = prefix+' '+'XYZ'[i]
            self.form.labelForField(field).setText(title)
            field.setAccessibleName(title)
            field.blockSignals(True)
            field.setSingleStep(step)
            field.setValue(initial[i])
            field.blockSignals(False)
        self.invalidate()

    def invalidate(self,*_):
        if self.closed or not self.source:
            return
        self.clear()
        self.status.setText('Checking preview…')
        self.timer.start()

    def error(self,exc):
        self.clear()
        detail=str(exc)
        self.w.output_panel.write('Geometry editing: '+detail)
        if detail.startswith('Vertices miss') and self.source:
            detail += ' ' + self.grid_feedback
        self.status.setText(detail if ' ' in detail and '_' not in detail else
                            'Cannot validate this shape. Check locks, dimensions and selection.')

    def preview(self):
        if self.closed or not self.source:
            return
        self.clear()
        try:
            p = self.w.document.project
            if revision(p)!=self.source.version:
                raise ValueError('Document changed. Select the brushes again.')
            pivot = self.source.pivot(self.anchor.currentText())
            mode = self.mode.currentText()
            values = tuple(f.value() for f in self.fields)
            request = dict(pivot=pivot)
            if mode=='Resize':
                request.update(size=values)
            elif mode=='Relative move':
                request.update(delta=values)
            elif mode in ('Absolute position','Normalize copy'):
                request.update(delta=tuple(x-y for x,y in zip(values,pivot)))
            if mode in ('Normalize copy','Rotate'):
                request.update(axis=self.axis.currentText(),degrees=int(self.angle.currentText()))
            target = self.source.transform(**request)
            step = self.w.grid.value
            dest = tuple(x+y for x,y in zip(pivot,request.get('delta',(0,0,0))))
            self.grid_feedback = grid_message(target,step)
            if not self.ref:
                validate_edit(p,self.source,target,step,self.ctrl.reservations())
                self.pending = (self.source,request,step)
                self.accept_button.setEnabled(True)
            self.ctrl.present_xyz(self.source,target,dest)
            if self.ref:
                view = self.w.workspace.views['3D']
                view._frame_perspective(target.bounds)
                view.navigation.dolly_perspective(1.4)
                view.update()
            self.status.setText(f'Preview size {fmt(target.size)} • Pivot {fmt(dest)}\n'
                                +grid_message(target,step)+(' Copy only.' if self.ref else ' Adjust or Accept.'))
        except (ValueError,KeyError,TypeError,RuntimeError) as exc:
            self.error(exc)

    def commit(self):
        if not self.pending or self.ref:
            return
        try:
            self.busy=True
            self.ctrl.accept_xyz(*self.pending)
            self.w.output_panel.write('Manual geometry updated. Undo is available.')
            super().accept()
        except (ValueError,KeyError,TypeError,RuntimeError) as exc:
            self.error(exc)
        finally:
            self.busy=False
