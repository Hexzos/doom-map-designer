"""M14.3 non-destructive brush proposals and transactional selective commit."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import copy,json,re

from dmd.core.footprint import Footprint2D,Point2D
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room
from dmd.objects.solid import Solid
from dmd.project.authoring import AuthoringReadinessService,display_kind,import_for_object
from dmd.project.brush_safety import BrushSafetyService,SafetyStatus
from dmd.project.model import DMDProject,PhysicalObject,SemanticObject
from dmd.project.rebuild import DependencyAnalyzer,RebuildScope
from dmd.project.revisions import authoring_revision
from dmd.project.structural_safety import SealSafetyService
from dmd.project.validation import validate_project


class CommitScope(str,Enum):
    SELECTED="SELECTED"
    AFFECTED="AFFECTED"
    READY_OBJECTS="READY_OBJECTS"
    ENTIRE_IMPORT="ENTIRE_IMPORT"
    ALL="ALL"


class ProposalState(str,Enum):
    NEW="NEW";PRESERVED="PRESERVED";REPLACED="REPLACED";REMOVED="REMOVED";BLOCKED="BLOCKED";WARNING="WARNING"


@dataclass(frozen=True)
class ProposalDiagnostic:
    code:str;severity:str;object_id:str;message:str


@dataclass(frozen=True)
class ProposedPhysicalUnit:
    semantic_object_id:str
    rebuild_unit_id:str
    state:ProposalState
    physical_object:PhysicalObject|None
    authoring_revision:int
    construction:str
    deck_id:str
    diagnostics:tuple[ProposalDiagnostic,...]=()

    @property
    def brush_count(self):return len(self.physical_object.brushes) if self.physical_object else 0


@dataclass(frozen=True)
class BrushProposal:
    scope:CommitScope
    requested_ids:tuple[str,...]
    affected_ids:tuple[str,...]
    units:tuple[ProposedPhysicalUnit,...]
    preserved_physical_ids:tuple[str,...]
    replaced_physical_ids:tuple[str,...]
    diagnostics:tuple[ProposalDiagnostic,...]
    conflicts:tuple[str,...]
    opening_records:tuple[dict,...]=()

    @property
    def can_commit(self):return bool(self.units) and not self.conflicts and all(unit.state is not ProposalState.BLOCKED for unit in self.units)
    @property
    def proposed_brush_count(self):return sum(unit.brush_count for unit in self.units)


@dataclass(frozen=True)
class CommitResult:
    scope:CommitScope;semantic_ids:tuple[str,...];physical_ids:tuple[str,...]
    replaced_ids:tuple[str,...];preserved_ids:tuple[str,...];brush_count:int


def physical_fingerprint(value) -> str:
    objects=value if isinstance(value,(list,tuple)) else [value]
    data=[]
    for item in sorted(objects,key=lambda obj:obj.id):
        data.append({"id":item.id,"semantic_object_id":item.semantic_object_id,"import_session_id":item.import_session_id,
            "kind":item.kind,"properties":item.properties,"brushes":[{"material":brush.material,
            "planes":[[plane.a,plane.b,plane.c,plane.d] for plane in brush.planes]} for brush in item.brushes]})
    payload=json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False)
    return "sha256:"+sha256(payload.encode()).hexdigest()


class PhysicalCommitService:
    def propose(self,project:DMDProject,object_ids=(),scope=CommitScope.SELECTED,import_id=None)->BrushProposal:
        physical_snapshot=copy.deepcopy(project.physical_world);scope=CommitScope(scope);requested=tuple(sorted(set(object_ids)))
        ids=self._scope_ids(project,requested,scope,import_id)
        existing_by_semantic={item.semantic_object_id:item for item in project.physical_world.objects if item.semantic_object_id}
        conflicts=self._manual_conflicts(project,ids);units=[];diagnostics=[]
        generated,opening_records=self._generate_scope(project,ids)
        for object_id in ids:
            obj=project.semantic_world.get(object_id);unit=self._propose_unit(project,obj,object_id in existing_by_semantic,generated.get(object_id))
            units.append(unit);diagnostics.extend(unit.diagnostics)
        replaced=tuple(sorted(existing_by_semantic[value].id for value in ids if value in existing_by_semantic))
        affected_existing=set(replaced);preserved=tuple(sorted(item.id for item in project.physical_world.objects if item.id not in affected_existing))
        if project.physical_world!=physical_snapshot:raise RuntimeError("BRUSH_PROPOSAL_MUTATED_PHYSICAL_WORLD")
        return BrushProposal(scope,requested,ids,tuple(units),preserved,replaced,tuple(diagnostics),conflicts,opening_records)

    def commit(self,project:DMDProject,proposal:BrushProposal)->CommitResult:
        if not proposal.can_commit:raise ValueError("PHYSICAL_COMMIT_BLOCKED")
        staged=copy.deepcopy(project);ids=set(proposal.affected_ids)
        if self._manual_conflicts(staged,proposal.affected_ids):raise ValueError("REBUILD_CONFLICT")
        old=[item for item in staged.physical_world.objects if item.semantic_object_id in ids and item.properties.get("provenance")!="MANUAL_PHYSICAL"]
        old_ids={item.id for item in old};staged.physical_world.objects[:]=[item for item in staged.physical_world.objects if item.id not in old_ids]
        for semantic in staged.semantic_world.objects:
            semantic.generated_object_ids[:]=[value for value in semantic.generated_object_ids if value not in old_ids]
        for session in staged.imports:session.generated_object_ids[:]=[value for value in session.generated_object_ids if value not in old_ids]
        staged.physical_world.openings[:]=[item for item in staged.physical_world.openings if not ({item.get("source_semantic_id"),item.get("target_semantic_id")} & ids)]
        staged.physical_world.openings.extend(copy.deepcopy(proposal.opening_records))
        generated=[]
        for unit in proposal.units:
            if unit.physical_object is None:continue
            physical=copy.deepcopy(unit.physical_object);generated.append(physical);staged.physical_world.objects.append(physical)
            semantic=staged.semantic_world.get(unit.semantic_object_id);semantic.generated_object_ids.append(physical.id)
            semantic.properties["physical_revision"]=authoring_revision(semantic);semantic.properties["authoring_locked"]=True
            # Partial object commit intentionally does not advance/freeze the import
            # session. Per-object ownership and revisions are authoritative here.
        if len({item.id for item in staged.physical_world.objects})!=len(staged.physical_world.objects):raise ValueError("DUPLICATE_PHYSICAL_ID")
        validate_project(staged);project.__dict__.clear();project.__dict__.update(staged.__dict__)
        return CommitResult(proposal.scope,proposal.affected_ids,tuple(item.id for item in generated),tuple(sorted(old_ids)),proposal.preserved_physical_ids,sum(len(item.brushes) for item in generated))

    def _scope_ids(self,project,requested,scope,import_id):
        structural={obj.id for obj in project.semantic_world.objects if display_kind(obj.kind) in {"ROOM","CORRIDOR","SOLID"}}
        if scope is CommitScope.READY_OBJECTS:
            values={obj.id for obj in project.semantic_world.objects if obj.id in structural and not obj.generated_object_ids}
        elif scope is CommitScope.ENTIRE_IMPORT:
            if not import_id:raise ValueError("ENTIRE_IMPORT_REQUIRES_IMPORT")
            values=set(project.get_import(import_id).semantic_object_ids)&structural
        elif scope is CommitScope.ALL:values=structural
        elif scope is CommitScope.AFFECTED:values=set(DependencyAnalyzer().affected_ids(project,requested))&structural
        else:
            # Selected is safely expanded through structural dependencies.
            values=set(DependencyAnalyzer().affected_ids(project,requested))&structural
        return tuple(sorted(values))

    def _propose_unit(self,project,obj,replacing,generated_physical=None):
        diagnostics=[];readiness=AuthoringReadinessService().evaluate(project,obj);brush=BrushSafetyService().evaluate(project,obj);seal=SealSafetyService().evaluate(project,obj)
        if not readiness.ready:diagnostics.extend(ProposalDiagnostic(item.code,"ERROR",obj.id,item.message) for item in readiness.diagnostics)
        if brush.status is SafetyStatus.BLOCKED:diagnostics.extend(ProposalDiagnostic(item.code,item.severity,obj.id,item.message) for item in brush.diagnostics)
        if seal.status is SafetyStatus.BLOCKED:diagnostics.extend(ProposalDiagnostic(item.code,item.severity,obj.id,item.message) for item in seal.diagnostics)
        if brush.curves.present:diagnostics.append(ProposalDiagnostic("CURVE_PHYSICAL_APPROXIMATION_UNSUPPORTED","ERROR",obj.id,"Parametric Radius remains authoring-valid but cannot be physically committed without explicit approximation."))
        if diagnostics:return ProposedPhysicalUnit(obj.id,f"rebuild:{obj.id}",ProposalState.BLOCKED,None,authoring_revision(obj),obj.construction,obj.deck_id,tuple(diagnostics))
        try:
            physical=generated_physical or self._generate(obj);session=import_for_object(project,obj);physical.import_session_id=session.id if session else None
        except Exception as exc:
            diagnostic=ProposalDiagnostic("PHYSICAL_GENERATION_FAILED","ERROR",obj.id,str(exc));return ProposedPhysicalUnit(obj.id,f"rebuild:{obj.id}",ProposalState.BLOCKED,None,authoring_revision(obj),obj.construction,obj.deck_id,(diagnostic,))
        state=ProposalState.WARNING if brush.status is SafetyStatus.WARNING or seal.status is SafetyStatus.WARNING else ProposalState.REPLACED if replacing else ProposalState.NEW
        return ProposedPhysicalUnit(obj.id,f"rebuild:{obj.id}",state,physical,authoring_revision(obj),obj.construction,obj.deck_id,())

    @staticmethod
    def _generate(obj):
        footprint=Footprint2D(points=[Point2D(x,y) for x,y in obj.footprint]);material=obj.properties.get("material","_emptyname");kind=display_kind(obj.kind)
        common=dict(name=obj.name,footprint=footprint,z=obj.base_z,height=obj.height,deck_id=obj.deck_id)
        if kind=="ROOM":runtime=Room.from_footprint(**common,wall_thickness=obj.thickness,floor_thickness=obj.thickness,ceiling_thickness=obj.thickness,material=material);construction="HOLLOW"
        elif kind=="CORRIDOR":runtime=Corridor.from_footprint(**common,wall_thickness=obj.thickness,floor_thickness=obj.thickness,ceiling_thickness=obj.thickness,material=material);construction="HOLLOW"
        elif kind=="SOLID":runtime=Solid(**common,material=material);construction="SOLID"
        else:raise ValueError(f"UNSUPPORTED_PHYSICAL_KIND:{kind}")
        brushes=tuple(copy.deepcopy(runtime.generate_brushes()));safe=re.sub(r"[^A-Za-z0-9_.:-]","_",obj.id)
        physical_id=f"physical:generated:{safe}"
        return PhysicalObject(physical_id,obj.name,"BRUSH_GROUP",brushes,obj.id,
            None,{"provenance":"GENERATED_PHYSICAL","generator":"M14.3_EXISTING_BACKEND","structural_rebuild_unit_id":f"rebuild:{obj.id}","semantic_source_id":obj.id,"source_object_id":obj.source_object_id,"source_id":obj.source_id,"authoring_revision":authoring_revision(obj),"construction":construction,"deck_id":obj.deck_id,"base_z":obj.base_z,"brush_ids":[f"brush:{physical_id}:{index}" for index in range(len(brushes))]})

    def _generate_scope(self,project,ids):
        from dmd.core.level import Level
        from dmd.core.opening_planning import OpeningIntent,OpeningIntentMode,OpeningPlanner,OpeningType
        level=Level("physical_proposal",decks=copy.deepcopy(project.decks));by_name={};by_id={}
        for semantic in project.semantic_world.objects:
            if display_kind(semantic.kind) not in {"ROOM","CORRIDOR","SOLID"}:continue
            try:runtime=self._runtime(semantic)
            except Exception:continue
            by_name[runtime.name]=semantic
            by_id[semantic.id]=runtime
            if isinstance(runtime,Room):level.rooms.append(runtime)
            elif isinstance(runtime,Corridor):level.corridors.append(runtime)
            else:level.solids.append(runtime)
        planner=OpeningPlanner(level);records=[]
        for candidate in planner.discover(OpeningIntent("m14_5_auto",OpeningIntentMode.AUTO)):
            source,target=by_name.get(candidate.source_region),by_name.get(candidate.target_region)
            if not source or not target or not ({source.id,target.id}&set(ids)) or candidate.relationship.value!="TOUCHING" or not candidate.affected_walls:continue
            plan=planner.plan(OpeningIntent(candidate.candidate_id,OpeningIntentMode.EXPLICIT,OpeningType.PASSAGE,candidate.source_region,candidate.target_region),candidate)
            if not plan.can_commit:continue
            planner.commit(plan);records.append({"id":plan.plan_id,"candidate_id":candidate.candidate_id,"type":plan.opening_type.value,"source_semantic_id":source.id,"target_semantic_id":target.id,"source":candidate.source_region,"target":candidate.target_region,"width":plan.width,"height":plan.height})
        output={}
        for object_id in ids:
            semantic=project.semantic_world.get(object_id);runtime=by_id.get(object_id)
            if runtime is None:continue
            physical=self._physical_from_runtime(semantic,runtime);session=import_for_object(project,semantic);physical.import_session_id=session.id if session else None;output[object_id]=physical
        return output,tuple(sorted(records,key=lambda item:item["id"]))

    @staticmethod
    def _runtime(obj):
        footprint=Footprint2D(points=[Point2D(x,y) for x,y in obj.footprint]);material=obj.properties.get("material","_emptyname");kind=display_kind(obj.kind);common=dict(name=obj.name,footprint=footprint,z=obj.base_z,height=obj.height,deck_id=obj.deck_id);bounds=footprint.bounds;points=[(v.x,v.y) for v in footprint.vertices];rectangular=len(points)==4 and all(abs(a[0]-b[0])<1e-6 or abs(a[1]-b[1])<1e-6 for a,b in zip(points,points[1:]+points[:1]))
        if kind=="ROOM":
            if rectangular:return Room(obj.name,bounds.min_x,bounds.min_y,obj.base_z,bounds.width,bounds.depth,obj.height,wall_thickness=obj.thickness,floor_thickness=obj.thickness,ceiling_thickness=obj.thickness,material=material,deck_id=obj.deck_id)
            return Room.from_footprint(**common,wall_thickness=obj.thickness,floor_thickness=obj.thickness,ceiling_thickness=obj.thickness,material=material)
        if kind=="CORRIDOR":
            if rectangular:
                orientation="x" if bounds.width>=bounds.depth else "y";return Corridor(obj.name,bounds.min_x,bounds.min_y,obj.base_z,bounds.depth if orientation=="x" else bounds.width,bounds.width if orientation=="x" else bounds.depth,obj.height,wall_thickness=obj.thickness,floor_thickness=obj.thickness,ceiling_thickness=obj.thickness,material=material,orientation=orientation,deck_id=obj.deck_id)
            return Corridor.from_footprint(**common,wall_thickness=obj.thickness,floor_thickness=obj.thickness,ceiling_thickness=obj.thickness,material=material)
        if kind=="SOLID":return Solid(**common,material=material)
        raise ValueError(f"UNSUPPORTED_PHYSICAL_KIND:{kind}")

    @staticmethod
    def _physical_from_runtime(obj,runtime):
        brushes=tuple(copy.deepcopy(runtime.generate_brushes()));safe=re.sub(r"[^A-Za-z0-9_.:-]","_",obj.id);physical_id=f"physical:generated:{safe}";construction="SOLID" if isinstance(runtime,Solid) else "HOLLOW"
        return PhysicalObject(physical_id,obj.name,"BRUSH_GROUP",brushes,obj.id,None,{"provenance":"GENERATED_PHYSICAL","generator":"M14.3_EXISTING_BACKEND","structural_rebuild_unit_id":f"rebuild:{obj.id}","semantic_source_id":obj.id,"source_object_id":obj.source_object_id,"source_id":obj.source_id,"authoring_revision":authoring_revision(obj),"construction":construction,"deck_id":obj.deck_id,"base_z":obj.base_z,"brush_ids":[f"brush:{physical_id}:{index}" for index in range(len(brushes))]})

    @staticmethod
    def _manual_conflicts(project,ids):
        affected=set(ids);result=[]
        for item in project.physical_world.objects:
            if item.properties.get("provenance") not in {"MANUAL_PHYSICAL","GENERATED_MODIFIED"}:continue
            owners=set(item.properties.get("affected_semantic_ids",()))
            if item.semantic_object_id:owners.add(item.semantic_object_id)
            if owners&affected:result.append(item.id)
        return tuple(sorted(result))
