"""M8.6 local connector candidates, placement plans, and reservations."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from math import hypot,isclose,isfinite,sqrt
from itertools import combinations

from dmd.core.deck_import import LayoutBounds2D,StructuralBounds,_xy_relation,regions_overlap
from dmd.core.deck_spatial import XYRelation
from dmd.core.lift import LiftClearance,LiftConnector,LiftPlatform,LiftShaft
from dmd.core.moving_platform import MovingPlatform,MovingPlatformConnector
from dmd.core.straight_staircase import StraightStaircase
from dmd.core.vertical_connector import ConnectorAnchor,ConnectorStop,VerticalConnector,VerticalConnectorType

class PlannedConnectorType(str,Enum):
    STAIRCASE="STAIRCASE"; LIFT_SHAFT="LIFT_SHAFT"; MOVING_PLATFORM_SPACE="MOVING_PLATFORM_SPACE"
class ConnectorIntentMode(str,Enum): EXPLICIT="EXPLICIT"; AUTO="AUTO"
class CardinalOrientation(str,Enum): POS_X="+X"; NEG_X="-X"; POS_Y="+Y"; NEG_Y="-Y"
class PlacementStatus(str,Enum): VALID="VALID"; AMBIGUOUS="AMBIGUOUS"; BLOCKED="BLOCKED"

@dataclass(frozen=True)
class ConnectorDiagnostic:
    code:str; message:str; severity:str="INFO"
@dataclass(frozen=True)
class ConnectorDimensions:
    width:float=64; rise:float=16; run:float=24; tread_thickness:float=8
    shaft_width:float=96; shaft_depth:float=96; wall_thickness:float=8
    platform_width:float=64; platform_depth:float=64; platform_thickness:float=8
    def __post_init__(self):
        for name,value in self.__dict__.items():
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value) or value<=0:
                raise ValueError(f"Connector dimension {name} must be positive and finite")
@dataclass(frozen=True)
class ConnectorIntent:
    id:str; mode:ConnectorIntentMode; connector_type:PlannedConnectorType|None=None
    source_deck:str|None=None; source_region:str|None=None; target_deck:str|None=None; target_region:str|None=None
    preferred_xy:tuple[float,float]|None=None; orientation:CardinalOrientation|None=None
    dimensions:ConnectorDimensions=ConnectorDimensions(); available_footprint:LayoutBounds2D|None=None
    provenance:str="USER"; constraints:tuple[str,...]=()
    def __post_init__(self):
        if not self.id: raise ValueError("ConnectorIntent ID must not be empty")
        if self.preferred_xy and (len(self.preferred_xy)!=2 or not all(isfinite(v) for v in self.preferred_xy)):
            raise ValueError("ConnectorIntent preferred_xy must be finite XY")
@dataclass(frozen=True)
class CandidateRegion:
    ref:str; layout_id:str; region_index:int; deck_id:str; footprint:object; bounds:LayoutBounds2D
    structural_bounds:StructuralBounds; base_z:float
@dataclass(frozen=True)
class ConnectorCandidate:
    candidate_id:str; source_deck:str; source_region:str; target_deck:str; target_region:str
    source_structural_bounds:StructuralBounds; target_structural_bounds:StructuralBounds
    source_z:float; target_z:float; delta_z:float; xy_relationship:XYRelation
    broad_phase_overlap:bool; narrow_phase_overlap:bool; connection_area:float
    available_footprint:LayoutBounds2D; potential_connector_types:tuple[PlannedConnectorType,...]
    diagnostics:tuple[ConnectorDiagnostic,...]; provenance:str
@dataclass(frozen=True)
class ConnectorReservation:
    reservation_id:str; connector_type:PlannedConnectorType; footprint:LayoutBounds2D
    min_z:float; max_z:float; source_region:str; target_region:str; status:str="PROPOSED"
@dataclass(frozen=True)
class StructuralObstacle:
    object_id:str; bounds:StructuralBounds
@dataclass(frozen=True)
class ConnectorPlacementPlan:
    plan_id:str; candidate_id:str; connector_type:PlannedConnectorType
    source_deck:str; source_region:str; target_deck:str; target_region:str
    start_z:float; end_z:float; delta_z:float; entry_xy:tuple[float,float]; exit_xy:tuple[float,float]
    orientation:CardinalOrientation|None; viable_orientations:tuple[CardinalOrientation,...]
    required_footprint:tuple[float,float]; available_footprint:LayoutBounds2D
    reservation:ConnectorReservation|None; structural_conflicts:tuple[str,...]
    reservation_conflicts:tuple[str,...]; resolved_parameters:dict; status:PlacementStatus
    diagnostics:tuple[ConnectorDiagnostic,...]; provenance:str; requires_user_review:bool
    resolved_connector:object|None=None
    @property
    def can_commit(self): return self.status is PlacementStatus.VALID
@dataclass(frozen=True)
class CommittedConnector:
    plan_id:str; candidate_id:str; connector_type:PlannedConnectorType; semantic_connector:object|None
    reservation:ConnectorReservation

def _intersection(a,b):
    x1=max(a.min_x,b.min_x); x2=min(a.max_x,b.max_x); y1=max(a.min_y,b.min_y); y2=min(a.max_y,b.max_y)
    return LayoutBounds2D(x1,x2,y1,y2) if x2>=x1 and y2>=y1 else None
def _aggregate(a,b): return LayoutBounds2D(min(a.min_x,b.min_x),max(a.max_x,b.max_x),min(a.min_y,b.min_y),max(a.max_y,b.max_y))
def _overlap3(a,b): return (min(a.max_x,b.max_x)-max(a.min_x,b.min_x)>1e-6 and min(a.max_y,b.max_y)-max(a.min_y,b.min_y)>1e-6 and min(a.max_z,b.max_z)-max(a.min_z,b.min_z)>1e-6)
def _reservation_bounds(r): return StructuralBounds(r.footprint.min_x,r.footprint.max_x,r.footprint.min_y,r.footprint.max_y,r.min_z,r.max_z)

class ConnectorPlacementPlanner:
    def __init__(self,level): self.level=level
    def regions(self):
        output=[]
        for committed in sorted(self.level.incoming_layouts,key=lambda item:item.layout.id):
            for index,footprint in enumerate(committed.layout.regions):
                props=committed.region_properties[index]; bounds=footprint.bounds
                structural=StructuralBounds(bounds.min_x,bounds.max_x,bounds.min_y,bounds.max_y,
                    committed.base_z-props.structural_thickness,committed.base_z+props.clear_height+props.structural_thickness)
                output.append(CandidateRegion(f"{committed.layout.id}:{index}",committed.layout.id,index,committed.deck_id,
                                              footprint,LayoutBounds2D(bounds.min_x,bounds.max_x,bounds.min_y,bounds.max_y),
                                              structural,committed.base_z))
        return tuple(sorted(output,key=lambda item:item.ref))
    def discover(self,intent:ConnectorIntent):
        regions=self.regions(); by_ref={item.ref:item for item in regions}; pairs=[]
        if intent.mode is ConnectorIntentMode.EXPLICIT:
            if intent.source_region not in by_ref or intent.target_region not in by_ref:
                return ()
            pairs=[(by_ref[intent.source_region],by_ref[intent.target_region])]
        else: pairs=list(combinations(regions,2))
        candidates=[]
        for left,right in pairs:
            if intent.source_deck and left.deck_id!=intent.source_deck: continue
            if intent.target_deck and right.deck_id!=intent.target_deck: continue
            if isclose(left.base_z,right.base_z,abs_tol=1e-6): continue
            source,target=(left,right) if intent.mode is ConnectorIntentMode.EXPLICIT or left.base_z<right.base_z else (right,left)
            relation=_xy_relation(source.bounds,target.bounds); broad=relation is not XYRelation.NONE
            narrow=broad and regions_overlap(source.footprint,target.footprint)
            dx=max(0,max(source.bounds.min_x,target.bounds.min_x)-min(source.bounds.max_x,target.bounds.max_x))
            dy=max(0,max(source.bounds.min_y,target.bounds.min_y)-min(source.bounds.max_y,target.bounds.max_y))
            nearby=hypot(dx,dy)<=256
            if not narrow and relation is not XYRelation.TOUCHING and not nearby: continue
            intersection=_intersection(source.bounds,target.bounds)
            area=0 if not intersection else max(0,intersection.width)*max(0,intersection.depth)
            available=intersection if narrow and intersection.width>0 and intersection.depth>0 else _aggregate(source.bounds,target.bounds)
            types=((PlannedConnectorType.STAIRCASE,PlannedConnectorType.LIFT_SHAFT,PlannedConnectorType.MOVING_PLATFORM_SPACE)
                   if narrow else (PlannedConnectorType.STAIRCASE,))
            if intent.connector_type and intent.connector_type not in types: continue
            candidate=ConnectorCandidate(f"candidate:{source.ref}->{target.ref}",source.deck_id,source.ref,target.deck_id,target.ref,
                source.structural_bounds,target.structural_bounds,source.base_z,target.base_z,target.base_z-source.base_z,
                relation,broad,narrow,area,available,types,(ConnectorDiagnostic("CONNECTOR_CANDIDATE_FOUND","Local vertical candidate found"),),intent.provenance)
            candidates.append(candidate)
        return tuple(sorted(candidates,key=lambda item:item.candidate_id))
    def plan(self,intent:ConnectorIntent,candidate:ConnectorCandidate,*,obstacles=()):
        kind=intent.connector_type or candidate.potential_connector_types[0]; dims=intent.dimensions
        available=intent.available_footprint or candidate.available_footprint
        x,y=intent.preferred_xy or ((available.min_x+available.max_x)/2,(available.min_y+available.max_y)/2)
        diagnostics=[]; viable=[]; required=(0.0,0.0); exit_xy=(x,y); resolved={}
        if kind is PlannedConnectorType.STAIRCASE:
            quotient=abs(candidate.delta_z)/dims.rise; steps=round(quotient)
            if steps<1 or not isclose(quotient,steps,abs_tol=1e-6):
                diagnostics.append(ConnectorDiagnostic("STAIRCASE_FIT_FAILED","Rise does not divide vertical delta","ERROR"))
            total=steps*dims.run; required=(total,dims.width); half=dims.width/2
            for orientation in CardinalOrientation:
                fits={CardinalOrientation.POS_X:available.max_x-x>=total and y-half>=available.min_y and y+half<=available.max_y,
                      CardinalOrientation.NEG_X:x-available.min_x>=total and y-half>=available.min_y and y+half<=available.max_y,
                      CardinalOrientation.POS_Y:available.max_y-y>=total and x-half>=available.min_x and x+half<=available.max_x,
                      CardinalOrientation.NEG_Y:y-available.min_y>=total and x-half>=available.min_x and x+half<=available.max_x}[orientation]
                if fits: viable.append(orientation)
            chosen=intent.orientation if intent.orientation in viable else viable[0] if len(viable)==1 else None
            if chosen:
                vector={CardinalOrientation.POS_X:(total,0),CardinalOrientation.NEG_X:(-total,0),CardinalOrientation.POS_Y:(0,total),CardinalOrientation.NEG_Y:(0,-total)}[chosen]
                exit_xy=(x+vector[0],y+vector[1]); fx=min(x,exit_xy[0])-half*(chosen in (CardinalOrientation.POS_Y,CardinalOrientation.NEG_Y));
                if chosen in (CardinalOrientation.POS_X,CardinalOrientation.NEG_X): footprint=LayoutBounds2D(min(x,exit_xy[0]),max(x,exit_xy[0]),y-half,y+half)
                else: footprint=LayoutBounds2D(x-half,x+half,min(y,exit_xy[1]),max(y,exit_xy[1]))
            else: footprint=available
            resolved={"rise":dims.rise,"run":dims.run,"width":dims.width,"step_count":steps,"tread_thickness":dims.tread_thickness}
        else:
            width,depth=((dims.shaft_width,dims.shaft_depth) if kind is PlannedConnectorType.LIFT_SHAFT else (dims.platform_width,dims.platform_depth))
            required=(width,depth); halfw,halfd=width/2,depth/2
            footprint=LayoutBounds2D(x-halfw,x+halfw,y-halfd,y+halfd)
            if available.min_x<=footprint.min_x and available.max_x>=footprint.max_x and available.min_y<=footprint.min_y and available.max_y>=footprint.max_y:
                viable=[intent.orientation or CardinalOrientation.POS_X]
            resolved={"width":width,"depth":depth,"platform_thickness":dims.platform_thickness}
            chosen=intent.orientation
        reservation=ConnectorReservation(f"reservation:{intent.id}",kind,footprint,
                    min(candidate.source_z,candidate.target_z)-dims.tread_thickness,max(candidate.source_z,candidate.target_z),
                    candidate.source_region,candidate.target_region)
        structural=tuple(sorted(item.object_id for item in obstacles if _overlap3(_reservation_bounds(reservation),item.bounds)))
        reserved=tuple(sorted(item.reservation_id for item in self.level.connector_reservations if _overlap3(_reservation_bounds(reservation),_reservation_bounds(item))))
        if structural: diagnostics.append(ConnectorDiagnostic("CONNECTOR_STRUCTURAL_CONFLICT","Reservation intersects unrelated structure","ERROR"))
        if reserved: diagnostics.append(ConnectorDiagnostic("CONNECTOR_RESERVATION_CONFLICT","Reservation overlaps existing connector reservation","ERROR"))
        if structural or reserved or not viable:
            status=PlacementStatus.BLOCKED; chosen=None
            diagnostics.append(ConnectorDiagnostic("CONNECTOR_BLOCKED","No safe placement is available","ERROR"))
        elif kind is PlannedConnectorType.STAIRCASE and len(viable)>1 and intent.orientation is None:
            status=PlacementStatus.AMBIGUOUS; chosen=None
            diagnostics.append(ConnectorDiagnostic("CONNECTOR_AMBIGUOUS","Multiple orientations are feasible","WARNING"))
        else:
            status=PlacementStatus.VALID; chosen=intent.orientation or viable[0]
            diagnostics.append(ConnectorDiagnostic("CONNECTOR_AUTO_ORIENTATION",f"Resolved orientation {chosen.value}"))
        semantic=None
        if status is PlacementStatus.VALID:
            base=VerticalConnector(intent.id,intent.id,{PlannedConnectorType.STAIRCASE:VerticalConnectorType.STAIRCASE,
                PlannedConnectorType.LIFT_SHAFT:VerticalConnectorType.LIFT,
                PlannedConnectorType.MOVING_PLATFORM_SPACE:VerticalConnectorType.MOVING_PLATFORM}[kind],
                (ConnectorStop("source",ConnectorAnchor(x,y,candidate.source_z,candidate.source_deck)),
                 ConnectorStop("target",ConnectorAnchor(exit_xy[0],exit_xy[1],candidate.target_z,candidate.target_deck))))
            if kind is PlannedConnectorType.STAIRCASE:
                semantic=StraightStaircase(base,dims.width,dims.rise,dims.run,tread_thickness=dims.tread_thickness)
            elif kind is PlannedConnectorType.LIFT_SHAFT:
                shaft=LiftShaft(x,y,dims.shaft_width,dims.shaft_depth,min(candidate.source_z,candidate.target_z)-dims.platform_thickness-8,
                                max(candidate.source_z,candidate.target_z)+8,dims.wall_thickness)
                semantic=LiftConnector(base,shaft,LiftPlatform(dims.platform_width,dims.platform_depth,dims.platform_thickness),
                                       LiftClearance.symmetric(0),"source")
            else: semantic=MovingPlatformConnector(base,MovingPlatform(dims.platform_width,dims.platform_depth,dims.platform_thickness),"source")
        return ConnectorPlacementPlan(f"plan:{intent.id}",candidate.candidate_id,kind,candidate.source_deck,candidate.source_region,
            candidate.target_deck,candidate.target_region,candidate.source_z,candidate.target_z,candidate.delta_z,(x,y),exit_xy,
            chosen,tuple(viable),required,available,reservation,structural,reserved,resolved,status,tuple(diagnostics),intent.provenance,
            status is PlacementStatus.AMBIGUOUS,semantic)
    def commit(self,plan:ConnectorPlacementPlan):
        if not plan.can_commit or plan.reservation is None: raise ValueError("CONNECTOR_BLOCKED: plan cannot be committed")
        if any(item.plan_id==plan.plan_id for item in self.level.connector_records): raise ValueError("Connector plan already committed")
        record=CommittedConnector(plan.plan_id,plan.candidate_id,plan.connector_type,plan.resolved_connector,
                                  ConnectorReservation(**{**plan.reservation.__dict__,"status":"COMMITTED"}))
        self.level.connector_records.append(record); self.level.connector_reservations.append(record.reservation)
        return record
