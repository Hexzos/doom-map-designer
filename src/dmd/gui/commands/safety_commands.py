"""Undoable selective-lock and Location Zone commands."""

from __future__ import annotations

from copy import deepcopy

from PySide6.QtGui import QUndoCommand

from dmd.project.locations import LocationService, LocationZone
from dmd.project.model import new_id


class _ProjectCommand(QUndoCommand):
    def __init__(self, project, text, on_change=None):
        super().__init__(text); self.project=project; self.on_change=on_change or (lambda: None)
    def changed(self): self.on_change()


class SetAuthoringLockCommand(_ProjectCommand):
    def __init__(self, project, object_ids, locked, on_change=None):
        ids=tuple(sorted(set(object_ids)))
        if not ids: raise ValueError("Lock selection must not be empty")
        objects=[project.semantic_world.get(value) for value in ids]
        super().__init__(project, ("Lock" if locked else "Unlock")+f" {len(ids)} Object(s)", on_change)
        self.ids=ids; self.locked=bool(locked); self.old={obj.id:deepcopy(obj.properties) for obj in objects}
    def redo(self):
        for object_id in self.ids:self.project.semantic_world.get(object_id).properties["authoring_locked"]=self.locked
        self.changed()
    def undo(self):
        for object_id, properties in self.old.items():self.project.semantic_world.get(object_id).properties=deepcopy(properties)
        self.changed()


class _LocationMutationCommand(_ProjectCommand):
    def __init__(self, project, text, mutate, on_change=None):
        super().__init__(project,text,on_change);self.service=LocationService();self.old=self.service.all(project)
        values=list(self.old);mutate(values);self.new=tuple(values)
        probe=deepcopy(project);self.service.replace(probe,self.new)
        duplicates=[item for item in self.service.validate(probe) if item.code.startswith("DUPLICATE")]
        if duplicates:raise ValueError(duplicates[0].code)
    def redo(self):self.service.replace(self.project,self.new);self.changed()
    def undo(self):self.service.replace(self.project,self.old);self.changed()


class CreateLocationCommand(_LocationMutationCommand):
    def __init__(self,project,internal_name,display_name=None,member_object_ids=(),on_change=None,location_id=None):
        if not internal_name or not internal_name.strip():raise ValueError("Location internal name must not be empty")
        known={obj.id for obj in project.semantic_world.objects};members=tuple(sorted(set(member_object_ids)))
        if not set(members)<=known:raise ValueError("Unknown Location member")
        self.location_id=location_id or new_id("location")
        zone=LocationZone(self.location_id,internal_name.strip(),(display_name or internal_name).strip(),members)
        super().__init__(project,f"Create Location {zone.display_name}",lambda values:values.append(zone),on_change)


class DeleteLocationCommand(_LocationMutationCommand):
    def __init__(self,project,location_id,on_change=None):
        if not any(item.id==location_id for item in LocationService().all(project)):raise ValueError(f"Unknown Location: {location_id}")
        super().__init__(project,"Delete Location",lambda values:values.__setitem__(slice(None),[item for item in values if item.id!=location_id]),on_change)


class EditLocationCommand(_LocationMutationCommand):
    def __init__(self,project,location_id,internal_name=None,display_name=None,add_members=(),remove_members=(),on_change=None):
        known={obj.id for obj in project.semantic_world.objects}
        if not set(add_members)<=known:raise ValueError("Unknown Location member")
        def mutate(values):
            for index, item in enumerate(values):
                if item.id==location_id:
                    members=(set(item.member_object_ids)|set(add_members))-set(remove_members)
                    values[index]=LocationZone(item.id,internal_name if internal_name is not None else item.internal_name,
                         display_name if display_name is not None else item.display_name,tuple(sorted(members)));return
            raise ValueError(f"Unknown Location: {location_id}")
        super().__init__(project,"Edit Location",mutate,on_change)
