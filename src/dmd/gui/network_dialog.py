"""Local native network tools embedded in the construction inspector."""
from pathlib import Path
from PySide6.QtWidgets import QComboBox,QLineEdit,QPushButton,QFormLayout,QFileDialog
from .attach_dialog import AttachDialog,WorkingPlane,PROFILES
from .commands.network import Network,prefab,dock,instantiate,disconnect,replace_passage


class NetworkDialog(AttachDialog):
    def __init__(self,w):
        super().__init__(w,False)
        self.setWindowTitle('Networks & prefabs')
        self.layout().itemAt(0).widget().setText('Click a room or passage. Save copies the connected set. Place on the grid, then Attach via Existing room.')
        form=self.findChild(QFormLayout)
        for row in range(form.rowCount()):form.setRowVisible(row,False)
        self.operation=QComboBox()
        self.operation.addItems(['Inspect / save','Place prefab','Replace section','Disconnect','Attach prefab'])
        form.addRow('Operation',self.operation)
        self.name=QLineEdit('Assembly')
        self.category=QComboBox()
        self.category.addItems(['Rooms','Corridors','Connectors','Stairs & ramps','Assemblies','Custom'])
        self.library=QPushButton('Open local prefab')
        self.save=QPushButton('Save as prefab')
        self.section=QComboBox()
        self.section.addItems([f'{name} {x} x {z}' for name,(x,z) in PROFILES.items()])
        self.side_choice=QComboBox()
        self.side_choice.addItems(['+X','-X','+Y','-Y'])
        form.addRow('Source wall',self.side_choice)
        self.side_choice.currentIndexChanged.connect(self.schedule)
        self.deck=QComboBox()
        for d in w.document.project.decks:self.deck.addItem(d.name,d.id)
        self.text=None
        form.addRow('Name',self.name)
        form.addRow('Category',self.category)
        form.addRow(self.save)
        form.addRow(self.library)
        form.addRow('Deck',self.deck)
        form.addRow('Passage',self.section)
        self.operation.currentIndexChanged.connect(self.mode)
        self.section.currentIndexChanged.connect(self.schedule)
        self.deck.currentIndexChanged.connect(self.schedule)
        self.save.clicked.connect(self.write)
        self.library.clicked.connect(self.read)
        self.mode()

    def mode(self):
        i=self.operation.currentIndex()
        form=self.findChild(QFormLayout)
        for k,fields in enumerate(((self.save,self.name,self.category),(self.turn,self.library,self.deck),(self.section,))):
            for field in fields:form.setRowVisible(field,i==k)
        for field in [self.handles.caption,*self.handles.fields]:
            form.setRowVisible(field,i==1)
        form.setRowVisible(self.side_choice,i==4)
        if i==4:
            form.setRowVisible(self.library,True)
            form.setRowVisible(self.turn,True)
        self.schedule()

    def start(self):
        ids=self.w.selection.selected_ids
        if len(ids)==1:self.owner=next(iter(ids))
        super().start()

    def write(self):
        try:
            data=prefab(self.w.document.project,self.owner,self.name.text(),self.category.currentText())
            path,_=QFileDialog.getSaveFileName(self,'Save connected set','assembly.prefab.dmd','Prefab (*.prefab.dmd)')
            if path:
                with Path(path).open('x',encoding='utf8') as out:out.write(data)
                self.status.setText('Saved an independent copy.')
        except (ValueError,OSError) as exc:self.status.setText(str(exc))

    def read(self):
        path,_=QFileDialog.getOpenFileName(self,'Local prefab','','Prefab (*.dmd)')
        if path:
            self.reset()
            self.text=None
            try:self.text=Path(path).read_text(encoding='utf8')
            except OSError as exc:self.status.setText(str(exc));return
            self.preview()

    def pick(self,point):
        if self.operation.currentIndex()==1:return super().pick(point)
        hit=self.v._exact_hit(point,unique=True)
        self.owner=hit[2] if hit else None
        self.preview()

    def calculate(self,p):
        self.detail=''
        i=self.operation.currentIndex()
        grid=self.w.grid.value
        reservations=self.w.generation.reservations() if hasattr(self.w,'generation') else None
        if i in (1,4):
            if not self.text:raise ValueError('Open a local prefab and click a free grid position.')
            try:
                if i==4:return dock(p,self.text,grid,self.owner,self.side_choice.currentText(),self.turn.currentIndex(),128,reservations)
                return instantiate(p,self.text,grid,self.origin,self.turn.currentIndex(),self.deck.currentData() or 'default',reservations)
            except (KeyError,TypeError,IndexError,AttributeError) as exc:raise ValueError('Invalid prefab data.') from exc
        graph=Network(p)
        if self.owner not in graph.nodes:raise ValueError('Click a room or connection.')
        if i==0:
            c=graph.component(self.owner)
            self.component.setText(graph.nodes[self.owner].name)
            raise ValueError(f'{len(c)} groups | {len(graph.adj[self.owner])} neighbours | {len(c & graph.branches)} branches | {sum(a in c for a,b in graph.cycles)} cycles. '+ ' '.join(graph.errors[:2]))
        if self.owner not in graph.links:raise ValueError('Click the passage itself.')
        if i==2:return replace_passage(p,self.owner,grid,list(PROFILES.values())[self.section.currentIndex()],reservations)
        return disconnect(p,self.owner,grid)
