"""M11 SVG construction resolution and transactional physical integration."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
import copy

from dmd.core.opening_planning import OpeningIntent,OpeningIntentMode,OpeningPlanner,OpeningPlanStatus,OpeningType
from dmd.core.project import Project
from dmd.importers.svg_production_importer import SvgSemanticType,SvgShapeState
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room
from dmd.objects.solid import Solid

class ConstructionMode(str,Enum): AUTO="AUTO";HOLLOW="HOLLOW";SOLID="SOLID"
class ConstructionProvenance(str,Enum): USER="USER";METADATA="METADATA";SEMANTIC_DEFAULT="SEMANTIC_DEFAULT";PROFILE_DEFAULT="PROFILE_DEFAULT";AUTO_FALLBACK="AUTO_FALLBACK"
class PhysicalBuildStatus(str,Enum): VALID="VALID";BLOCKED="BLOCKED"
@dataclass(frozen=True)
class PhysicalBuildDiagnostic:
    code:str;message:str;severity:str="INFO";source_id:str|None=None
@dataclass(frozen=True)
class ConstructionOverride:
    mode:ConstructionMode
@dataclass(frozen=True)
class ResolvedConstruction:
    source_stable_id:str;semantic_object_id:str;semantic_type:SvgSemanticType
    requested_mode:ConstructionMode;construction_mode:ConstructionMode
    provenance:ConstructionProvenance;deck_id:str;base_z:float;clear_height:float
    structural_thickness:float;grid_guidance:int;source_hierarchy:tuple[str,...]
    display_name:str;semantic_provenance:str;semantic_confidence:str
    diagnostics:tuple[PhysicalBuildDiagnostic,...]
@dataclass(frozen=True)
class PhysicalObjectPlan:
    resolved:ResolvedConstruction;physical_operation:str;brush_count:int
    min_z:float;max_z:float;status:PhysicalBuildStatus;diagnostics:tuple[PhysicalBuildDiagnostic,...]
@dataclass(frozen=True)
class PhysicalBuildPlan:
    svg_plan:object;objects:tuple[PhysicalObjectPlan,...];opening_plans:tuple[object,...]
    diagnostics:tuple[PhysicalBuildDiagnostic,...];blocking_issues:tuple[PhysicalBuildDiagnostic,...]
    status:PhysicalBuildStatus;brush_count:int
    @property
    def can_commit(self):return self.status is PhysicalBuildStatus.VALID
@dataclass(frozen=True)
class PhysicalBuildResult:
    project:Project;level:object;brush_count:int;opening_results:tuple[object,...]

class SvgPhysicalBuildPipeline:
    def __init__(self,svg_importer):self.svg_importer=svg_importer
    def analyze(self,svg_plan,overrides=None):
        overrides=overrides or {};interpretations={v.display_name:v for v in svg_plan.interpretations};objects=[];diagnostics=[];blocking=[]
        for obj in [*svg_plan.rooms,*svg_plan.corridors,*svg_plan.solids]:
            item=interpretations[obj.name];local=[];raw=item.region.metadata.get("data-dmd-construction");requested=ConstructionMode.AUTO;provenance=ConstructionProvenance.SEMANTIC_DEFAULT
            if item.stable_id in overrides:requested=overrides[item.stable_id].mode;provenance=ConstructionProvenance.USER
            elif raw:
                try:requested=ConstructionMode(raw.strip().upper());provenance=ConstructionProvenance.METADATA
                except ValueError:local.append(PhysicalBuildDiagnostic("CONSTRUCTION_INVALID_METADATA",f"Invalid construction {raw!r}; safe semantic default used","WARNING",item.stable_id))
            if requested is ConstructionMode.AUTO:
                if isinstance(obj,(Room,Corridor)):resolved=ConstructionMode.HOLLOW
                elif isinstance(obj,Solid):resolved=ConstructionMode.SOLID
                else:resolved=ConstructionMode.AUTO
            else:resolved=requested
            valid=(resolved is ConstructionMode.HOLLOW and isinstance(obj,(Room,Corridor))) or (resolved is ConstructionMode.SOLID and isinstance(obj,Solid))
            if not valid:
                local.append(PhysicalBuildDiagnostic("PHYSICAL_CONSTRUCTION_UNSUPPORTED",f"{resolved.value} is incompatible with {type(obj).__name__}","ERROR",item.stable_id));blocking.extend(local)
            brushes=[]
            if valid:
                try:brushes=obj.generate_brushes()
                except (ValueError,RuntimeError) as exc:
                    valid=False;diagnostic=PhysicalBuildDiagnostic("PHYSICAL_GEOMETRY_UNSUPPORTED",str(exc),"ERROR",item.stable_id);local.append(diagnostic);blocking.append(diagnostic)
            thickness=getattr(obj,"wall_thickness",getattr(item,"thickness",None) or 16)
            semantic=SvgSemanticType.ROOM if isinstance(obj,Room) else SvgSemanticType.CORRIDOR if isinstance(obj,Corridor) else SvgSemanticType.STRUCTURAL_SOLID
            resolution=ResolvedConstruction(item.stable_id,obj.name,semantic,requested,resolved,provenance,obj.deck_id,obj.effective_z() if hasattr(obj,"effective_z") else obj.z,obj.height,thickness,8 if thickness<=8 else 16,item.region.group_path,item.display_name,item.source.value,item.confidence.value,tuple(local))
            base=resolution.base_z;plan=PhysicalObjectPlan(resolution,"EXISTING_HOLLOW" if resolved is ConstructionMode.HOLLOW else "EXISTING_SOLID_EXTRUSION",len(brushes),base-thickness if resolved is ConstructionMode.HOLLOW else base,base+obj.height+(thickness if resolved is ConstructionMode.HOLLOW else 0),PhysicalBuildStatus.VALID if valid else PhysicalBuildStatus.BLOCKED,tuple(local));objects.append(plan);diagnostics.extend(local)
        preview=copy.deepcopy(svg_plan);temp_level=self._level_from_plan(preview)
        opening_plans=[];opening_planner=OpeningPlanner(temp_level)
        for candidate in opening_planner.discover(OpeningIntent("m11_auto",OpeningIntentMode.AUTO)):
            if candidate.relationship.value!="TOUCHING" or not candidate.affected_walls:continue
            intent=OpeningIntent(candidate.candidate_id,OpeningIntentMode.EXPLICIT,OpeningType.PASSAGE,candidate.source_region,candidate.target_region)
            plan=opening_planner.plan(intent,candidate)
            if plan.status is OpeningPlanStatus.VALID:opening_plans.append(plan)
        status=PhysicalBuildStatus.BLOCKED if blocking or svg_plan.blocking_issues else PhysicalBuildStatus.VALID
        if svg_plan.blocking_issues:blocking.append(PhysicalBuildDiagnostic("PHYSICAL_PLAN_BLOCKED","SVG plan contains invalid-for-extrusion geometry","ERROR"))
        return PhysicalBuildPlan(svg_plan,tuple(objects),tuple(opening_plans),tuple(diagnostics),tuple(blocking),status,sum(v.brush_count for v in objects))
    def _level_from_plan(self,svg_plan):
        from dmd.core.level import Level
        level=Level("physical_preview",decks=copy.deepcopy([p.proposed_new_deck for p in svg_plan.deck_plans if p.proposed_new_deck]))
        level.rooms=copy.deepcopy(list(svg_plan.rooms));level.corridors=copy.deepcopy(list(svg_plan.corridors));level.solids=copy.deepcopy(list(svg_plan.solids));return level
    def commit(self,plan,target_level):
        if not plan.can_commit:raise ValueError("PHYSICAL_BUILD_BLOCKED")
        staged=copy.deepcopy(target_level);self.svg_importer.commit(plan.svg_plan,staged)
        opening_planner=OpeningPlanner(staged);results=[]
        candidates={v.candidate_id:v for v in opening_planner.discover(OpeningIntent("m11_auto",OpeningIntentMode.AUTO))}
        for old in plan.opening_plans:
            candidate=candidates.get(old.candidate_id)
            if not candidate:raise ValueError("PHYSICAL_TRANSACTION_ABORTED: opening candidate changed")
            intent=OpeningIntent(old.plan_id,OpeningIntentMode.EXPLICIT,old.opening_type,old.source_region,old.target_region,width=old.width,height=old.height,sill_height=old.sill_height)
            current=opening_planner.plan(intent,candidate)
            if not current.can_commit:raise ValueError("PHYSICAL_TRANSACTION_ABORTED: opening blocked")
            results.append(opening_planner.commit(current))
        target_level.__dict__.clear();target_level.__dict__.update(staged.__dict__)
        project=Project("DMD M11 Beta Reference",levels=[target_level]);return PhysicalBuildResult(project,target_level,len(project.generate_brushes()),tuple(results))
