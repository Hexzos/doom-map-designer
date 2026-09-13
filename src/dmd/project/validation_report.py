"""M15.4-R3 Gate L structured, non-destructive validation."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime,timezone
from hashlib import sha256
from math import isfinite
from dmd.project.physical_editing import PhysicalEditingService,PlaneSolidService,PhysicalSafetyStatus
from dmd.project.technical_authoring import validate_technical

@dataclass(frozen=True)
class ValidationCheck:
    code:str;label:str;passed:bool;severity:str="INFO";object_id:str|None=None;message:str=""
@dataclass(frozen=True)
class ValidationReport:
    scope:str;object_ids:tuple[str,...];timestamp:str;project_revision:str;checks:tuple[ValidationCheck,...]
    @property
    def diagnostics(self):return tuple(value for value in self.checks if not value.passed)
    @property
    def valid(self):return not any(value.severity in {"ERROR","FATAL"} for value in self.diagnostics)
    @property
    def summary(self):return {"passed":sum(value.passed for value in self.checks),"failed":sum(not value.passed for value in self.checks),"errors":sum(not value.passed and value.severity in {"ERROR","FATAL"} for value in self.checks)}
    def stale(self,project):return self.project_revision!=project_validation_revision(project)

def project_validation_revision(project):
    values=[]
    for obj in project.physical_world.objects:values.append((obj.id,tuple((p.a,p.b,p.c,p.d) for brush in obj.brushes for p in brush.planes),repr(obj.properties)))
    values.extend((item.get("id"),repr(sorted(item.items()))) for item in project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()))
    return sha256(repr(values).encode()).hexdigest()

class PhysicalValidationService:
    def validate_selection(self,project,selected_ids):
        ids=tuple(dict.fromkeys(selected_ids))
        if not ids:return self._report(project,"SELECTION",ids,(ValidationCheck("VALIDATION_SELECTION_EMPTY","Selection",False,"WARNING",message="No compatible selection."),))
        objects=[];technical=[];editing=PhysicalEditingService()
        for value in ids:
            obj=next((item for item in project.physical_world.objects if item.id==value),None)
            if obj is None:
                try:obj,_=editing.find(project,value)
                except ValueError:pass
            if obj is not None and obj not in objects:objects.append(obj)
            entity=next((item for item in project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()) if item.get("id")==value),None)
            if entity is not None:technical.append(entity)
        if not objects and not technical:return self._report(project,"SELECTION",ids,(ValidationCheck("VALIDATION_SELECTION_UNSUPPORTED","Selection type",False,"WARNING",ids[0],"Selection has no physical or technical owner."),))
        return self._validate(project,"SELECTION",ids,objects,technical)
    def validate_world(self,project):return self._validate(project,"PHYSICAL_WORLD",tuple(obj.id for obj in project.physical_world.objects),tuple(project.physical_world.objects),tuple(project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",())))
    def _validate(self,project,scope,ids,objects,technical):
        checks=[];solid=PlaneSolidService()
        for obj in objects:
            for index,brush in enumerate(obj.brushes):
                object_id=obj.id;finite=all(isfinite(value) for p in brush.planes for value in (p.a,p.b,p.c,p.d));checks.append(ValidationCheck("FINITE","Finite coordinates",finite,"FATAL" if not finite else "INFO",object_id,"Brush contains non-finite plane data." if not finite else ""));report=solid.analyze(brush);safe=report.status is PhysicalSafetyStatus.SAFE;checks.extend((ValidationCheck("VALID_PLANES","Valid planes",safe,"ERROR" if not safe else "INFO",object_id,report.code if not safe else ""),ValidationCheck("CONVEX","Convex",safe,"ERROR" if not safe else "INFO",object_id,report.message if not safe else ""),ValidationCheck("NONZERO_VOLUME","Nonzero volume",bool(report.metrics and report.metrics.approximate_volume>0),"ERROR",object_id,report.code if not report.metrics else ""),ValidationCheck("EXPORTABLE","Exportable",safe,"ERROR" if not safe else "INFO",object_id,report.code if not safe else "")))
        owners={obj.id for obj in project.physical_world.objects}
        spawns=[entity for entity in project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()) if entity.get("kind")=="PLAYER_SPAWN"]
        if len(spawns)>1:
            for entity in technical:
                if entity in spawns[1:]:
                    checks.append(ValidationCheck("MULTIPLE_PLAYER_STARTS","Player Spawn",False,"WARNING",entity.get("id"),
                        f"Single-player should have one intended start. First authored start: {spawns[0].get('name',spawns[0].get('id'))}. Review additional starts for multiplayer/co-op; no entity has been removed."))
        for entity in technical:
            errors=list(validate_technical(entity))
            if entity.get("kind")=="VISPORTAL" and not set(entity.get("owned_physical_ids",()))<=owners:errors.append("VISPORTAL_INVALID_OWNER")
            checks.append(ValidationCheck("TECHNICAL_VALID","Technical entity",not errors,"ERROR" if errors else "INFO",entity.get("id"),"; ".join(errors)))
        return self._report(project,scope,ids,tuple(checks))
    @staticmethod
    def _report(project,scope,ids,checks):return ValidationReport(scope,ids,datetime.now(timezone.utc).isoformat(),project_validation_revision(project),checks)
