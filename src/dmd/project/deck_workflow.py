"""M15.4-R3 Gate J: non-destructive Deck-from-selection workflow."""
from __future__ import annotations
from copy import deepcopy
from dataclasses import dataclass
from enum import Enum
from math import isfinite
from PySide6.QtGui import QUndoCommand
from dmd.core.deck import Deck
from dmd.project.extrusion_workflow import DEFAULT_HEIGHT_PRESET,DEFAULT_WALL_THICKNESS,inferred_construction,preset,preset_for_height
from dmd.project.physical_editing import PlaneSolidService
from dmd.project.revisions import advance_authoring_properties

DECK_WORKFLOW_KEY="org.doom-map-designer.deck-workflow-v1"
MARGIN_PRESETS={"COMPACT":8.0,"STANDARD":16.0,"SERVICE":32.0}

class DeckPlacementPolicy(str,Enum):AUTOMATIC_SAFE="AUTOMATIC_SAFE";ABOVE_PREVIOUS_DECK="ABOVE_PREVIOUS_DECK";MANUAL="MANUAL"
@dataclass(frozen=True)
class DeckProposal:
    selected_ids:tuple[str,...];proposed_deck_id:str;base_z:float;top_z:float;height:float;placement_policy:DeckPlacementPolicy;vertical_margin:float;source_bounds:tuple[float,float]|None;warnings:tuple[str,...]=();conflicts:tuple[str,...]=()
    @property
    def can_commit(self):return not self.conflicts

class CreateDeckFromSelectionService:
    DEFAULT_HEIGHT=208.0
    def propose(self,project,selected_ids,policy=DeckPlacementPolicy.AUTOMATIC_SAFE,vertical_margin=16,manual_base_z=None,height=None):
        ids=tuple(dict.fromkeys(selected_ids));policy=DeckPlacementPolicy(policy);margin=float(vertical_margin);height=float(height or self.DEFAULT_HEIGHT)
        if not ids:raise ValueError("DECK_SELECTION_EMPTY")
        if not isfinite(margin) or margin<0:raise ValueError("DECK_INVALID_MARGIN")
        if not isfinite(height) or height<=0:raise ValueError("DECK_INVALID_HEIGHT")
        semantic={obj.id:obj for obj in project.semantic_world.objects};physical={obj.id:obj for obj in project.physical_world.objects};unknown=[value for value in ids if value not in semantic and value not in physical]
        if unknown:raise ValueError("DECK_SELECTION_INCOMPATIBLE")
        chosen=[semantic.get(value) or physical.get(value) for value in ids]
        def assigned(obj):
            direct=getattr(obj,"deck_id",None) or getattr(obj,"properties",{}).get("deck_id")
            owner=next((value for value in project.semantic_world.objects if value.id==getattr(obj,"semantic_object_id",None)),None)
            return direct or (owner.deck_id if owner else None)
        if any(assigned(obj) for obj in chosen):raise ValueError("DECK_OBJECT_ALREADY_ASSIGNED")
        bounds=self._selection_bounds(chosen);index=max((int(getattr(deck,"index",0)) for deck in project.decks),default=0)+1;deck_id=f"deck_{index}"
        while any(deck.id==deck_id for deck in project.decks):index+=1;deck_id=f"deck_{index}"
        if policy is DeckPlacementPolicy.MANUAL:
            if isinstance(manual_base_z,bool) or not isinstance(manual_base_z,(int,float)) or not isfinite(manual_base_z):raise ValueError("DECK_INVALID_BASE_Z")
            base=float(manual_base_z)
        elif not project.decks:base=0.0
        elif policy is DeckPlacementPolicy.AUTOMATIC_SAFE:base=self.highest_relevant_z(project)+margin
        else:base=self.deck_top(project,self.previous_deck(project))+margin
        conflicts=[]
        for deck in project.decks:
            lo=float(getattr(deck,"base_z",getattr(deck,"reference_z",0)) or 0);hi=self.deck_top(project,deck)
            if min(base+height,hi)-max(base,lo)>1e-7:conflicts.append(f"DECK_VERTICAL_OVERLAP:{deck.id}:{base:g}..{base+height:g}:{lo:g}..{hi:g}")
        return DeckProposal(ids,deck_id,base,base+height,height,policy,margin,bounds,(),tuple(conflicts))
    def previous_deck(self,project):return max(project.decks,key=lambda value:(float(getattr(value,"base_z",getattr(value,"reference_z",0)) or 0),int(getattr(value,"index",0))))
    def deck_top(self,project,deck):
        meta=project.extensions.get(DECK_WORKFLOW_KEY,{}).get("decks",{}).get(deck.id,{});base=float(getattr(deck,"base_z",getattr(deck,"reference_z",0)) or 0)
        candidates=[base+float(meta.get("height",self.DEFAULT_HEIGHT))]
        candidates.extend(float(obj.base_z)+max(0,float(obj.height)) for obj in project.semantic_world.objects if obj.deck_id==deck.id)
        for obj in project.physical_world.objects:
            if obj.properties.get("deck_id")==deck.id or getattr(obj,"semantic_object_id",None) and any(s.id==obj.semantic_object_id and s.deck_id==deck.id for s in project.semantic_world.objects):
                candidates.extend(report.metrics.bounds[5] for brush in obj.brushes if (report:=PlaneSolidService().analyze(brush)).metrics)
        return max(candidates)
    def highest_relevant_z(self,project):return max(self.deck_top(project,deck) for deck in project.decks)
    @staticmethod
    def _selection_bounds(objects):
        values=[]
        for obj in objects:
            if hasattr(obj,"base_z"):values.extend((float(obj.base_z),float(obj.base_z)+max(0,float(obj.height))))
            elif hasattr(obj,"brushes"):
                values.extend(value for brush in obj.brushes for report in (PlaneSolidService().analyze(brush),) if report.metrics for value in (report.metrics.bounds[2],report.metrics.bounds[5]))
        return (min(values),max(values)) if values else None

class CreateDeckFromSelectionCommand(QUndoCommand):
    def __init__(self,project,proposal,on_change=None):
        if not proposal.can_commit:raise ValueError(proposal.conflicts[0])
        super().__init__("Create Deck from Selection");self.project=project;self.proposal=proposal;self.changed=on_change or (lambda:None);index=int(proposal.proposed_deck_id.rsplit("_",1)[-1]);self.deck=Deck(proposal.proposed_deck_id,f"Deck {index}",index,proposal.base_z);selected=set(proposal.selected_ids)
        self.old_semantic={obj.id:deepcopy(obj) for obj in project.semantic_world.objects if obj.id in selected};self.new_semantic={}
        for source in self.old_semantic.values():
            obj=deepcopy(source);construction=inferred_construction(obj);obj.deck_id=self.deck.id;obj.base_z=proposal.base_z;obj.height=obj.height if obj.height>0 else preset(DEFAULT_HEIGHT_PRESET).value;obj.thickness=obj.thickness if obj.thickness>0 else (0 if construction=="VOID" else DEFAULT_WALL_THICKNESS);obj.construction="AUTO" if construction=="VOID" else construction;obj.properties=advance_authoring_properties(obj,"CREATE_DECK_AUTO_EXTRUSION",z_offset=0,extrusion_configured=True,extrusion_workflow="AUTO_ON_DECK_CREATE",height_preset=preset_for_height(obj.height).key,deck_assignment_policy=proposal.placement_policy.value,deck_vertical_margin=proposal.vertical_margin);self.new_semantic[obj.id]=obj
        self.old_physical={obj.id:deepcopy(obj.properties) for obj in project.physical_world.objects if obj.id in selected};self.new_physical={key:{**value,"deck_id":self.deck.id,"deck_assignment_policy":proposal.placement_policy.value,"deck_vertical_margin":proposal.vertical_margin} for key,value in self.old_physical.items()}
        self.old_workflow=deepcopy(project.extensions.get(DECK_WORKFLOW_KEY));self.new_metadata={"height":proposal.height,"top_z":proposal.top_z,"placement_policy":proposal.placement_policy.value,"vertical_margin":proposal.vertical_margin,"selected_ids":list(proposal.selected_ids)}
    def _apply_objects(self,semantic,physical):
        for object_id,value in semantic.items():obj=self.project.semantic_world.get(object_id);obj.__dict__.clear();obj.__dict__.update(deepcopy(value.__dict__))
        for object_id,value in physical.items():next(obj for obj in self.project.physical_world.objects if obj.id==object_id).properties=deepcopy(value)
    def redo(self):
        if not any(deck.id==self.deck.id for deck in self.project.decks):self.project.add_deck(deepcopy(self.deck))
        self._apply_objects(self.new_semantic,self.new_physical);self.project.extensions.setdefault(DECK_WORKFLOW_KEY,{}).setdefault("decks",{})[self.deck.id]=deepcopy(self.new_metadata);self.changed()
    def undo(self):
        self._apply_objects(self.old_semantic,self.old_physical);self.project.decks[:]=[deck for deck in self.project.decks if deck.id!=self.deck.id]
        if self.old_workflow is None:self.project.extensions.pop(DECK_WORKFLOW_KEY,None)
        else:self.project.extensions[DECK_WORKFLOW_KEY]=deepcopy(self.old_workflow)
        self.changed()
