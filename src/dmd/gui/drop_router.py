"""Shared native-Qt routing for typed DMD authoring drops.

The router owns payload validation and dispatch only.  Handlers may update
transient/provisional viewport state, but persistent mutation remains behind
the existing DMD command/undo layer.
"""
from __future__ import annotations

from dataclasses import dataclass
import json

from PySide6.QtCore import QMimeData


MIME_SVG_PRIMITIVE="application/x-dmd-semantic-primitive"
MIME_SEMANTIC="application/x-dmd-semantic-type"
MIME_TECHNICAL="application/x-dmd-technical-entity"
MIME_SVG_CANDIDATE="application/x-dmd-svg-candidate"
MIME_MATERIAL="application/x-dmd-material"


@dataclass(frozen=True)
class DmdDropPayload:
    mime_type:str
    source_id:str
    kind:str
    data:dict

    def to_mime_data(self):
        mime=QMimeData();mime.setData(self.mime_type,json.dumps({"version":1,"source_id":self.source_id,"kind":self.kind,"data":self.data},separators=(",",":")).encode("utf-8"));return mime

    @classmethod
    def from_mime_data(cls,mime,mime_type):
        if not mime.hasFormat(mime_type):return None
        try:
            value=json.loads(bytes(mime.data(mime_type)).decode("utf-8"))
            if value.get("version")!=1 or not isinstance(value.get("source_id"),str) or not value["source_id"]:return None
            return cls(mime_type,value["source_id"],str(value.get("kind") or ""),dict(value.get("data") or {}))
        except (UnicodeError,ValueError,TypeError,KeyError):return None


@dataclass(frozen=True)
class DmdDropContext:
    viewport:object
    event:object
    phase:str


class TypedDropHandler:
    """Base for one typed payload/target policy."""
    mime_type=""
    def accepts(self,payload,context):return True
    def enter(self,payload,context):return True
    def move(self,payload,context):return True
    def leave(self,payload,context):return None
    def drop(self,payload,context):return False


class CallbackDropHandler(TypedDropHandler):
    def __init__(self,mime_type,*,accept,drop,enter=None,move=None,leave=None):
        self.mime_type=mime_type;self._accept=accept;self._drop=drop;self._enter=enter;self._move=move;self._leave=leave
    def accepts(self,payload,context):return bool(self._accept(payload,context))
    def enter(self,payload,context):return True if self._enter is None else self._enter(payload,context)
    def move(self,payload,context):return True if self._move is None else self._move(payload,context)
    def leave(self,payload,context):return None if self._leave is None else self._leave(payload,context)
    def drop(self,payload,context):return self._drop(payload,context)


class DmdDropRouter:
    """One routing implementation shared by all DMD viewport targets."""
    def __init__(self,viewport):self.viewport=viewport;self.handlers={};self.active=None
    def register(self,handler):self.handlers[handler.mime_type]=handler;return handler
    def recognizes(self,mime):return any(mime.hasFormat(value) for value in self.handlers)
    def _resolve(self,event,phase):
        for mime_type,handler in self.handlers.items():
            payload=DmdDropPayload.from_mime_data(event.mimeData(),mime_type)
            if payload:
                context=DmdDropContext(self.viewport,event,phase)
                return (handler,payload,context) if handler.accepts(payload,context) else None
        return None
    def drag_enter(self,event):
        resolved=self._resolve(event,"enter")
        if not resolved:event.setAccepted(False);return False
        handler,payload,context=resolved
        if handler.enter(payload,context) is False:event.ignore();return False
        self.active=(handler,payload);event.acceptProposedAction();return True
    def drag_move(self,event):
        resolved=self._resolve(event,"move")
        if not resolved:event.setAccepted(False);return False
        handler,payload,context=resolved
        if handler.move(payload,context) is False:event.ignore();return False
        self.active=(handler,payload);event.acceptProposedAction();return True
    def drag_leave(self,event):
        if self.active:
            handler,payload=self.active;handler.leave(payload,DmdDropContext(self.viewport,event,"leave"))
        self.active=None
    def drop(self,event):
        resolved=self._resolve(event,"drop")
        if not resolved:event.setAccepted(False);return False
        handler,payload,context=resolved;accepted=handler.drop(payload,context) is not False;self.active=None
        event.acceptProposedAction() if accepted else event.setAccepted(False);return accepted
