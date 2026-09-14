from dataclasses import dataclass
from enum import Enum

from PySide6.QtCore import QObject, Signal


class SelectionMode(str, Enum):
    OBJECT="OBJECT";BRUSH="BRUSH";NODE="NODE";FACE="FACE";EDGE="EDGE";VERTEX="VERTEX";COMPONENT="COMPONENT"


class VisualState(str, Enum):
    NORMAL="NORMAL";HOVER="HOVER";SELECTED="SELECTED";LOCKED="LOCKED"
    HIDDEN="HIDDEN";PREVIEW="PREVIEW";WARNING="WARNING";ERROR="ERROR"


@dataclass(frozen=True)
class ComponentRef:
    physical_object_id:str
    brush_id:str
    component_type:str
    component_id:str
    topology_index:int


class SelectionService(QObject):
    changed=Signal(tuple)
    mode_changed=Signal(str)
    component_changed=Signal(object)

    def __init__(self,parent=None):
        super().__init__(parent);self._ids=[];self._mode=SelectionMode.OBJECT;self._component=None;self._components=[]

    @property
    def selected_ids(self): return tuple(self._ids)
    @property
    def primary_id(self): return self._ids[-1] if self._ids else None
    @property
    def mode(self): return self._mode
    @property
    def selected_component(self):return self._component
    @property
    def selected_components(self):return tuple(self._components)

    def set_mode(self,mode):
        mode=SelectionMode(mode)
        if mode is not self._mode:self._mode=mode;self.clear_component();self.mode_changed.emit(mode.value)

    def select_component(self,component,*,toggle=False,additive=False):
        if not isinstance(component,ComponentRef):raise TypeError("INVALID_COMPONENT_REFERENCE")
        values=list(self._components)
        if toggle:values.remove(component) if component in values else values.append(component)
        elif additive:
            if component not in values:values.append(component)
        else:values=[component]
        self._components=values;self._component=values[-1] if values else None;self._set(list(dict.fromkeys(value.brush_id for value in values)));self.component_changed.emit(self._component)

    def clear_component(self):
        if self._component is not None or self._components:self._component=None;self._components=[];self.component_changed.emit(None)

    def select(self,object_id,*,toggle=False,additive=False):
        values=list(self._ids)
        if toggle:
            values.remove(object_id) if object_id in values else values.append(object_id)
        elif additive:
            if object_id not in values:values.append(object_id)
        else:values=[object_id]
        self._set(values)

    def set_selection(self,ids): self._set(list(dict.fromkeys(ids)))
    def clear(self): self.clear_component();self._set([])
    def _set(self,values):
        if values!=self._ids:self._ids=values;self.changed.emit(tuple(values))
