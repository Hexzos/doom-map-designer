from dataclasses import dataclass
from enum import Enum
from math import cos,radians,sin


class TransformSpace(str,Enum):WORLD="WORLD";LOCAL="LOCAL"
class PivotMode(str,Enum):MEDIAN="MEDIAN";ACTIVE="ACTIVE";INDIVIDUAL="INDIVIDUAL";CUSTOM="CUSTOM"


@dataclass(frozen=True)
class TransformValues:
    x:float=0;y:float=0;z:float=0;rotation:float=0;scale_x:float=1;scale_y:float=1


class TransformService:
    @staticmethod
    def constrained_rotation(degrees_value,precision=False,increment=45.0):
        value=float(degrees_value)
        return round(value/float(increment))*float(increment) if precision else value
    def translated_footprint(self,footprint,dx,dy):return tuple((x+dx,y+dy) for x,y in footprint)
    def rotated_footprint(self,footprint,degrees,pivot=(0,0)):
        angle=radians(degrees);c=cos(angle);s=sin(angle);px,py=pivot
        return tuple((px+(x-px)*c-(y-py)*s,py+(x-px)*s+(y-py)*c) for x,y in footprint)
    def scaled_footprint(self,footprint,sx,sy,pivot=(0,0)):
        px,py=pivot;return tuple((px+(x-px)*sx,py+(y-py)*sy) for x,y in footprint)
