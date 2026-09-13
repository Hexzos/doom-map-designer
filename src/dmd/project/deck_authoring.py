"""M15.8.3 SVG Deck organization on the canonical project model."""
from __future__ import annotations

from copy import deepcopy
from enum import Enum

from PySide6.QtGui import QUndoCommand

from dmd.core.deck import Deck
from dmd.project.revisions import effective_authoring_locked


DECK_AUTHORING_KEY = "org.doom-map-designer.deck-authoring-v1"


class DeckLifecycle(str, Enum):
    DRAFT = "DRAFT"
    CONFIGURED = "CONFIGURED"
    EXTRUDED = "EXTRUDED"
    LOCKED = "LOCKED"


class DeckAuthoringService:
    """Derives Deck membership/state; ``SemanticObject.deck_id`` stays authoritative."""

    def members(self, project, deck_id):
        return tuple(obj for obj in project.semantic_world.objects if obj.deck_id == deck_id)

    def state(self, project, deck_id):
        members = self.members(project, deck_id)
        if any(effective_authoring_locked(project, obj) for obj in members):
            return DeckLifecycle.LOCKED
        if any(obj.generated_object_ids for obj in members):
            return DeckLifecycle.EXTRUDED
        if members and all(obj.properties.get("deck_resolved", True) for obj in members):
            return DeckLifecycle.CONFIGURED
        return DeckLifecycle.DRAFT

    def editable(self, project, deck_id):
        return self.state(project, deck_id) in {DeckLifecycle.DRAFT, DeckLifecycle.CONFIGURED}

    def active_id(self, project):
        value = project.editor_state.get("active_deck_id")
        return value if any(deck.id == value for deck in project.decks) else None

    def ensure_active_editable(self, project):
        active = self.active_id(project)
        if active and self.editable(project, active):
            return active
        editable = next((deck.id for deck in sorted(project.decks, key=lambda d: (getattr(d,"index",getattr(d,"display_order",0) or 0),d.id))
                         if self.editable(project, deck.id)), None)
        if editable:
            project.editor_state["active_deck_id"] = editable
            return editable
        return self.create_new(project)

    def create_new(self, project):
        index = max((int(getattr(deck,"index",getattr(deck,"display_order",0) or 0)) for deck in project.decks), default=0) + 1
        deck_id = f"deck_{index}"
        while any(deck.id == deck_id for deck in project.decks):
            index += 1
            deck_id = f"deck_{index}"
        # Organization order is deliberately independent from physical Z.
        project.add_deck(Deck(deck_id, f"Deck {index}", index, 0.0))
        project.editor_state["active_deck_id"] = deck_id
        return deck_id


class DeckOrganizationCommand(QUndoCommand):
    """One undoable transaction for create/assign/remove/reorder/rename."""

    def __init__(self, project, text, mutate, on_change=None):
        super().__init__(text)
        self.project = project
        self.changed = on_change or (lambda: None)
        self.before = deepcopy(project)
        staged = deepcopy(project)
        mutate(staged)
        self.after = staged

    def _restore(self, source):
        self.project.__dict__.clear()
        self.project.__dict__.update(deepcopy(source.__dict__))
        self.changed()

    def redo(self): self._restore(self.after)
    def undo(self): self._restore(self.before)


def create_deck_command(project, selected_ids=(), on_change=None):
    selected = tuple(dict.fromkeys(selected_ids))
    def mutate(staged):
        service = DeckAuthoringService()
        deck_id = service.create_new(staged)
        for object_id in selected:
            obj = staged.semantic_world.get(object_id)
            if effective_authoring_locked(staged, obj): raise ValueError("AUTHORING_LOCKED")
            obj.deck_id = deck_id
            obj.properties["deck_resolved"] = True
    return DeckOrganizationCommand(project, "Create Deck from Selection", mutate, on_change)


def assign_deck_command(project, selected_ids, deck_id, on_change=None):
    selected = tuple(dict.fromkeys(selected_ids))
    def mutate(staged):
        service = DeckAuthoringService()
        if not any(deck.id == deck_id for deck in staged.decks): raise ValueError("DECK_NOT_FOUND")
        if not service.editable(staged, deck_id): raise ValueError("DECK_LOCKED")
        for object_id in selected:
            obj = staged.semantic_world.get(object_id)
            if effective_authoring_locked(staged, obj): raise ValueError("AUTHORING_LOCKED")
            obj.deck_id = deck_id; obj.properties["deck_resolved"] = True
        staged.editor_state["active_deck_id"] = deck_id
    return DeckOrganizationCommand(project, "Assign Selection to Deck", mutate, on_change)


def remove_from_deck_command(project, selected_ids, on_change=None):
    selected = tuple(dict.fromkeys(selected_ids))
    def mutate(staged):
        for object_id in selected:
            obj = staged.semantic_world.get(object_id)
            if effective_authoring_locked(staged, obj): raise ValueError("AUTHORING_LOCKED")
            obj.deck_id = None; obj.properties["deck_resolved"] = False
    return DeckOrganizationCommand(project, "Remove Selection from Deck", mutate, on_change)


def rename_deck_command(project, deck_id, name, on_change=None):
    name = str(name).strip()
    if not name: raise ValueError("DECK_NAME_REQUIRED")
    def mutate(staged): next(deck for deck in staged.decks if deck.id == deck_id).name = name
    return DeckOrganizationCommand(project, "Rename Deck", mutate, on_change)


def reorder_deck_command(project, deck_id, delta, on_change=None):
    def mutate(staged):
        ordered = sorted(staged.decks, key=lambda deck: (getattr(deck,"index",getattr(deck,"display_order",0) or 0), deck.id))
        old = next(i for i, deck in enumerate(ordered) if deck.id == deck_id)
        new = max(0, min(len(ordered) - 1, old + int(delta)))
        ordered.insert(new, ordered.pop(old))
        for index, deck in enumerate(ordered, 1):
            if hasattr(deck,"index"): deck.index = index
            else: deck.display_order = index
    return DeckOrganizationCommand(project, "Reorder Deck", mutate, on_change)
