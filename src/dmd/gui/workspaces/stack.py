from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox,QLabel,QPushButton,QStackedWidget,QVBoxLayout,QWidget

from dmd.gui.viewports import Graphics2DViewport,OpenGLViewport,Physical2DViewport
from dmd.gui.selection.visibility import VisibilityLockService

WORKSPACES=("SVG","ASSEMBLY","BRUSH","3D")


class WorkspaceStack(QWidget):
    changed=Signal(str)
    def __init__(self,grid,selection,document=None,parent=None,visibility=None):
        super().__init__(parent);self.visibility=visibility or VisibilityLockService();self.stack=QStackedWidget();self.views={
            "SVG":Graphics2DViewport(grid,selection),"ASSEMBLY":OpenGLViewport(selection,assembly=True),
            "BRUSH":Physical2DViewport(grid,selection,self.visibility),"3D":OpenGLViewport(selection)}
        for name in WORKSPACES:
            container=QWidget();layout=QVBoxLayout(container);layout.setContentsMargins(0,0,0,0);label=QLabel(f"{name} WORKSPACE");label.setObjectName("workspaceTitle");layout.addWidget(label)
            if name=="ASSEMBLY":
                self.assembly_mode=QComboBox();self.assembly_mode.addItems(("Semantic Preview","Brush Proposal"));layout.addWidget(self.assembly_mode);self.assembly_status=QLabel("Derived preview · no automatic physical commit");layout.addWidget(self.assembly_status);self.commit_button=QPushButton("Generate Brush Geometry");self.commit_button.setEnabled(False);layout.addWidget(self.commit_button);self.assembly_mode.currentTextChanged.connect(self._mode_changed)
            if name=="BRUSH":
                self.brush_view=QComboBox();self.brush_view.addItems(("TOP","FRONT","SIDE","PERSPECTIVE"));layout.addWidget(self.brush_view);self.brush_mode=QComboBox();self.brush_mode.addItems(("OBJECT","FACE","EDGE","VERTEX"));layout.addWidget(self.brush_mode);self.brush_view.currentTextChanged.connect(self.views["BRUSH"].set_view_mode);self.brush_mode.currentTextChanged.connect(self.views["BRUSH"].set_edit_mode)
            layout.addWidget(self.views[name],1);self.stack.addWidget(container)
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.addWidget(self.stack)
        self.views["SVG"].set_document(document)
        self.views["BRUSH"].set_document(document)
    @property
    def current(self):return WORKSPACES[self.stack.currentIndex()]
    def set_workspace(self,name):
        if name not in WORKSPACES:raise ValueError(name)
        self.stack.setCurrentIndex(WORKSPACES.index(name));self.changed.emit(name)
    def set_project(self,project):
        for view in self.views.values():view.set_project(project)
        scene=self.views["ASSEMBLY"].preview_scene
        if scene:self.assembly_status.setText(f"Derived preview · {len(scene.deck_ids)} Decks · {scene.ready_count} Ready · {scene.blocked_count} Blocked · Physical World unchanged")
        if hasattr(self,"commit_button"):self.commit_button.setEnabled(False);self.views["ASSEMBLY"].set_brush_proposal(None)
    def _mode_changed(self,text):
        proposal=text=="Brush Proposal";self.views["ASSEMBLY"].proposal_mode=proposal
        if not proposal:self.views["ASSEMBLY"].set_brush_proposal(None)
        self.views["ASSEMBLY"].update()
    def set_brush_proposal(self,proposal):
        self.views["ASSEMBLY"].set_brush_proposal(proposal);self.commit_button.setEnabled(bool(proposal and proposal.can_commit))
        if proposal:self.assembly_status.setText(f"Brush Proposal · {proposal.proposed_brush_count} brushes · {len(proposal.units)} units · {len(proposal.preserved_physical_ids)} preserved · {len(proposal.conflicts)} conflicts · Physical World unchanged")
