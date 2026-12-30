from dataclasses import dataclass


@dataclass
class EditorObjectState:
    visible: bool=True
    locked: bool=False


class VisibilityLockService:
    def __init__(self):self._states={}
    def state(self,object_id):return self._states.setdefault(object_id,EditorObjectState())
    def set_visible(self,object_id,value):self.state(object_id).visible=bool(value)
    def set_locked(self,object_id,value):self.state(object_id).locked=bool(value)
    def apply_group(self,object_ids,*,visible=None,locked=None):
        for object_id in object_ids:
            if visible is not None:self.set_visible(object_id,visible)
            if locked is not None:self.set_locked(object_id,locked)
    def clear(self):self._states.clear()
