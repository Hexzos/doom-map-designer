"""M14.10 user-facing 2.5D configuration over the existing physical backend."""
from copy import deepcopy
from dataclasses import dataclass
from enum import Enum
from math import isfinite
from PySide6.QtGui import QUndoCommand
from dmd.project.authoring import AssemblyPreviewService,display_kind
from dmd.project.physical_commit import CommitScope,PhysicalCommitService
from dmd.project.revisions import advance_authoring_properties,effective_authoring_locked
from dmd.project.editable_geometry import EditableGeometryService
from dmd.core.deck import Deck

@dataclass(frozen=True)
class HeightPreset:key:str;label:str;value:float|None

HEIGHT_PRESETS=(HeightPreset("LOW","Low",128),HeightPreset("STANDARD","Standard",160),HeightPreset("TALL","Tall",256),HeightPreset("LARGE","Large",384),HeightPreset("INDUSTRIAL","Arena / Industrial",512),HeightPreset("CUSTOM","Custom…",None))
DEFAULT_HEIGHT_PRESET="STANDARD";DEFAULT_WALL_THICKNESS=16.0;EXTRUDABLE_KINDS=frozenset(("ROOM","CORRIDOR","SOLID","VOID"))

def preset(key):
    try:return next(value for value in HEIGHT_PRESETS if value.key==key)
    except StopIteration as exc:raise ValueError(f"UNKNOWN_HEIGHT_PRESET:{key}") from exc
def preset_for_height(value):return next((item for item in HEIGHT_PRESETS if item.value==value),preset("CUSTOM"))
def deck_base_z(project,deck_id):
    if deck_id is None:return 0.0
    deck=next(deck for deck in project.decks if deck.id==deck_id)
    return float(getattr(deck,"base_z",getattr(deck,"reference_z",0)) or 0)
def z_offset(project,obj):return float(obj.properties.get("z_offset",obj.base_z-deck_base_z(project,obj.deck_id)))

def deck_physical_extents(project,deck_id):
    """Return authoritative/proposed outer Z bounds for relative Deck placement."""
    values=[];semantic_ids={obj.id for obj in project.semantic_world.objects if obj.deck_id==deck_id}
    try:
        from dmd.project.physical_editing import PlaneSolidService
        for physical in project.physical_world.objects:
            if physical.semantic_object_id in semantic_ids or physical.properties.get("deck_id")==deck_id:
                for brush in physical.brushes:
                    report=PlaneSolidService().analyze(brush)
                    if report.metrics:values.extend((report.metrics.bounds[2],report.metrics.bounds[5]))
    except (ImportError,ValueError,TypeError):pass
    if not values:
        for obj in project.semantic_world.objects:
            if obj.deck_id!=deck_id:continue
            thickness=max(0,float(obj.thickness or 0));floor=max(0,float(obj.properties.get("floor_thickness",thickness if inferred_construction(obj)=="HOLLOW" else 0)));ceiling=max(0,float(obj.properties.get("ceiling_thickness",thickness if inferred_construction(obj)=="HOLLOW" else 0)));values.extend((float(obj.base_z)-floor,float(obj.base_z)+max(0,float(obj.height))+ceiling))
    if not values:
        base=deck_base_z(project,deck_id);return base,base
    return min(values),max(values)

def relative_deck_base_z(project,reference_deck_id,target_deck_id,placement,new_outer_height,margin=0):
    if placement not in {"ABOVE","BELOW"}:raise ValueError("INVALID_DECK_PLACEMENT")
    if new_outer_height<=0 or not isfinite(new_outer_height):raise ValueError("INVALID_DECK_EXTENT")
    if margin<0 or not isfinite(margin):raise ValueError("INVALID_DECK_MARGIN")
    if reference_deck_id==target_deck_id:raise ValueError("REFERENCE_DECK_MUST_DIFFER")
    bottom,top=deck_physical_extents(project,reference_deck_id)
    return top+margin if placement=="ABOVE" else bottom-new_outer_height-margin
def inferred_construction(obj):
    kind=display_kind(obj.kind)
    return "SOLID" if kind=="SOLID" else "VOID" if kind=="VOID" else "HOLLOW"

@dataclass(frozen=True)
class ExtrusionSummary:
    eligible_ids:tuple[str,...];configured_ids:tuple[str,...];pending_ids:tuple[str,...];blocked_ids:tuple[str,...];counts:dict[str,int]

class ExtrusionReadinessState(str,Enum):READY="READY";READY_WITH_WARNINGS="READY_WITH_WARNINGS";BLOCKED="BLOCKED"
@dataclass(frozen=True)
class ExtrusionObjectDiagnostic:
    object_id:str;semantic:str;deck_id:str|None;footprint_status:str;construction:str;base_z:float;height:float;thickness:float;eligible:bool;strategy:str|None;reason:str|None=None
@dataclass(frozen=True)
class ExtrusionReadiness:
    state:ExtrusionReadinessState;deck_id:str|None;eligible_ids:tuple[str,...];skipped_ids:tuple[str,...];warnings:tuple[str,...];blockers:tuple[str,...];objects:tuple[ExtrusionObjectDiagnostic,...]
    @property
    def ready(self):return self.state is not ExtrusionReadinessState.BLOCKED
class ExtrusionBlocked(RuntimeError):
    def __init__(self,result):self.result=result;super().__init__("; ".join(result.blockers) or "EXTRUSION_BLOCKED")

class ExtrusionReadinessValidator:
    def validate(self,project,deck_id=None,require_configured=True):
        deck_ids={deck.id for deck in project.decks};objects=[];eligible=[];skipped=[];warnings=[];blockers=[]
        if deck_id is None:blockers.append("No Deck selected")
        elif deck_id not in deck_ids:blockers.append(f"Stale Deck reference: {deck_id}")
        for obj in project.semantic_world.objects:
            if deck_id is not None and obj.deck_id not in {None,deck_id}:continue
            kind=display_kind(obj.kind);geometry=EditableGeometryService().validate(obj);reason=None;strategy=inferred_construction(obj) if kind in EXTRUDABLE_KINDS else None;valid=kind in EXTRUDABLE_KINDS and kind!="REFERENCE" and bool(obj.footprint) and geometry.valid and obj.properties.get("semantic_resolved") is not False
            if valid and obj.deck_id!=deck_id:valid=False;reason="OBJECT_DECK_UNASSIGNED_OR_STALE"
            if valid and require_configured and obj.properties.get("extrusion_configured") is not True:valid=False;reason="NO_EXTRUSION_CONFIGURATION"
            if not geometry.valid:reason=geometry.diagnostics[0].code if geometry.diagnostics else "INVALID_FOOTPRINT"
            if kind=="REFERENCE":reason="REFERENCE_REQUIRES_SEMANTIC_ASSIGNMENT"
            record=ExtrusionObjectDiagnostic(obj.id,kind,obj.deck_id,"VALID" if geometry.valid else "INVALID",obj.construction,obj.base_z,obj.height,obj.thickness,valid,strategy,reason);objects.append(record)
            if valid:eligible.append(obj.id)
            else:
                skipped.append(obj.id)
                if reason and reason!="REFERENCE_REQUIRES_SEMANTIC_ASSIGNMENT":blockers.append(f"{obj.name}: {reason}")
                elif reason:warnings.append(f"{obj.name}: {reason}")
        if not eligible:blockers.append("No extrudable configured semantic objects")
        state=ExtrusionReadinessState.BLOCKED if blockers else ExtrusionReadinessState.READY_WITH_WARNINGS if warnings else ExtrusionReadinessState.READY
        return ExtrusionReadiness(state,deck_id,tuple(eligible),tuple(skipped),tuple(warnings),tuple(dict.fromkeys(blockers)),tuple(objects))

class ExtrusionWorkflowService:
    def __init__(self):self.readiness_validator=ExtrusionReadinessValidator()
    def eligible(self,project,deck_id=None):
        return tuple(obj for obj in project.semantic_world.objects if (deck_id is None or obj.deck_id in {None,deck_id}) and display_kind(obj.kind) in EXTRUDABLE_KINDS and obj.properties.get("semantic_resolved") is not False and obj.footprint and EditableGeometryService().validate(obj).valid)
    def summary(self,project,deck_id=None):
        # Authoring lock protects source/XY geometry. Vertical proposal
        # configuration remains editable after a physical commit so 2.5D can
        # describe what will be regenerated next.
        eligible=self.eligible(project,deck_id);configured=tuple(obj.id for obj in eligible if obj.properties.get("extrusion_configured") is True);blocked=tuple(obj.id for obj in project.semantic_world.objects if (deck_id is None or obj.deck_id==deck_id) and display_kind(obj.kind)=="REFERENCE");pending=tuple(obj.id for obj in eligible if obj.id not in configured);counts={kind:sum(display_kind(obj.kind)==kind for obj in eligible) for kind in sorted(EXTRUDABLE_KINDS)};counts["REFERENCE"]=len(blocked);return ExtrusionSummary(tuple(obj.id for obj in eligible),configured,pending,blocked,counts)
    @staticmethod
    def resolve_height(preset_key,custom_height=None):
        item=preset(preset_key);value=custom_height if item.value is None else item.value
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value) or value<=0:raise ValueError("HEIGHT_MUST_BE_POSITIVE")
        return float(value)
    def express_changes(self,project,deck_id,preset_key=DEFAULT_HEIGHT_PRESET,custom_height=None,thickness=DEFAULT_WALL_THICKNESS,slab_thickness=None,connection_finish="ROOM_COVERED_STRAIGHT"):
        height=self.resolve_height(preset_key,custom_height);changes={}
        slab=float(thickness if slab_thickness is None else slab_thickness)
        if not isfinite(slab) or slab<=0:raise ValueError("FLOOR_CEILING_THICKNESS_MUST_BE_POSITIVE")
        target=deck_id or (project.decks[0].id if project.decks else "deck_1")
        for obj in self.eligible(project,deck_id):
            resolved=inferred_construction(obj);changes[obj.id]={"height":height,"thickness":thickness if resolved=="HOLLOW" else 0 if resolved=="VOID" else obj.thickness or thickness,"floor_thickness":slab,"ceiling_thickness":slab,"construction":"AUTO" if resolved=="VOID" else resolved,"z_offset":z_offset(project,obj),"workflow":"PRESET_WITH_EXACT_OVERRIDES","deck_id":target,"connection_finish":str(connection_finish)}
        return changes
    def manual_changes(self,project,object_ids,preset_key,custom_height=None,z_value=0,thickness=DEFAULT_WALL_THICKNESS):
        height=self.resolve_height(preset_key,custom_height);changes={};eligible={obj.id:obj for obj in self.eligible(project)}
        for object_id in tuple(dict.fromkeys(object_ids)):
            obj=eligible.get(object_id)
            if obj is None:continue
            target=obj.deck_id or (project.decks[0].id if project.decks else "deck_1");resolved=inferred_construction(obj);changes[object_id]={"height":height,"thickness":thickness if resolved=="HOLLOW" else 0 if resolved=="VOID" else obj.thickness or thickness,"construction":"AUTO" if resolved=="VOID" else resolved,"z_offset":float(z_value),"workflow":"MANUAL","deck_id":target}
        return changes
    def preview(self,project,deck_id=None):return AssemblyPreviewService().build(project,None if deck_id is None else {deck_id})
    def proposal(self,project,deck_id):
        readiness=self.readiness_validator.validate(project,deck_id)
        if not readiness.ready:raise ExtrusionBlocked(readiness)
        return PhysicalCommitService().propose(project,readiness.eligible_ids,CommitScope.SELECTED)

class ConfigureExtrusionCommand(QUndoCommand):
    def __init__(self,project,changes,on_change=None,text="Configure 2.5D Extrusion"):
        if not changes:raise ValueError("NO_EXTRUSION_CHANGES")
        super().__init__(text);self.project=project;self.changes=deepcopy(changes);self.on_change=on_change or (lambda:None);self.old={object_id:deepcopy(project.semantic_world.get(object_id)) for object_id in changes};self.new={}
        target_ids={value["deck_id"] for value in self.changes.values()};self.created_decks={value:Deck(value,"Deck 1",1,0) for value in target_ids if not any(deck.id==value for deck in project.decks)}
        for object_id,values in self.changes.items():
            obj=deepcopy(project.semantic_world.get(object_id));offset=float(values["z_offset"]);obj.deck_id=values["deck_id"];obj.height=float(values["height"]);obj.thickness=float(values["thickness"]);obj.construction=values["construction"];obj.base_z=(0 if obj.deck_id in self.created_decks else deck_base_z(project,obj.deck_id))+offset;obj.properties=advance_authoring_properties(obj,"CONFIGURE_EXTRUSION",z_offset=offset,extrusion_configured=True,extrusion_workflow=values["workflow"],height_preset=preset_for_height(obj.height).key,floor_thickness=float(values.get("floor_thickness",obj.thickness)),ceiling_thickness=float(values.get("ceiling_thickness",obj.thickness)),connection_finish=str(values.get("connection_finish",obj.properties.get("connection_finish","ROOM_COVERED_STRAIGHT"))));self.new[object_id]=obj
    def _apply(self,values):
        for object_id,value in values.items():
            obj=self.project.semantic_world.get(object_id);obj.__dict__.clear();obj.__dict__.update(deepcopy(value.__dict__))
        self.on_change()
    def redo(self):
        for deck in self.created_decks.values():
            if not any(value.id==deck.id for value in self.project.decks):self.project.add_deck(deepcopy(deck))
        self._apply(self.new)
    def undo(self):
        self._apply(self.old);created=set(self.created_decks);self.project.decks[:]=[deck for deck in self.project.decks if deck.id not in created]

class CreateDeckCommand(QUndoCommand):
    def __init__(self,project,base_z=0,on_change=None,object_ids=()):
        if isinstance(base_z,bool) or not isinstance(base_z,(int,float)) or not isfinite(base_z):raise ValueError("DECK_BASE_Z_MUST_BE_FINITE")
        index=max((int(getattr(deck,"index",0)) for deck in project.decks),default=0)+1;deck_id=f"deck_{index}"
        while any(deck.id==deck_id for deck in project.decks):index+=1;deck_id=f"deck_{index}"
        super().__init__(f"Create Deck {index}");self.project=project;self.deck=Deck(deck_id,f"Deck {index}",index,float(base_z));self.on_change=on_change or (lambda:None);requested=set(object_ids);targets=[obj for obj in project.semantic_world.objects if obj.id in requested and display_kind(obj.kind) in EXTRUDABLE_KINDS and obj.footprint and EditableGeometryService().validate(obj).valid];self.old_objects={obj.id:deepcopy(obj) for obj in targets};self.new_objects={}
        for source in targets:
            obj=deepcopy(source);construction=inferred_construction(obj);obj.deck_id=deck_id;obj.base_z=float(base_z);obj.height=obj.height if obj.height>0 else preset(DEFAULT_HEIGHT_PRESET).value;obj.thickness=obj.thickness if obj.thickness>0 else (0 if construction=="VOID" else DEFAULT_WALL_THICKNESS);obj.construction="AUTO" if construction=="VOID" else construction;obj.properties=advance_authoring_properties(obj,"CREATE_DECK_AUTO_EXTRUSION",z_offset=0,extrusion_configured=True,extrusion_workflow="AUTO_ON_DECK_CREATE",height_preset=preset_for_height(obj.height).key);self.new_objects[obj.id]=obj
    def redo(self):
        if not any(deck.id==self.deck.id for deck in self.project.decks):self.project.add_deck(deepcopy(self.deck))
        for object_id,value in self.new_objects.items():obj=self.project.semantic_world.get(object_id);obj.__dict__.clear();obj.__dict__.update(deepcopy(value.__dict__))
        self.on_change()
    def undo(self):
        for object_id,value in self.old_objects.items():obj=self.project.semantic_world.get(object_id);obj.__dict__.clear();obj.__dict__.update(deepcopy(value.__dict__))
        if any(obj.deck_id==self.deck.id for obj in self.project.semantic_world.objects):raise ValueError("DECK_IN_USE")
        self.project.decks[:]=[deck for deck in self.project.decks if deck.id!=self.deck.id];self.on_change()

class SetDeckBaseZCommand(QUndoCommand):
    def __init__(self,project,deck_id,value,on_change=None):
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value):raise ValueError("DECK_BASE_Z_MUST_BE_FINITE")
        super().__init__(f"Set Deck Base Z — {deck_id}");self.project=project;self.deck_id=deck_id;self.deck=next(deck for deck in project.decks if deck.id==deck_id);self.old=float(self.deck.base_z);self.new=float(value);self.offsets={obj.id:z_offset(project,obj) for obj in project.semantic_world.objects if obj.deck_id==deck_id};self.on_change=on_change or (lambda:None)
    def _apply(self,value):
        self.deck.base_z=value
        for object_id,offset in self.offsets.items():self.project.semantic_world.get(object_id).base_z=value+offset
        self.on_change()
    def redo(self):self._apply(self.new)
    def undo(self):self._apply(self.old)
