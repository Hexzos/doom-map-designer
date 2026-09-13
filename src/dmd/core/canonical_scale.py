"""Canonical DMD/idTech4 units and gameplay-scale diagnostics."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum

METERS_PER_UNIT=0.0254
MILLIMETERS_PER_UNIT=25.4
CENTIMETERS_PER_UNIT=2.54
UNITS_PER_METER=1/METERS_PER_UNIT
SQUARE_METERS_PER_SQUARE_UNIT=METERS_PER_UNIT**2

PLAYER_STANDING_HEIGHT=74.0
PLAYER_CROUCHED_HEIGHT=38.0
PLAYER_COLLISION_WIDTH=32.0
PLAYER_EYE_HEIGHT_RANGE=(59.0,68.0)
NORMAL_STEP_RANGE=(16.0,18.0)
MAX_REFERENCE_STEP=24.0
RECOMMENDED_CORRIDOR_WIDTH=128.0
RECOMMENDED_CEILING_HEIGHT=128.0
RECOMMENDED_DOOR_WIDTH_RANGE=(112.0,128.0)
RECOMMENDED_DOOR_HEIGHT=128.0
WALL_THICKNESS_PRESETS={"THIN":8.0,"STANDARD":16.0,"THICK":32.0}

class RoomAreaClass(str,Enum):
    SMALL="SMALL";NORMAL="NORMAL";LARGE="LARGE";VERY_LARGE="VERY_LARGE";ARENA="ARENA"

@dataclass(frozen=True)
class RoomScaleClassification:
    area_units2:float;area_m2:float;size_class:RoomAreaClass;aspect_ratio:float;narrow:bool

def units_to_meters(value):return float(value)*METERS_PER_UNIT
def units_to_millimeters(value):return float(value)*MILLIMETERS_PER_UNIT
def area_units_to_m2(value):return float(value)*SQUARE_METERS_PER_SQUARE_UNIT
def format_units_metric(value,decimals=2):return f"{float(value):g} u  ·  {units_to_meters(value):.{decimals}f} m"
def polygon_area(points):return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(points,points[1:]+points[:1]))/2) if len(points)>=3 else 0.0
def room_scale_classification(points):
    area_u=polygon_area(tuple(points));area_m=area_units_to_m2(area_u)
    size=RoomAreaClass.SMALL if area_m<25 else RoomAreaClass.NORMAL if area_m<120 else RoomAreaClass.LARGE if area_m<400 else RoomAreaClass.VERY_LARGE if area_m<1200 else RoomAreaClass.ARENA
    xs=[p[0] for p in points];ys=[p[1] for p in points];short=min(max(xs)-min(xs),max(ys)-min(ys));aspect=max(max(xs)-min(xs),max(ys)-min(ys))/short if short>0 else float("inf")
    return RoomScaleClassification(area_u,area_m,size,aspect,size in {RoomAreaClass.SMALL,RoomAreaClass.NORMAL} and aspect>=3)
