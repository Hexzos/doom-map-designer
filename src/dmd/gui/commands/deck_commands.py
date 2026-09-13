"""Undoable M15.3 Deck lifecycle commands. Zero Decks is a valid project state."""
from copy import deepcopy
from PySide6.QtGui import QUndoCommand

TECHNICAL_KEY="org.doom-map-designer.technical-entities-v1"

class RenameDeckCommand(QUndoCommand):
    def __init__(self,project,deck_id,name,on_change=None):
        deck=next((value for value in project.decks if value.id==deck_id),None);name=str(name).strip()
        if deck is None:raise ValueError("DECK_NOT_FOUND")
        if not name:raise ValueError("DECK_NAME_REQUIRED")
        super().__init__(f"Rename Deck — {name}");self.deck=deck;self.old=deck.name;self.new=name;self.changed=on_change or (lambda:None)
    def redo(self):self.deck.name=self.new;self.changed()
    def undo(self):self.deck.name=self.old;self.changed()

class DeleteDeckCommand(QUndoCommand):
    def __init__(self,project,deck_id,delete_contents=False,on_change=None):
        if not any(deck.id==deck_id for deck in project.decks):raise ValueError("DECK_NOT_FOUND")
        semantic_ids={obj.id for obj in project.semantic_world.objects if obj.deck_id==deck_id}
        physical_ids={obj.id for obj in project.physical_world.objects if obj.properties.get("deck_id")==deck_id or obj.semantic_object_id in semantic_ids}
        technical_ids={item.get("id") for item in project.physical_world.extensions.get(TECHNICAL_KEY,()) if item.get("deck_id")==deck_id or item.get("region_id") in semantic_ids}
        count=len(semantic_ids)+len(physical_ids)+len(technical_ids)
        if count and not delete_contents:raise ValueError(f"DECK_CONTAINS_CONTENTS:{count}")
        super().__init__("Delete Deck and Contents" if count else "Delete Empty Deck");self.project=project;self.changed=on_change or (lambda:None);self.before=deepcopy(project);after=deepcopy(project)
        after.decks[:]=[deck for deck in after.decks if deck.id!=deck_id]
        after.semantic_world.objects[:]=[obj for obj in after.semantic_world.objects if obj.id not in semantic_ids]
        after.semantic_world.relationships[:]=[item for item in after.semantic_world.relationships if not semantic_ids.intersection({item.get("source_id"),item.get("target_id"),item.get("first_id"),item.get("second_id")})]
        after.physical_world.objects[:]=[obj for obj in after.physical_world.objects if obj.id not in physical_ids]
        if TECHNICAL_KEY in after.physical_world.extensions:after.physical_world.extensions[TECHNICAL_KEY][:]=[item for item in after.physical_world.extensions[TECHNICAL_KEY] if item.get("id") not in technical_ids]
        for key in tuple(after.extensions):
            if any(word in key.lower() for word in ("proposal","resolver","resolution","cache")):after.extensions.pop(key,None)
        self.after=after
    def _restore(self,value):self.project.__dict__.clear();self.project.__dict__.update(deepcopy(value.__dict__));self.changed()
    def redo(self):self._restore(self.after)
    def undo(self):self._restore(self.before)
