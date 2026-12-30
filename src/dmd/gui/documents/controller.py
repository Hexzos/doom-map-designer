from pathlib import Path
from tempfile import gettempdir
import copy

from PySide6.QtCore import QObject,QTimer,Signal,QThread
from PySide6.QtGui import QUndoStack

from dmd.persistence import DmdProjectStore
from dmd.project import DMDProject


class DocumentController(QObject):
    project_changed=Signal(object)
    content_changed=Signal()
    title_changed=Signal(str)
    output=Signal(str)
    recovery_found=Signal(str)

    def __init__(self,preferences,store=None,parent=None):
        super().__init__(parent);self.preferences=preferences;self.store=store or DmdProjectStore();self.project=None;self.undo_stack=QUndoStack(self);self.undo_stack.cleanChanged.connect(self._emit_title);self.undo_stack.indexChanged.connect(self._stack_index_changed)
        self.autosave_timer=QTimer(self);self.autosave_timer.setInterval(max(10,self.preferences.autosave_interval())*1000);self.autosave_timer.timeout.connect(self.autosave);self.autosave_timer.start()

    @property
    def dirty(self):return not self.undo_stack.isClean()
    @property
    def path(self):return None if self.project is None else self.project.document_path
    def new_project(self,name="Untitled Project"):
        self.replace_project(self.store.new_project(name));self.output.emit("New project created");return self.project
    def open(self,path,recover=False):
        primary=Path(path);recovery=self.recovery_path(primary)
        if recovery.exists() and recovery.stat().st_mtime>primary.stat().st_mtime and not recover:
            self.recovery_found.emit(str(primary));return None
        project=self.store.open(recovery if recover else primary)
        if recover:project.document_path=str(primary)
        self.replace_project(project);self.preferences.add_recent_project(primary);self.output.emit(f"Project opened: {primary}");return project
    def open_original(self,path):
        primary=Path(path);project=self.store.open(primary);self.replace_project(project);self.preferences.add_recent_project(primary);self.output.emit(f"Project opened: {primary}");return project
    def save(self):
        if self.project is None:raise ValueError("NO_ACTIVE_PROJECT")
        if not self.project.document_path:raise ValueError("SAVE_AS_REQUIRED")
        path=self.store.save(self.project);self.undo_stack.setClean();self.discard_recovery(path);self.preferences.add_recent_project(path);self.output.emit(f"Project saved: {path}");return path
    def save_as(self,path):
        if self.project is None:raise ValueError("NO_ACTIVE_PROJECT")
        result=self.store.save_as(self.project,path);self.undo_stack.setClean();self.discard_recovery(result);self.preferences.add_recent_project(result);self.output.emit(f"Project saved as: {result}");return result
    def push(self,command):return self.push_prepared(lambda _project:command)
    def push_prepared(self,prepare):
        """Prepare and push synchronously on the document's editing thread.

        The factory must not process events or emit editing callbacks. It may
        fail before touching either the live project or the Undo stack.
        """
        if QThread.currentThread()!=self.thread():raise RuntimeError("DOCUMENT_EDIT_REQUIRES_OWNER_THREAD")
        if getattr(self,"_preparing_edit",False):raise RuntimeError("REENTRANT_DOCUMENT_EDIT")
        self._preparing_edit=True
        try:
            command=prepare(self.project)
            if command is not None:self.undo_stack.push(command)
            return command
        finally:self._preparing_edit=False
    def begin_macro(self,text):self.undo_stack.beginMacro(text)
    def end_macro(self):self.undo_stack.endMacro()
    def autosave(self):
        if self.project is None or not self.dirty:return None
        path=self.recovery_path(self.project.document_path)
        snapshot=copy.deepcopy(self.project);self.store.save(snapshot,path);self.output.emit(f"Recovery saved: {path}");return path
    def recovery_path(self,path=None):
        if path:return Path(path).with_suffix(".autosave.dmd")
        if self.project and self.project.document_path:return Path(self.project.document_path).with_suffix(".autosave.dmd")
        project_id="untitled" if self.project is None else self.project.identity.id.replace(":","_")
        return Path(gettempdir())/"doom-map-designer"/f"{project_id}.autosave.dmd"
    def recover(self,path):return self.open(path,recover=True)
    def discard_recovery(self,path=None):self.recovery_path(path).unlink(missing_ok=True)
    def replace_project(self,project):
        """Single New/Open replacement boundary for all project-owned state."""
        self.project=project;self.undo_stack.clear();self.undo_stack.setClean();self.project_changed.emit(project);self._emit_title()
        return project
    _bind=replace_project
    def notify_content_changed(self):self.content_changed.emit()
    def _stack_index_changed(self,_index):self.content_changed.emit()
    def _emit_title(self,*_args):
        if self.project is None:title="Doom Map Designer"
        else:
            name=Path(self.project.document_path).name if self.project.document_path else self.project.identity.name
            title=f"{name}{' *' if self.dirty else ''} — Doom Map Designer"
        self.title_changed.emit(title)
