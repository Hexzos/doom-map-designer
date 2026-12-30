"""Conservative operations over committed Physical World brushes."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from math import isclose
from dmd.core.geometry import create_box_brush
from dmd.project.physical_editing import PhysicalEditingService,PlaneSolidService

class PhysicalOperationStatus(str,Enum):ACCEPTED="ACCEPTED";REJECTED="REJECTED";SAFE_LIMITATION="SAFE_LIMITATION"
@dataclass(frozen=True)
class PhysicalOperationRecord:
    status:PhysicalOperationStatus;code:str;message:str;brush_ids:tuple[str,...]=()
@dataclass(frozen=True)
class WallCleanupPlan:
    remove_ids:tuple[str,...];records:tuple[PhysicalOperationRecord,...]
    @property
    def changed(self):return bool(self.remove_ids)
@dataclass(frozen=True)
class BrushMergePlan:
    brush_ids:tuple[str,...];owner_id:str;replacement:object|None;record:PhysicalOperationRecord
    @property
    def accepted(self):return self.record.status is PhysicalOperationStatus.ACCEPTED

class PhysicalOperationsService:
    """Prove simple safe operations and reject every ambiguous case."""
    EPSILON=1e-5
    def __init__(self):self.editing=PhysicalEditingService();self.solids=PlaneSolidService()
    def protected_owner_ids(self,project):
        semantic_ids={value for item in project.physical_world.openings for key in ("source_semantic_id","target_semantic_id") if (value:=item.get(key))}
        return {obj.id for obj in project.physical_world.objects if obj.semantic_object_id in semantic_ids}
    def cleanup_wall_junctions(self,project):
        protected=self.protected_owner_ids(project);candidates=[];records=[]
        for obj in project.physical_world.objects:
            ids=self.editing.brush_ids(obj)
            for index,brush in enumerate(obj.brushes):
                brush_id=ids[index];role=self.editing.role(obj,brush_id)
                if role.startswith("WALL_") or role=="WALL":candidates.append((obj,brush_id,brush,self._bounds(brush)))
        remove=set()
        for index,left in enumerate(candidates):
            for right in candidates[index+1:]:
                a,aid,abrush,ab=left;b,bid,bbrush,bb=right
                if a.id in protected or b.id in protected:
                    self._limitation(records,"PROTECTED_OPENING","Junctions belonging to protected openings were preserved.",(aid,bid));continue
                if abrush.material!=bbrush.material:
                    self._limitation(records,"MATERIAL_BOUNDARY","Junctions across material boundaries were preserved.",(aid,bid));continue
                contained_ab=self._contains(bb,ab);contained_ba=self._contains(ab,bb)
                if contained_ab or contained_ba:
                    victim=aid if contained_ab else bid;keeper=bid if contained_ab else aid;remove.add(victim);records.append(PhysicalOperationRecord(PhysicalOperationStatus.ACCEPTED,"REDUNDANT_WALL_REMOVED",f"Removed {victim}; its volume is fully represented by {keeper}.",(victim,keeper)))
                elif self._intersects(ab,bb):self._limitation(records,"AMBIGUOUS_WALL_OVERLAP","Overlap preserved because an identical convex union cannot be proven.",(aid,bid))
        return WallCleanupPlan(tuple(sorted(remove)),tuple(records))
    def merge_brushes(self,project,brush_ids):
        ids=tuple(dict.fromkeys(brush_ids))
        if len(ids)!=2:return self._reject(ids,"MERGE_REQUIRES_TWO","Select exactly two individual wall brushes.")
        refs=[]
        for brush_id in ids:
            try:obj,index=self.editing.find(project,brush_id)
            except ValueError:return self._reject(ids,"MERGE_UNKNOWN_BRUSH","One selected brush no longer exists.")
            role=self.editing.role(obj,brush_id)
            if not (role.startswith("WALL_") or role=="WALL"):return self._reject(ids,"MERGE_WALL_ONLY","Floor, ceiling, solid, and non-wall brushes cannot be merged.")
            try:self.editing.assert_component_editable(obj,brush_id)
            except ValueError as exc:return self._reject(ids,str(exc),"Both generated components must be explicitly unlocked.")
            refs.append((obj,index,obj.brushes[index],self._bounds(obj.brushes[index])))
        if refs[0][0].id!=refs[1][0].id:return self._reject(ids,"MERGE_OWNER_MISMATCH","Safe merge currently requires one physical owner.")
        if refs[0][0].id in self.protected_owner_ids(project):return self._reject(ids,"MERGE_PROTECTED_OPENING","Walls associated with a protected opening cannot be merged.")
        if refs[0][2].material!=refs[1][2].material:return self._reject(ids,"MERGE_MATERIAL_MISMATCH","Brush materials must match.")
        a,b=refs[0][3],refs[1][3]
        if not self._axis_box(refs[0][2],a) or not self._axis_box(refs[1][2],b):return self._reject(ids,"MERGE_NON_AXIS_ALIGNED","Only provable axis-aligned unions are supported.")
        union=(min(a[0],b[0]),min(a[1],b[1]),min(a[2],b[2]),max(a[3],b[3]),max(a[4],b[4]),max(a[5],b[5]));expected=self._volume(a)+self._volume(b)-self._intersection_volume(a,b)
        if not isclose(self._volume(union),expected,rel_tol=0,abs_tol=self.EPSILON):return self._reject(ids,"MERGE_NON_CONVEX_UNION","The brushes do not form one rectangular convex solid.")
        replacement=create_box_brush(*union,refs[0][2].material);record=PhysicalOperationRecord(PhysicalOperationStatus.ACCEPTED,"MERGE_SAFE_CONVEX","Compatible walls form one convex brush.",ids);return BrushMergePlan(ids,refs[0][0].id,replacement,record)
    def _reject(self,ids,code,message):return BrushMergePlan(tuple(ids),"",None,PhysicalOperationRecord(PhysicalOperationStatus.REJECTED,code,message,tuple(ids)))
    @staticmethod
    def _limitation(records,code,message,ids):
        if not any(record.code==code for record in records):records.append(PhysicalOperationRecord(PhysicalOperationStatus.SAFE_LIMITATION,code,message,tuple(ids)))
    def _bounds(self,brush):
        report=self.solids.analyze(brush)
        if not report.metrics:raise ValueError(report.code)
        return report.metrics.bounds
    def _axis_box(self,brush,bounds):return len(brush.planes)==6 and isclose(self.solids.analyze(brush).metrics.approximate_volume,self._volume(bounds),rel_tol=0,abs_tol=self.EPSILON)
    @staticmethod
    def _volume(b):return max(0,b[3]-b[0])*max(0,b[4]-b[1])*max(0,b[5]-b[2])
    def _contains(self,o,i):return all(o[n]<=i[n]+self.EPSILON for n in range(3)) and all(o[n]>=i[n]-self.EPSILON for n in range(3,6))
    def _intersects(self,a,b):return all(min(a[n+3],b[n+3])-max(a[n],b[n])>self.EPSILON for n in range(3))
    @staticmethod
    def _intersection_volume(a,b):return max(0,min(a[3],b[3])-max(a[0],b[0]))*max(0,min(a[4],b[4])-max(a[1],b[1]))*max(0,min(a[5],b[5])-max(a[2],b[2]))
