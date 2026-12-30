"""M14.3 non-destructive brush proposals and transactional selective commit."""

from __future__ import annotations

from dataclasses import dataclass,replace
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


class ProposalStaleError(RuntimeError):
    """The previewed proposal no longer describes the current project state."""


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
    project_id:str|None=None
    deck_id:str|None=None
    source_versions:tuple[tuple[str,int],...]=()
    configuration_hash:str|None=None
    semantic_resolution_version:str="M15.2B"
    append_only:bool=False
    generation_replacement_ids:tuple[str,...]=()
    structural_replacement_ids:tuple[str,...]=()
    structural_originals:tuple[tuple[str,str],...]=()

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

def proposal_configuration_hash(project,object_ids,deck_id=None):
    # A Deck proposal owns the complete configured Deck snapshot.  Including
    # every object on that Deck prevents a newly-added/configured object from
    # being silently omitted when an older preview is committed.
    source_ids=set(object_ids)
    if deck_id is not None:
        source_ids.update(obj.id for obj in project.semantic_world.objects if obj.deck_id==deck_id)
    records=[]
    for object_id in sorted(source_ids):
        obj=project.semantic_world.get(object_id);records.append((obj.id,obj.kind,obj.deck_id,obj.footprint,obj.base_z,obj.height,obj.thickness,obj.construction,authoring_revision(obj),obj.properties.get("extrusion_configured")))
    records.extend(r for r in project.semantic_world.relationships
                   if r.get("contract")=="LOCAL_PASSAGE_V1" and
                   source_ids.intersection((r.get("source_id"),r.get("target_id"))))
    payload=json.dumps([project.identity.id,deck_id,records,project.extensions.get("shared_boundary_policy","AUTO_OPTIMIZED")],sort_keys=True,separators=(",",":"),allow_nan=False)
    return "sha256:"+sha256(payload.encode()).hexdigest()


class PhysicalCommitService:
    def prepare_anchor(self, project, source, support, axis, degrees, offset, grid, reservations):
        from dmd.project.faces import anchored
        from dmd.project.xyz import extract
        from dmd.project.physical_editing import create_manual_block
        for face in (source, support):
            snap = face.selection
            if extract(project, [snap.keys[0][1]]) != snap or snap.source.read()['reference']:
                raise ValueError("Select native faces in the current document.")
        target, delta = anchored(project, source, support, axis, degrees, offset, grid, reservations)
        brush = target.pieces[0].to_brush()
        obj = create_manual_block("Anchored copy",target.bounds,material=brush.material)
        obj.brushes = (brush,)
        obj.properties['anchor_origin'] = dict(
            source=list(source.selection.keys[0]), support=list(support.selection.keys[0]),
            source_point=list(source.center), support_point=list(support.center),
            source_plane=[source.plane.a,source.plane.b,source.plane.c,source.plane.d], support_plane=[support.plane.a,support.plane.b,support.plane.c,support.plane.d],
            revision=source.selection.version, axis=axis, degrees=degrees, translation=list(delta),
            mapping="World surface state preserved", support_record=support.selection.source.read()['records'][0])
        staged = copy.deepcopy(project)
        staged.physical_world.objects.append(obj)
        validate_project(staged)
        kept = tuple(o.id for o in project.physical_world.objects)
        unit = ProposedPhysicalUnit(None,obj.id,ProposalState.NEW,obj,0,"MANUAL",None)
        proposal = BrushProposal(CommitScope.SELECTED,(),(),(unit,),kept,(),(),(),project_id=project.identity.id)
        return proposal, staged, CommitResult(CommitScope.SELECTED,(),(obj.id,),(),kept,1)

    def prepare_profile(self, project, snapshot, request, grid, reservations):
        from dmd.project.profiles import propose
        from dmd.project.physical_editing import create_manual_block
        target = propose(project, *request, grid, reservations)
        if target != snapshot:
            raise ValueError("Profile or project changed. Preview again.")
        brushes = tuple(piece.to_brush() for piece in target.pieces)
        obj = create_manual_block("Profile " + request[0].kind, target.bounds, material=brushes[0].material)
        obj.brushes = brushes
        obj.properties["brush_ids"] = [f"brush:{obj.id}:{i}" for i in range(len(brushes))]
        obj.properties["profile_origin"] = target.source.read()
        staged = copy.deepcopy(project)
        staged.physical_world.objects.append(obj)
        validate_project(staged)
        kept = tuple(o.id for o in project.physical_world.objects)
        unit = ProposedPhysicalUnit(None,obj.id,ProposalState.NEW,obj,0,"MANUAL",None)
        proposal = BrushProposal(CommitScope.SELECTED,(),(),(unit,),kept,(),(),(),project_id=project.identity.id)
        return proposal, staged, CommitResult(CommitScope.SELECTED,(),(obj.id,),(),kept,len(brushes))

    def prepare_xyz(self, project, selection, snapshot, request, grid, reservations):
        """Re-resolve exactly the same manual pieces at the document boundary."""
        from dmd.project.xyz import extract, validate_edit
        from dmd.project.physical_editing import PhysicalEditingService
        current = extract(project, selection)
        if current != snapshot:
            raise ValueError("Selection or project changed. Preview again.")
        if "vertex" in request:
            from dmd.project.profiles import reconstruct
            result = reconstruct(current, **request)
        elif "face" in request:
            from dmd.project.faces import displaced
            result = displaced(current, **request)
        else:
            result = current.transform(**request)
        validate_edit(project, current, result, grid, reservations)
        staged = copy.deepcopy(project)
        by_id = {obj.id:obj for obj in staged.physical_world.objects}
        changed = {}
        for (oid,_,index),piece in zip(current.keys,result.pieces,strict=True):
            brushes = changed.setdefault(oid,list(by_id[oid].brushes))
            brushes[index] = piece.to_brush()
        units = []
        for oid,brushes in changed.items():
            obj = by_id[oid]
            obj.brushes = tuple(brushes)
            obj.properties = PhysicalEditingService().mark_modified(obj,"XYZ")
            units.append(ProposedPhysicalUnit(None,oid,ProposalState.REPLACED,obj,0,"MANUAL",None))
        validate_project(staged)
        kept = tuple(k for k in by_id if k not in changed)
        proposal = BrushProposal(CommitScope.SELECTED,(),(),tuple(units),kept,tuple(changed),(),(),
                                 project_id=project.identity.id)
        receipt = CommitResult(CommitScope.SELECTED,(),tuple(changed),tuple(changed),kept,len(result.pieces))
        return proposal,staged,receipt

    def propose_generation(self,project,generation,current_context,replacement_ids=()):
        """Adapt validated generative candidates to the existing commit transaction.

        Called inside the document's serialized edit boundary, never queued as
        an independently authorized proposal. Does not reconstruct source shells.
        """
        from dataclasses import asdict
        from dmd.project.model import new_id
        from dmd.project.physical_editing import PlaneSolidService,PhysicalSafetyStatus,PhysicalProvenance
        from dmd.project.generation_regeneration import regeneration_set, installed_fingerprint
        replacement_ids=tuple(sorted(replacement_ids))
        if replacement_ids:
            confirmed,_=regeneration_set(project,replacement_ids)
            if confirmed!=replacement_ids:raise ValueError("REGENERATION_SET_MISMATCH")
        result=generation.result
        if not result.valid or not result.candidates:raise ValueError("GENERATION_NOT_VALID")
        if (project.identity.id,current_context.relevant_revision)!=(generation.origin.project_id,result.context_revision):
            raise ProposalStaleError("GENERATION_CONTEXT_STALE")
        if current_context.constraints.read().get('structural_replacement'):
            if replacement_ids:raise ValueError('STRUCTURE_REPLACEMENT_MODES_CONFLICT')
            from dmd.project.structural_replacement import prepare_structural_unit
            from dmd.project.generation_regeneration import installed_fingerprint
            unit=prepare_structural_unit(project,generation,current_context)
            group_id=unit.physical_object.id;owner=unit.semantic_object_id
            original=next(o for o in project.physical_world.objects if o.id==group_id)
            return BrushProposal(CommitScope.SELECTED,(owner,),(owner,),(unit,),
                tuple(o.id for o in project.physical_world.objects if o.id!=group_id),(group_id,),(),(),
                project_id=project.identity.id,deck_id=unit.deck_id,
                configuration_hash=proposal_configuration_hash(project,(owner,),unit.deck_id),append_only=True,
                structural_replacement_ids=(group_id,),structural_originals=((group_id,installed_fingerprint(original)),))
        groups={}
        for candidate in result.candidates:
            if len(candidate.sources)!=1:raise ValueError("GENERATION_REQUIRES_SINGLE_SEMANTIC_OWNER")
            owner=candidate.sources[0].semantic_id
            semantic=project.semantic_world.get(owner)
            if authoring_revision(semantic)!=candidate.sources[0].revision:raise ProposalStaleError("GENERATION_SOURCE_STALE")
            brush=candidate.to_brush()
            if PlaneSolidService().analyze(brush).status is PhysicalSafetyStatus.BLOCKED:raise ValueError("GENERATION_BRUSH_UNSAFE")
            groups.setdefault(owner,[]).append((candidate,brush))
        units=[]
        for owner,entries in sorted(groups.items()):
            source=project.semantic_world.get(owner);physical_id=new_id("physical")
            brush_ids=[f"brush:{physical_id}:{index}" for index in range(len(entries))]
            metadata={"proposal_id":generation.id,"generator_id":result.generator_id,"generator_version":result.generator_version,
                "seed":result.seed,"parameters":result.parameters.read(),"context_revision":result.context_revision,
                "sources":[asdict(s) for s in result.sources],"physical_id":physical_id,
                "scope":generation.origin.scope.value,"deck_id":generation.origin.deck.read()["id"],
                "requirements":asdict(generation.requirements),
                "candidates":[{"candidate_id":entry[0].id,"brush_id":brush_id} for entry,brush_id in zip(entries,brush_ids)]}
            properties={"provenance":PhysicalProvenance.GENERATED_PHYSICAL.value,"semantic_source_id":owner,
                "source_object_id":source.source_object_id,"deck_id":source.deck_id,"generator":result.generator_id,
                "generator_version":result.generator_version,"brush_ids":brush_ids,"brush_roles":["SOLID"]*len(entries),
                "generation":metadata,"internal_edit_locked":False}
            physical=PhysicalObject(physical_id,source.name+" · Generated", "BRUSH_GROUP",tuple(brush for _,brush in entries),owner,properties=properties)
            units.append(ProposedPhysicalUnit(owner,"rebuild:"+owner,ProposalState.NEW,physical,authoring_revision(source),"SOLID",source.deck_id))
        set_ids=sorted(u.physical_object.id for u in units)
        for unit in units:
            metadata=unit.physical_object.properties["generation"]
            metadata["set_physical_ids"]=set_ids
            metadata["installed_fingerprint"]=installed_fingerprint(unit.physical_object)
        ids=tuple(sorted(groups));deck_id=generation.origin.deck.read()["id"]
        return BrushProposal(CommitScope.SELECTED,ids,ids,tuple(units),tuple(sorted(o.id for o in project.physical_world.objects if o.id not in replacement_ids)),replacement_ids,(),(),
            project_id=project.identity.id,deck_id=deck_id,source_versions=tuple((value,authoring_revision(project.semantic_world.get(value))) for value in ids),
            configuration_hash=proposal_configuration_hash(project,ids,deck_id),append_only=True,generation_replacement_ids=replacement_ids)

    @staticmethod
    def _resolved_construction(obj):
        kind=display_kind(obj.kind)
        if kind=="VOID":return "VOID"
        if obj.construction in {"HOLLOW","SOLID"}:return obj.construction
        return "SOLID" if kind=="SOLID" else "HOLLOW"

    def propose(self,project:DMDProject,object_ids=(),scope=CommitScope.SELECTED,import_id=None)->BrushProposal:
        from dmd.project.performance import performance_stage
        with performance_stage("proposal",input_count=len(tuple(object_ids))):return self._propose(project,object_ids,scope,import_id)
    def _propose(self,project:DMDProject,object_ids=(),scope=CommitScope.SELECTED,import_id=None)->BrushProposal:
        if not project.extensions.get("semantic_spatial_resolved_runtime"):
            from dmd.project.semantic_spatial import SemanticSpatialResolver
            resolution_project=project
            requested_scope=tuple(sorted(set(object_ids)))
            if CommitScope(scope) is CommitScope.SELECTED and requested_scope:
                resolution_project=copy.deepcopy(project);requested_set=set(requested_scope);resolution_project.semantic_world.objects[:]=[obj for obj in resolution_project.semantic_world.objects if display_kind(obj.kind)!="REFERENCE" or obj.id in requested_set]
            resolution=SemanticSpatialResolver().resolve(resolution_project)
            if resolution.unresolved_references:
                diagnostics=tuple(ProposalDiagnostic("UNRESOLVED_REFERENCE","ERROR",value,"Reference requires semantic assignment before physical generation.") for value in resolution.unresolved_references)
                return BrushProposal(CommitScope(scope),tuple(sorted(set(object_ids))),(),(),tuple(item.id for item in project.physical_world.objects),(),diagnostics,tuple(f"UNRESOLVED_REFERENCE:{value}" for value in resolution.unresolved_references),())
            by_owner={}
            for region in resolution.regions:
                if region.owner_id:by_owner.setdefault(region.owner_id,[]).append(region)
            unsupported=tuple(sorted(owner for owner,regions in by_owner.items() if len(regions)!=1))
            if unsupported:
                diagnostics=tuple(ProposalDiagnostic("RESOLVED_MULTI_REGION_SAFE_LIMITATION","ERROR",value,"Resolved source currently produces multiple disjoint construction regions.") for value in unsupported)
                return BrushProposal(CommitScope(scope),tuple(sorted(set(object_ids))),(),(),tuple(item.id for item in project.physical_world.objects),(),diagnostics,tuple(f"RESOLVED_MULTI_REGION:{value}" for value in unsupported),())
            staged=copy.deepcopy(resolution_project)
            resolved_owners={region.owner_id for region in resolution.regions if region.owner_id}
            preserve_double=project.extensions.get("shared_boundary_policy")=="PRESERVE_DOUBLE_WALL"
            suppressed_owners=set() if preserve_double else {
                relation.second_id if relation.second_id>relation.first_id else relation.first_id
                for relation in resolution.relationships
                if relation.relationship.value=="EXACT_OVERLAP"
            }
            for obj in staged.semantic_world.objects:
                # Only an explicit resolver decision may suppress a semantic
                # source. Invalid/unresolved geometry must continue into the
                # proposal audit so it becomes BLOCKED transactionally.
                if obj.id in suppressed_owners and obj.id not in resolved_owners:
                    obj.properties["resolved_construction_suppressed"]=True
            for owner,regions in by_owner.items():
                obj=staged.semantic_world.get(owner);region=regions[0];obj.footprint=region.footprint;obj.base_z=region.base_z;obj.height=region.height;obj.properties["resolved_construction_provenance"]={"resolver":"M14.13_SEMANTIC_SPATIAL","source_ids":list(region.source_ids),"derivation":region.derivation_type,"source_fingerprint":resolution.source_fingerprint}
            staged.extensions["semantic_spatial_resolved_runtime"]=True
            from dmd.project.boundary_connections import BoundaryConnectionService
            BoundaryConnectionService().refresh_project(staged)
            from .adaptive import diagonal_intents
            staged.semantic_world.relationships.extend(list(diagonal_intents(staged.semantic_world)))
            proposal=self.propose(staged,object_ids,scope,import_id);source_ids=proposal.affected_ids or tuple(sorted(set(object_ids)));return replace(proposal,project_id=project.identity.id,deck_id=next((project.semantic_world.get(value).deck_id for value in source_ids),None),source_versions=tuple((value,authoring_revision(project.semantic_world.get(value))) for value in source_ids),configuration_hash=proposal_configuration_hash(project,source_ids,next((project.semantic_world.get(value).deck_id for value in source_ids),None)))
        physical_snapshot=copy.deepcopy(project.physical_world);scope=CommitScope(scope);requested=tuple(sorted(set(object_ids)))
        ids=self._scope_ids(project,requested,scope,import_id)
        existing_by_semantic={item.semantic_object_id:item for item in project.physical_world.objects if item.semantic_object_id}
        conflicts=self._manual_conflicts(project,ids);units=[];diagnostics=[]
        try:
            generated,opening_records=self._generate_scope(project,ids)
        except ValueError as exc:
            if not any(r.get('contract')=='LOCAL_PASSAGE_V1' for r in project.semantic_world.relationships):
                raise
            diagnostic=ProposalDiagnostic("PASSAGE_INVALID","ERROR",next(iter(ids),""),str(exc))
            return BrushProposal(scope,requested,ids,(),tuple(p.id for p in physical_snapshot.objects),(),(diagnostic,),("PASSAGE_INVALID",),())
        readiness_service=AuthoringReadinessService();readiness={item.object_id:item for item in readiness_service.evaluate_many(project,[project.semantic_world.get(value) for value in ids])}
        for object_id in ids:
            obj=project.semantic_world.get(object_id);unit=self._propose_unit(project,obj,object_id in existing_by_semantic,generated.get(object_id),readiness.get(object_id))
            units.append(unit);diagnostics.extend(unit.diagnostics)
        replaced=tuple(sorted(existing_by_semantic[value].id for value in ids if value in existing_by_semantic))
        affected_existing=set(replaced);preserved=tuple(sorted(item.id for item in project.physical_world.objects if item.id not in affected_existing))
        if project.physical_world!=physical_snapshot:raise RuntimeError("BRUSH_PROPOSAL_MUTATED_PHYSICAL_WORLD")
        deck_id=next((project.semantic_world.get(value).deck_id for value in ids),None);return BrushProposal(scope,requested,ids,tuple(units),preserved,replaced,tuple(diagnostics),conflicts,opening_records,project.identity.id,deck_id,tuple((value,authoring_revision(project.semantic_world.get(value))) for value in ids),proposal_configuration_hash(project,ids,deck_id))

    def commit(self,project:DMDProject,proposal:BrushProposal)->CommitResult:
        from dmd.project.performance import performance_stage
        with performance_stage("commit",input_count=len(proposal.units)):return self._commit(project,proposal)
    def _commit(self,project:DMDProject,proposal:BrushProposal)->CommitResult:
        if not proposal.can_commit:raise ValueError("PHYSICAL_COMMIT_BLOCKED")
        if proposal.project_id and proposal.project_id!=project.identity.id:raise ProposalStaleError("PREVIEW_STALE:PROJECT_CHANGED")
        if proposal.configuration_hash and proposal.configuration_hash!=proposal_configuration_hash(project,proposal.affected_ids,proposal.deck_id):raise ProposalStaleError("PREVIEW_STALE:SOURCE_OR_CONFIGURATION_CHANGED")
        staged=copy.deepcopy(project);ids=set(proposal.affected_ids)
        for item in staged.physical_world.objects:
            if item.properties.get("room_pair_edit") and (
                    (not proposal.append_only and item.semantic_object_id in ids) or
                    item.id in proposal.structural_replacement_ids+proposal.generation_replacement_ids):
                raise ValueError("Undo the room edit before rebuilding its geometry.")
        if proposal.structural_replacement_ids:
            from dmd.project.generation_regeneration import installed_fingerprint
            originals={o.id:installed_fingerprint(o) for o in staged.physical_world.objects}
            if any(originals.get(i)!=fingerprint for i,fingerprint in proposal.structural_originals):
                raise ProposalStaleError('STRUCTURE_CONTENT_STALE')
        if not proposal.append_only and self._manual_conflicts(staged,proposal.affected_ids):raise ValueError("REBUILD_CONFLICT")
        if proposal.generation_replacement_ids:
            from dmd.project.generation_regeneration import regeneration_set
            confirmed,_=regeneration_set(staged,proposal.generation_replacement_ids)
            if confirmed!=proposal.generation_replacement_ids:raise ValueError("REGENERATION_SET_MISMATCH")
        old=[o for o in staged.physical_world.objects if o.id in proposal.generation_replacement_ids+proposal.structural_replacement_ids] if proposal.append_only else [item for item in staged.physical_world.objects if item.semantic_object_id in ids and item.properties.get("provenance")!="MANUAL_PHYSICAL"]
        old_ids={item.id for item in old};staged.physical_world.objects[:]=[item for item in staged.physical_world.objects if item.id not in old_ids]
        removed_links=old_ids-set(proposal.structural_replacement_ids)
        for semantic in staged.semantic_world.objects:
            semantic.generated_object_ids[:]=[value for value in semantic.generated_object_ids if value not in removed_links]
        for session in staged.imports:session.generated_object_ids[:]=[value for value in session.generated_object_ids if value not in removed_links]
        if not proposal.append_only:staged.physical_world.openings[:]=[item for item in staged.physical_world.openings if not ({item.get("source_semantic_id"),item.get("target_semantic_id")} & ids)]
        staged.physical_world.openings.extend(copy.deepcopy(proposal.opening_records))
        reservation_key="org.doom-map-designer.void-reservations-v1";reservations=[item for item in staged.physical_world.extensions.get(reservation_key,[]) if proposal.append_only or item.get("semantic_object_id") not in ids]
        generated=[]
        for unit in proposal.units:
            if unit.physical_object is None:continue
            physical=copy.deepcopy(unit.physical_object);generated.append(physical);staged.physical_world.objects.append(physical)
            semantic=staged.semantic_world.get(unit.semantic_object_id)
            if physical.id not in semantic.generated_object_ids:semantic.generated_object_ids.append(physical.id)
            if not proposal.append_only:
                semantic.properties["physical_revision"]=authoring_revision(semantic);semantic.properties["authoring_locked"]=True
            if physical.kind=="VOID_RESERVATION":reservations.append({"semantic_object_id":semantic.id,"physical_object_id":physical.id,"deck_id":semantic.deck_id,"base_z":semantic.base_z,"height":semantic.height,"footprint":[list(point) for point in semantic.footprint],"behavior":"EXCLUDE_PHYSICAL_OCCUPANCY"})
            # Partial object commit intentionally does not advance/freeze the import
            # session. Per-object ownership and revisions are authoritative here.
        if not proposal.append_only:
            if reservations:staged.physical_world.extensions[reservation_key]=sorted(reservations,key=lambda item:item["semantic_object_id"])
            else:staged.physical_world.extensions.pop(reservation_key,None)
        if len({item.id for item in staged.physical_world.objects})!=len(staged.physical_world.objects):raise ValueError("DUPLICATE_PHYSICAL_ID")
        if proposal.structural_replacement_ids:
            positions={o.id:i for i,o in enumerate(project.physical_world.objects)}
            staged.physical_world.objects.sort(key=lambda o:positions[o.id])
        validate_project(staged);project.__dict__.clear();project.__dict__.update(staged.__dict__)
        return CommitResult(proposal.scope,proposal.affected_ids,tuple(item.id for item in generated),tuple(sorted(old_ids)),proposal.preserved_physical_ids,sum(len(item.brushes) for item in generated))

    def _scope_ids(self,project,requested,scope,import_id):
        structural={obj.id for obj in project.semantic_world.objects if display_kind(obj.kind) in {"ROOM","CORRIDOR","SOLID","VOID"}}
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
        return tuple(sorted(value for value in values if not project.semantic_world.get(value).properties.get("resolved_construction_suppressed")))

    def _propose_unit(self,project,obj,replacing,generated_physical=None,readiness=None):
        diagnostics=[];readiness=readiness or AuthoringReadinessService().evaluate(project,obj)
        try:safety_object=PhysicalCommitService._derived_object(obj)
        except ValueError as exc:
            code=str(exc).split(":",1)[0] or "CURVE_APPROXIMATION_UNSAFE"
            diagnostic=ProposalDiagnostic(code,"ERROR",obj.id,str(exc));return ProposedPhysicalUnit(obj.id,f"rebuild:{obj.id}",ProposalState.BLOCKED,None,authoring_revision(obj),obj.construction,obj.deck_id,(diagnostic,))
        brush=BrushSafetyService().evaluate(project,safety_object);seal=SealSafetyService().evaluate(project,safety_object)
        if not readiness.ready:diagnostics.extend(ProposalDiagnostic(item.code,"ERROR",obj.id,item.message) for item in readiness.diagnostics)
        if brush.status is SafetyStatus.BLOCKED:diagnostics.extend(ProposalDiagnostic(item.code,item.severity,obj.id,item.message) for item in brush.diagnostics)
        if seal.status is SafetyStatus.BLOCKED:diagnostics.extend(ProposalDiagnostic(item.code,item.severity,obj.id,item.message) for item in seal.diagnostics)
        if diagnostics:return ProposedPhysicalUnit(obj.id,f"rebuild:{obj.id}",ProposalState.BLOCKED,None,authoring_revision(obj),obj.construction,obj.deck_id,tuple(diagnostics))
        try:
            physical=generated_physical or self._generate(obj);self._apply_semantic_identity(project,obj,physical);self._validate_generated_physical(physical);session=import_for_object(project,obj);physical.import_session_id=session.id if session else None;self._run_coprocessor_audit(project,obj,physical)
        except Exception as exc:
            try:
                mode=project.extensions.get("m14_15_coprocessor_mode","AUDIT")
                if mode not in {"REPAIR","AUTO"}:raise
                physical=self._generate_rectilinear_repair(obj,exc);session=import_for_object(project,obj);physical.import_session_id=session.id if session else None
            except Exception as repair_exc:
                diagnostic=ProposalDiagnostic("PHYSICAL_GENERATION_FAILED","ERROR",obj.id,f"{exc}; coprocessor={repair_exc}");return ProposedPhysicalUnit(obj.id,f"rebuild:{obj.id}",ProposalState.BLOCKED,None,authoring_revision(obj),obj.construction,obj.deck_id,(diagnostic,))
        state=ProposalState.WARNING if brush.status is SafetyStatus.WARNING or seal.status is SafetyStatus.WARNING else ProposalState.REPLACED if replacing else ProposalState.NEW
        return ProposedPhysicalUnit(obj.id,f"rebuild:{obj.id}",state,physical,authoring_revision(obj),obj.construction,obj.deck_id,())

    @staticmethod
    def _apply_semantic_identity(project,obj,physical):
        from dmd.project.semantic_identity import effective_semantic_name
        peers=[item for item in project.semantic_world.objects if display_kind(item.kind)==display_kind(obj.kind) and item.id<=obj.id];name=effective_semantic_name(obj,len(peers));physical.name=name;physical.semantic_object_id=obj.id;physical.properties.update({"semantic_owner":obj.id,"semantic_source_id":obj.id,"semantic_kind":display_kind(obj.kind),"semantic_display_name":name,"generated_group_id":physical.id})

    @staticmethod
    def _generate_rectilinear_repair(obj,native_error):
        from dmd.project.coprocessor import FidelityAnalyzer,GeometryRiskAnalyzer,RectilinearRepairBuilder
        construction=PhysicalCommitService._resolved_construction(obj);brushes,roles=RectilinearRepairBuilder().build(tuple(obj.footprint),obj.base_z,obj.height,obj.thickness,construction,obj.properties.get("material","_emptyname"));physical=PhysicalObject("",obj.name,"BRUSH_GROUP",brushes,obj.id);PhysicalCommitService._validate_generated_physical(physical);risks=GeometryRiskAnalyzer().analyze(tuple(obj.footprint),str(obj.properties.get("geometry_origin","UNKNOWN")));fidelity=FidelityAnalyzer().analyze(tuple(obj.footprint),tuple(obj.footprint));safe=re.sub(r"[^A-Za-z0-9_.:-]","_",obj.id);physical_id=f"physical:generated:{safe}";physical.id=physical_id;physical.properties={"provenance":"GENERATED_PHYSICAL","generator":"M14.15_COPROCESSOR_REPAIR","structural_rebuild_unit_id":f"rebuild:{obj.id}","semantic_source_id":obj.id,"semantic_owner":obj.id,"source_object_id":obj.source_object_id,"source_id":obj.source_id,"authoring_revision":authoring_revision(obj),"construction":construction,"construction_strategy":construction,"physical_geometry_type":"SOLID_BRUSHES","deck_id":obj.deck_id,"base_z":obj.base_z,"brush_ids":[f"brush:{physical_id}:{index}" for index in range(len(brushes))],"brush_roles":list(roles),"internal_edit_locked":True,"component_unlocked_ids":[],"advanced_unlocked_ids":[],"physical_group_state":"GENERATED_CURRENT","boundary_authority":{"authority":"CLOSED_SEMANTIC_BOUNDARY","source_geometry_mutated":False,"records":[]},"m14_15_coprocessor":{"mode":"REPAIR","status":"IMPROVED","selected_strategy":"COPROCESSOR_FALLBACK","primary_result":"FAILED_NATIVE_GENERATION_OR_PHYSICAL_SAFETY","native_failure":str(native_error),"repair":"EXACT_RECTILINEAR_DECOMPOSITION","risk_before":[item.category.value for item in risks],"risk_after":[item.category.value for item in risks],"fidelity":fidelity.__dict__,"source_geometry_mutated":False}};return physical

    @staticmethod
    def _validate_generated_physical(physical):
        from dmd.project.physical_editing import PhysicalSafetyStatus,PlaneSolidService
        from dmd.project.performance import performance_stage
        service=PlaneSolidService()
        with performance_stage("brush_safety",input_count=len(physical.brushes)):
            for index,brush in enumerate(physical.brushes):
                report=service.analyze(brush)
                if report.status is PhysicalSafetyStatus.BLOCKED:raise ValueError(f"NATIVE_PHYSICAL_SAFETY:{index}:{report.code}")

    @staticmethod
    def _run_coprocessor_audit(project,obj,physical):
        from dmd.project.coprocessor import BrushCoprocessor,CoprocessorContext,CoprocessorMode,GeometryComplexityAnalyzer,PrimaryStrategyReport
        mode=CoprocessorMode(project.extensions.get("m14_15_coprocessor_mode",CoprocessorMode.AUDIT.value));relationships=sum(obj.id in {item.get("source_id"),item.get("target_id")} for item in project.semantic_world.relationships);complexity=GeometryComplexityAnalyzer().analyze(obj.footprint,relationship_count=relationships);provenance=str(obj.properties.get("geometry_origin","UNKNOWN"));roles=tuple(physical.properties.get("brush_roles",()));context=CoprocessorContext(f"region:{obj.id}",display_kind(obj.kind),tuple(obj.footprint),obj.base_z,obj.height,obj.thickness,obj.thickness,obj.thickness,provenance,complexity,PrimaryStrategyReport(True,len(physical.brushes),roles),dict(obj.properties));result=BrushCoprocessor().process(context,mode);physical.properties["m14_15_coprocessor"]={"mode":mode.value,"status":result.status.value,"selected_strategy":result.strategy_selected.value,"complexity":result.complexity.classification.value,"native_brushes":len(physical.brushes),"candidate_brushes":len(result.candidates),"fidelity":result.as_dict()["fidelity"],"warnings":list(result.warnings),"capability_requests":[item.type.value for item in result.capability_requests],"source_geometry_mutated":False}

    @staticmethod
    def _shell_roles(shell, brushes):
        if shell is None:
            return ["SOLID"] * len(brushes)
        # Same order as StructuralShell.generate_brushes, including concave slabs.
        return (["FLOOR"] * len(shell.floor_brushes) + ["CEILING"] * len(shell.ceiling_brushes)
                + [f"WALL_{i+1:02d}" for i in range(len(shell.wall_brushes))])

    @staticmethod
    def _generate(obj):
        derived=PhysicalCommitService._curve_derivation(obj);footprint=Footprint2D(points=[Point2D(x,y) for x,y in derived.footprint]);material=obj.properties.get("material","_emptyname");kind=display_kind(obj.kind)
        if kind=="VOID":
            safe=re.sub(r"[^A-Za-z0-9_.:-]","_",obj.id);physical_id=f"physical:reservation:{safe}"
            return PhysicalObject(physical_id,obj.name,"VOID_RESERVATION",(),obj.id,None,{"provenance":"GENERATED_PHYSICAL","generator":"M14.10.1_SEMANTIC_PHYSICAL","structural_rebuild_unit_id":f"rebuild:{obj.id}","semantic_source_id":obj.id,"source_object_id":obj.source_object_id,"source_id":obj.source_id,"authoring_revision":authoring_revision(obj),"construction":"VOID","deck_id":obj.deck_id,"base_z":obj.base_z,"height":obj.height,"footprint":[list(point) for point in obj.footprint],"reservation_behavior":"EXCLUDE_PHYSICAL_OCCUPANCY","brush_ids":[]})
        common=dict(name=obj.name,footprint=footprint,z=obj.base_z,height=obj.height,deck_id=obj.deck_id);construction=PhysicalCommitService._resolved_construction(obj)
        if construction=="SOLID":runtime=Solid(**common,material=material)
        elif construction=="HOLLOW" and kind=="CORRIDOR":runtime=Corridor.from_footprint(**common,wall_thickness=obj.thickness,floor_thickness=obj.thickness,ceiling_thickness=obj.thickness,material=material)
        elif construction=="HOLLOW":runtime=Room.from_footprint(**common,wall_thickness=obj.thickness,floor_thickness=obj.thickness,ceiling_thickness=obj.thickness,material=material)
        else:raise ValueError(f"UNSUPPORTED_PHYSICAL_KIND:{kind}")
        shell = runtime.generate_shell() if construction=="HOLLOW" else None
        brushes=tuple(copy.deepcopy((shell or runtime).generate_brushes()));safe=re.sub(r"[^A-Za-z0-9_.:-]","_",obj.id)
        physical_id=f"physical:generated:{safe}"
        physical=PhysicalObject(physical_id,obj.name,"BRUSH_GROUP",brushes,obj.id,
            None,{"provenance":"GENERATED_PHYSICAL","generator":"M14.3_EXISTING_BACKEND","structural_rebuild_unit_id":f"rebuild:{obj.id}","semantic_source_id":obj.id,"source_object_id":obj.source_object_id,"source_id":obj.source_id,"authoring_revision":authoring_revision(obj),"construction":construction,"deck_id":obj.deck_id,"base_z":obj.base_z,"brush_ids":[f"brush:{physical_id}:{index}" for index in range(len(brushes))],"brush_roles":PhysicalCommitService._shell_roles(shell,brushes),"internal_edit_locked":True,"component_unlocked_ids":[],"advanced_unlocked_ids":[],"physical_group_state":"GENERATED_CURRENT"})
        if derived.method!="LINEAR_SOURCE":physical.properties["curve_approximation"]=derived.as_metadata()
        return physical

    @staticmethod
    def _curve_derivation(obj):
        from dmd.project.map_curve_approximation import MapCurveApproximationService
        return MapCurveApproximationService().derive(obj)

    @staticmethod
    def _derived_object(obj):
        derived=PhysicalCommitService._curve_derivation(obj)
        if derived.method=="LINEAR_SOURCE":return obj
        candidate=copy.deepcopy(obj);candidate.footprint=derived.footprint
        # The candidate is an internal linear representation. It must not be
        # reclassified as curved by Brush Safety.
        for key in ("curve_representation","corner_radius_segments","curve_segments","radius","curve_approximation_profile"):
            candidate.properties.pop(key,None)
        return candidate

    def _generate_scope(self,project,ids):
        from dmd.project.performance import performance_stage
        with performance_stage("extrusion",input_count=len(ids)):return self._generate_scope_impl(project,ids)
    def _generate_scope_impl(self,project,ids):
        from dmd.core.level import Level
        from dmd.core.opening_planning import OpeningCandidate,OpeningDiagnostic,OpeningIntent,OpeningIntentMode,OpeningPlanner,OpeningRelationship,OpeningType,WallTarget
        from dmd.objects.opening import WallSide
        from dmd.project.boundary_connections import BoundaryConnectionService,BoundaryConnectionState
        level=Level("physical_proposal",decks=copy.deepcopy(project.decks));by_name={};by_id={}
        for semantic in project.semantic_world.objects:
            if display_kind(semantic.kind) not in {"ROOM","CORRIDOR","SOLID"}:continue
            try:runtime=self._runtime(semantic)
            except Exception:continue
            # OpeningPlanner addresses regions by ``name``. Display names are
            # intentionally non-unique (SVG references commonly all begin as
            # "DMD Reference"), so using them here aliases unrelated rooms and
            # sends bilateral cuts to whichever object was indexed last.
            # Persistent semantic IDs are the planning identity; exported and
            # visible names remain untouched on the resulting PhysicalObject.
            runtime.name=semantic.id;by_name[runtime.name]=semantic
            by_id[semantic.id]=runtime
            if isinstance(runtime,Room):level.rooms.append(runtime)
            elif isinstance(runtime,Corridor):level.corridors.append(runtime)
            else:level.solids.append(runtime)
        # Exact semantic connectors are flush edge-to-edge junctions. They use
        # the complete shared segment; reserving a generic corner clearance
        # would leave visible jamb/notch fragments at straight Room↔Corridor
        # terminations.
        planner=OpeningPlanner(level,corner_clearance=0);records=[];candidates=[];v2_pairs=set();corridor_cuts={}
        objects={obj.id:obj for obj in project.semantic_world.objects}
        # Authored curves remain untouched. Physical topology must nevertheless
        # use the same safe derived bevel footprint as runtime validation;
        # otherwise the resolver reintroduces every sampled curve segment as a
        # tiny wall and can create hairline seams between adjacent brushes.
        construction_objects={}
        for object_id,obj in objects.items():
            try:construction_objects[object_id]=self._derived_object(obj)
            except ValueError:
                # Proposal diagnostics own rejection of unsafe curves. Keep
                # generation non-throwing so callers receive that structured
                # diagnostic instead of an implementation exception.
                construction_objects[object_id]=copy.deepcopy(obj)
        construction_project=copy.deepcopy(project)
        construction_project.semantic_world.objects=[construction_objects[obj.id] for obj in project.semantic_world.objects]
        # Resolve semantic relationships before any HOLLOW shell sees raw,
        # overlapping Corridors. Components retain per-source ownership while
        # floors are partitioned and only the union exterior emits walls.
        from dmd.project.semantic_spatial import SemanticSpatialResolver,SharedBoundaryPolicy,SpatialRelationship
        from dmd.project.resolved_construction import build_resolved_corridor_shell,build_resolved_room_shell,resolve_corridor_component,resolve_room_partitions
        spatial=SemanticSpatialResolver().resolve(construction_project);corridor_ids={obj.id for obj in construction_project.semantic_world.objects if display_kind(obj.kind)=="CORRIDOR"};graph={value:set() for value in corridor_ids}
        preserve_double=project.extensions.get("shared_boundary_policy")==SharedBoundaryPolicy.PRESERVE_DOUBLE_WALL.value
        for relation in spatial.relationships:
            if preserve_double:continue
            if relation.relationship in {SpatialRelationship.MERGED_REGION,SpatialRelationship.EXACT_OVERLAP} and relation.first_id in graph and relation.second_id in graph:graph[relation.first_id].add(relation.second_id);graph[relation.second_id].add(relation.first_id)
        components=[];pending=set(graph)
        while pending:
            root=min(pending);stack=[root];component=set()
            while stack:
                value=stack.pop()
                if value in component:continue
                component.add(value);stack.extend(graph[value]-component)
            pending-=component;components.append(component)
        authoritative_rooms={value:[] for value in corridor_ids}
        for relation in spatial.relationships:
            if relation.relationship is not SpatialRelationship.AUTHORITATIVE_BOUNDARY:continue
            first,second=construction_objects.get(relation.first_id),construction_objects.get(relation.second_id)
            if not first or not second:continue
            corridor=first if display_kind(first.kind)=="CORRIDOR" else second;room=second if corridor is first else first
            if corridor.id in authoritative_rooms and display_kind(room.kind)=="ROOM":authoritative_rooms[corridor.id].append(tuple(room.footprint))
        resolved_corridors={}
        for component in components:resolved_corridors.update(resolve_corridor_component([construction_objects[value] for value in sorted(component)],authoritative_rooms))
        rooms=[obj for obj in construction_project.semantic_world.objects if display_kind(obj.kind)=="ROOM"];resolved_rooms=resolve_room_partitions(rooms,spatial.boundary_intervals) if any(value.relationship is SpatialRelationship.PRESERVE_PARTITIONS for value in spatial.boundary_intervals) else {}
        from .adaptive import CONTRACT, passage, cut_shell
        local = {}
        for rel in project.semantic_world.relationships:
            if rel.get('contract') != CONTRACT:
                continue
            pair = frozenset((rel['source_id'],rel['target_id']))
            if not pair.intersection(ids):
                continue
            if not pair.issubset(ids):
                raise ValueError('Extrude both sides of the adaptive passage together.')
            cutter,record = passage(construction_objects[rel['target_id']],construction_objects[rel['source_id']],rel)
            records.append(record)
            for key in pair:
                local.setdefault(key,[]).append(cutter)
            v2_pairs.add(pair)
        for relation in project.semantic_world.relationships:
            if frozenset((relation.get("source_id"),relation.get("target_id"))) in v2_pairs and relation.get("source_id") in local:
                continue
            v2=relation.get("contract")=="SVG_AUTHORING_V2" and relation.get("relationship")=="EXACT" and relation.get("opening_eligible")
            legacy=relation.get("kind")=="OPENING_BOUNDARY" and relation.get("relationship") in {"TOUCHING","EXACT"}
            if not (v2 or legacy):continue
            source,target=objects.get(relation.get("source_id")),objects.get(relation.get("target_id"))
            if not source or not target:continue
            connection=BoundaryConnectionService().analyze_pair(source,target,BoundaryConnectionService()._mapping(project,source,target))
            if connection.state is not BoundaryConnectionState.EXACT or not connection.shared_segment:continue
            (x0,y0),(x1,y1)=connection.shared_segment;axis="x" if abs(x0-x1)<1e-6 else "y";coordinate=x0 if axis=="x" else y0;lo,hi=sorted((y0,y1) if axis=="x" else (x0,x1));walls=[];orientation=None
            for semantic in (source,target):
                if display_kind(semantic.kind)!="ROOM":continue
                bounds=Footprint2D(points=[Point2D(x,y) for x,y in semantic.footprint]).bounds
                side=(WallSide.WEST if abs(coordinate-bounds.min_x)<1e-6 else WallSide.EAST) if axis=="x" else (WallSide.SOUTH if abs(coordinate-bounds.min_y)<1e-6 else WallSide.NORTH)
                walls.append(WallTarget(semantic.id,side));orientation=orientation or side
            z0=max(source.base_z,target.base_z);z1=min(source.base_z+source.height,target.base_z+target.height);center=(coordinate,(lo+hi)/2) if axis=="x" else ((lo+hi)/2,coordinate)
            candidates.append(OpeningCandidate(f"candidate:{source.id}->{target.id}",source.id,target.id,OpeningRelationship.TOUCHING,axis,coordinate,lo,hi,center,orientation,hi-lo,(z0,z1) if z1>z0 else None,tuple(OpeningType),tuple(walls),"HIGH","SVG_AUTHORING_V2",(OpeningDiagnostic("OPENING_CANDIDATE_FOUND","Exact semantic shared boundary found"),)))
            v2_pairs.add(frozenset((source.id,target.id)))
        candidates.extend(candidate for candidate in planner.discover(OpeningIntent("m14_5_auto",OpeningIntentMode.AUTO)) if frozenset((candidate.source_region,candidate.target_region)) not in v2_pairs)
        for candidate in candidates:
            source,target=by_name.get(candidate.source_region),by_name.get(candidate.target_region)
            if not source or not target or {display_kind(source.kind),display_kind(target.kind)}!={"ROOM","CORRIDOR"} or not isinstance(by_id.get(source.id),(Room,Corridor)) or not isinstance(by_id.get(target.id),(Room,Corridor)) or not ({source.id,target.id}&set(ids)) or candidate.relationship.value!="TOUCHING" or not candidate.affected_walls:continue
            corridor_thickness=max((semantic.thickness for semantic in (source,target) if display_kind(semantic.kind)=="CORRIDOR"),default=0)
            finish=next((semantic.properties.get("connection_finish","ROOM_COVERED_STRAIGHT") for semantic in (source,target) if display_kind(semantic.kind)=="CORRIDOR"),"ROOM_COVERED_STRAIGHT");opening_width=candidate.available_width if finish=="DIAGONAL_REVEAL" else candidate.available_width-2*corridor_thickness
            if opening_width<=0:continue
            plan=planner.plan(OpeningIntent(candidate.candidate_id,OpeningIntentMode.EXPLICIT,OpeningType.PASSAGE,candidate.source_region,candidate.target_region,width=opening_width),candidate)
            if not plan.can_commit:continue
            planner.commit(plan)
            for semantic,runtime in ((source,by_id.get(source.id)),(target,by_id.get(target.id))):
                if isinstance(runtime,Corridor):corridor_cuts.setdefault(semantic.id,[]).append((plan.plan_id,plan.cut_volume,candidate.contact_axis))
            cut=plan.cut_volume.bounds
            records.append({"id":plan.plan_id,"candidate_id":candidate.candidate_id,"type":plan.opening_type.value,"source_semantic_id":source.id,"target_semantic_id":target.id,"source":source.name,"target":target.name,"width":plan.width,"height":plan.height,"bounds":[cut.min_x,cut.min_y,cut.min_z,cut.max_x,cut.max_y,cut.max_z],"contact_axis":candidate.contact_axis,"physical_csg":"RESOLVED_PRE_HOLLOW","connection_finish":finish})
        output={}
        for object_id in ids:
            semantic=project.semantic_world.get(object_id);runtime=by_id.get(object_id)
            if runtime is None:continue
            try:
                open_resolution=None
                if display_kind(semantic.kind)=="SOLID" and not semantic.properties.get("geometry_closed",True):
                    from dmd.project.boundary_authority import ClosedBoundaryResolver
                    open_resolution=ClosedBoundaryResolver().resolve(semantic,runtime,project.semantic_world.objects)
                construction_semantic=construction_objects[object_id]
                contacts = [r["segment"] for r in records if r.get("contract")==CONTRACT
                            and r["source_semantic_id"]==object_id]
                resolved_shell=build_resolved_corridor_shell(construction_semantic,resolved_corridors[object_id],semantic.properties.get("material","_emptyname"),contacts=contacts) if object_id in resolved_corridors else build_resolved_room_shell(construction_semantic,resolved_rooms[object_id],semantic.properties.get("material","_emptyname")) if object_id in resolved_rooms and not runtime.openings else None
                if object_id in local:
                    resolved_shell = cut_shell(resolved_shell or runtime.generate_shell(),local[object_id])
                physical=self._physical_from_runtime(semantic,runtime,corridor_cuts.get(object_id,()),open_resolution,resolved_shell)
                if object_id in resolved_corridors:
                    resolved=resolved_corridors[object_id];physical.properties["resolved_construction"]={"pipeline":"SEMANTIC_RELATIONSHIPS->RESOLVED_CONSTRUCTION->HOLLOW","source_footprint":[list(point) for point in semantic.footprint],"floor_regions":[[list(point) for point in region] for region in resolved.floor_regions],"boundary_segments":[{"source_edge":value.source_edge,"start":list(value.start),"end":list(value.end),"disposition":value.disposition} for value in resolved.boundary_segments],"opening_candidate_ids":[value["candidate_id"] for value in records if object_id in {value["source_semantic_id"],value["target_semantic_id"]}]}
                elif object_id in resolved_rooms and resolved_shell is not None:
                    resolved=resolved_rooms[object_id];physical.properties["resolved_construction"]={"pipeline":"SEMANTIC_RELATIONSHIPS->RESOLVED_CONSTRUCTION->HOLLOW","partition":True,"semantic_owners":[object_id],"boundary_segments":[{"source_edge":value.source_edge,"start":list(value.start),"end":list(value.end),"disposition":value.disposition} for value in resolved.boundary_segments]}
                elif isinstance(runtime,Room) and runtime.openings:
                    physical.properties["resolved_construction"]={"pipeline":"SEMANTIC_RELATIONSHIPS->RESOLVED_CONSTRUCTION->HOLLOW","source_footprint":[list(point) for point in semantic.footprint],"openings":[{"side":side.value,"id":opening.name,"offset":opening.offset,"width":opening.width,"bottom_z":opening.bottom_z,"top_z":opening.top_z} for side,values in runtime.openings.items() for opening in values]}
            except Exception as exc:
                if object_id in local:
                    raise ValueError(f'Cannot cut passage: {exc}') from exc
                continue
            session=import_for_object(project,semantic);physical.import_session_id=session.id if session else None;output[object_id]=physical
        if local:
            from .generative_spatial import ProjectSpatialGeometry
            geo = ProjectSpatialGeometry()
            existing = [b for o in project.physical_world.objects if o.semantic_object_id not in ids for b in o.brushes]
            for owner,cutters in local.items():
                if owner not in output:
                    raise ValueError("Missing passage owner")
                for cutter in cutters:
                    if any(geo.intersects(cutter,b) for b in existing + [b for o in output.values() for b in o.brushes]):
                        raise ValueError("Opening blocked. Reduce width or offset.")
        return output,tuple(sorted(records,key=lambda item:item["id"]))

    @staticmethod
    def _runtime(obj):
        obj=PhysicalCommitService._derived_object(obj)
        material=obj.properties.get("material","_emptyname");kind=display_kind(obj.kind)
        if kind=="SOLID" and not obj.properties.get("geometry_closed",True):
            from dmd.core.boundary import BoundaryPath,BoundaryPoint,LinearSegment
            from dmd.core.corridor_offset import CorridorOffsetResolver,CorridorJoinMode,CorridorCapMode
            points=[BoundaryPoint(f"{obj.id}:p{i}",x,y) for i,(x,y) in enumerate(obj.footprint)]
            path=BoundaryPath(f"{obj.id}:open-solid",[LinearSegment(f"{obj.id}:s{i}",a,b) for i,(a,b) in enumerate(zip(points,points[1:]))],closed=False)
            footprint=CorridorOffsetResolver(minimum_width=1).resolve(path,obj.thickness,CorridorJoinMode.MITER,CorridorCapMode.BUTT).footprint
            return Solid(obj.name,footprint,obj.base_z,obj.height,material,obj.deck_id)
        footprint=Footprint2D(points=[Point2D(x,y) for x,y in obj.footprint]);common=dict(name=obj.name,footprint=footprint,z=obj.base_z,height=obj.height,deck_id=obj.deck_id);bounds=footprint.bounds;points=[(v.x,v.y) for v in footprint.vertices];rectangular=len(points)==4 and all(abs(a[0]-b[0])<1e-6 or abs(a[1]-b[1])<1e-6 for a,b in zip(points,points[1:]+points[:1]))
        construction=PhysicalCommitService._resolved_construction(obj)
        if construction=="SOLID":return Solid(**common,material=material)
        if kind=="ROOM" or (kind=="SOLID" and construction=="HOLLOW"):
            if rectangular:
                if bounds.width<=2*obj.thickness or bounds.depth<=2*obj.thickness:raise ValueError("FOOTPRINT_TOO_SMALL_FOR_INWARD_HOLLOW")
                return Room(obj.name,bounds.min_x+obj.thickness,bounds.min_y+obj.thickness,obj.base_z,bounds.width-2*obj.thickness,bounds.depth-2*obj.thickness,obj.height,wall_thickness=obj.thickness,floor_thickness=obj.thickness,ceiling_thickness=obj.thickness,material=material,deck_id=obj.deck_id)
            return Room.from_footprint(**common,wall_thickness=obj.thickness,floor_thickness=obj.thickness,ceiling_thickness=obj.thickness,material=material)
        if kind=="CORRIDOR":return Corridor.from_footprint(**common,wall_thickness=obj.thickness,floor_thickness=obj.thickness,ceiling_thickness=obj.thickness,material=material)
        raise ValueError(f"UNSUPPORTED_PHYSICAL_KIND:{kind}")

    @staticmethod
    def _physical_from_runtime(obj,runtime,cuts=(),open_resolution=None,resolved_shell=None):
        shell = resolved_shell
        if resolved_shell is not None:
            brushes=tuple(copy.deepcopy(resolved_shell.generate_brushes()))
        elif isinstance(runtime,Corridor) and cuts:
            from dmd.core.connector_validation import brush_bounds
            from dmd.core.opening_planning import StructuralOpeningCSG
            shell=runtime.generate_shell();walls=list(shell.wall_brushes);engine=StructuralOpeningCSG()
            for plan_id,cut,axis in sorted(cuts,key=lambda item:(item[2],item[0])):
                cutter=cut.bounds;matches=[]
                for index,wall in enumerate(walls):
                    bounds=brush_bounds(wall);plane_hit=(bounds.min_x-1e-6<=cutter.min_x<=bounds.max_x+1e-6 or bounds.min_x-1e-6<=cutter.max_x<=bounds.max_x+1e-6) if axis=="x" else (bounds.min_y-1e-6<=cutter.min_y<=bounds.max_y+1e-6 or bounds.min_y-1e-6<=cutter.max_y<=bounds.max_y+1e-6);u_overlap=min(bounds.max_y,cutter.max_y)-max(bounds.min_y,cutter.min_y) if axis=="x" else min(bounds.max_x,cutter.max_x)-max(bounds.min_x,cutter.min_x);z_overlap=min(bounds.max_z,cutter.max_z)-max(bounds.min_z,cutter.min_z)
                    if plane_hit and u_overlap>1e-6 and z_overlap>1e-6:matches.append((u_overlap,index,wall))
                if not matches:raise ValueError(f"CORRIDOR_OPENING_WALL_NOT_FOUND:{plan_id}")
                _,index,wall=max(matches);result=engine.reconstruct(f"{obj.id}:{plan_id}",wall,cut,axis=axis,material=wall.material,minimum_fragment=0)
                if not result.valid:raise ValueError(f"CORRIDOR_OPENING_CSG_FAILED:{plan_id}")
                walls[index:index+1]=list(result.replacement_brushes)
            shell.wall_brushes=walls;brushes=tuple(copy.deepcopy(shell.generate_brushes()))
        elif open_resolution is not None:brushes=tuple(copy.deepcopy(open_resolution.brushes))
        else:
            shell = None if isinstance(runtime,Solid) else runtime.generate_shell()
            brushes=tuple(copy.deepcopy((shell or runtime).generate_brushes()))
        safe=re.sub(r"[^A-Za-z0-9_.:-]","_",obj.id);physical_id=f"physical:generated:{safe}";construction="SOLID" if isinstance(runtime,Solid) else "HOLLOW"
        roles=list(open_resolution.roles) if open_resolution is not None else PhysicalCommitService._shell_roles(shell,brushes);authority={"authority":"OPEN_CONSTRUCTION_PATH","source_geometry_mutated":False,"records":[{"classification":record.classification.value,"closed_owner_ids":list(record.closed_owner_ids),"z_interval":list(record.z_interval),"source_preserved":record.source_preserved} for record in open_resolution.records]} if open_resolution is not None else {"authority":"CLOSED_SEMANTIC_BOUNDARY" if obj.properties.get("geometry_closed",True) else "NONE","source_geometry_mutated":False,"records":[]}
        physical=PhysicalObject(physical_id,obj.name,"BRUSH_GROUP",brushes,obj.id,None,{"provenance":"GENERATED_PHYSICAL","generator":"M14.17_NORMALIZED_CONSTRUCTION" if open_resolution is not None else "M14.3_EXISTING_BACKEND","structural_rebuild_unit_id":f"rebuild:{obj.id}","semantic_source_id":obj.id,"semantic_owner":obj.id,"source_object_id":obj.source_object_id,"source_id":obj.source_id,"authoring_revision":authoring_revision(obj),"construction":construction,"construction_strategy":construction,"wall_join_policy":"MITER_AUTHORED_CORNERS" if construction=="HOLLOW" else "NOT_APPLICABLE","physical_geometry_type":"SOLID_BRUSHES","deck_id":obj.deck_id,"base_z":obj.base_z,"brush_ids":[f"brush:{physical_id}:{index}" for index in range(len(brushes))],"brush_roles":roles,"internal_edit_locked":True,"component_unlocked_ids":[],"advanced_unlocked_ids":[],"physical_group_state":"GENERATED_CURRENT","boundary_authority":authority})
        derived=PhysicalCommitService._curve_derivation(obj)
        if derived.method!="LINEAR_SOURCE":physical.properties["curve_approximation"]=derived.as_metadata()
        return physical

    @staticmethod
    def _manual_conflicts(project,ids):
        affected=set(ids);result=[]
        for item in project.physical_world.extensions.get("org.doom-map-designer.physical-overrides-v1",()):
            if item.get("semantic_object_id") in affected:result.append(f"override:{item.get('physical_object_id')}")
        for item in project.physical_world.objects:
            if not item.properties.get("structural_replacement") and item.properties.get("provenance") not in {"MANUAL_PHYSICAL","GENERATED_MODIFIED"} and item.properties.get("physical_group_state") not in {"GENERATED_TRANSFORMED","MANUALLY_MODIFIED"}:continue
            owners=set(item.properties.get("affected_semantic_ids",()))
            if item.semantic_object_id:owners.add(item.semantic_object_id)
            if owners&affected:result.append(item.id)
        return tuple(sorted(result))
