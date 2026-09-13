"""Single-history-entry physical generation and selective rebuild commands."""

from copy import deepcopy
from PySide6.QtGui import QUndoCommand

from dmd.project.physical_commit import PhysicalCommitService
from dmd.project.performance import performance_stage


class GeneratePhysicalGeometryCommand(QUndoCommand):
    def __init__(self,project,proposal,on_change=None,text=None):
        if not proposal.can_commit:raise ValueError("PHYSICAL_COMMIT_BLOCKED")
        super().__init__(text or f"Generate Brush Geometry — {len(proposal.units)} Objects");self.project=project;self.proposal=proposal;self.on_change=on_change or (lambda:None)
        with performance_stage("commit_snapshot",input_count=len(proposal.units)):self.before=deepcopy(project)
        self.after=None;self.result=None
    def redo(self):
        if self.after is None:
            self.result=PhysicalCommitService().commit(self.project,self.proposal)
            with performance_stage("commit_snapshot",input_count=len(self.proposal.units)):self.after=deepcopy(self.project)
        else:self._restore(self.after)
        with performance_stage("ui_refresh"):self.on_change()
    def undo(self):self._restore(self.before);self.on_change()
    def _restore(self,value):self.project.__dict__.clear();self.project.__dict__.update(deepcopy(value.__dict__))


class RebuildPhysicalScopeCommand(GeneratePhysicalGeometryCommand):
    def __init__(self,project,proposal,on_change=None):super().__init__(project,proposal,on_change,f"Rebuild {proposal.scope.value.title()} — {len(proposal.units)} Objects")
