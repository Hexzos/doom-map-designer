"""Single-history-entry physical generation and selective rebuild commands."""

from copy import deepcopy
from PySide6.QtGui import QUndoCommand

from dmd.project.physical_commit import PhysicalCommitService
from dmd.project.performance import performance_stage


class GeneratePhysicalGeometryCommand(QUndoCommand):
    @classmethod
    def from_prepared(cls,project,proposal,after,result,on_change=None):
        """A transaction prepared by PhysicalCommit inside DocumentController.push_prepared."""
        if proposal is None:
            # Physical-only edits have no semantic generation proposal.
            command=cls.__new__(cls)
            QUndoCommand.__init__(command,"Edit architectural network")
            command.project=project
            command.before=deepcopy(project)
            command.on_change=on_change or (lambda:None)
            command.proposal=None
        else:command=cls(project,proposal,on_change,"Accept Generated Geometry")
        command.after=deepcopy(after);command.result=result
        command._initial_state=deepcopy(command.after.__dict__)
        return command
    def __init__(self,project,proposal,on_change=None,text=None):
        if not proposal.can_commit:raise ValueError("PHYSICAL_COMMIT_BLOCKED")
        super().__init__(text or f"Generate Brush Geometry — {len(proposal.units)} Objects");self.project=project;self.proposal=proposal;self.on_change=on_change or (lambda:None)
        with performance_stage("commit_snapshot",input_count=len(proposal.units)):self.before=deepcopy(project)
        self.after=None;self.result=None
    def redo(self):
        if getattr(self,"_initial_state",None) is not None:
            # The initial installation cannot fail while allocating a snapshot
            # inside QUndoStack.push: all copying happened before it was called.
            self.project.__dict__=self._initial_state
            self._initial_state=None
        elif self.after is None:
            self.result=PhysicalCommitService().commit(self.project,self.proposal)
            with performance_stage("commit_snapshot",input_count=len(self.proposal.units)):self.after=deepcopy(self.project)
        else:self._restore(self.after)
        with performance_stage("ui_refresh"):self.on_change()
    def undo(self):self._restore(self.before);self.on_change()
    def _restore(self,value):
        state=deepcopy(value.__dict__)
        self.project.__dict__=state


class RebuildPhysicalScopeCommand(GeneratePhysicalGeometryCommand):
    def __init__(self,project,proposal,on_change=None):super().__init__(project,proposal,on_change,f"Rebuild {proposal.scope.value.title()} — {len(proposal.units)} Objects")
