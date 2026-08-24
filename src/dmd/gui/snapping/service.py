from enum import Enum
from math import floor

from PySide6.QtCore import QObject,Signal

GRID_VALUES=(256,128,64,32,16,8,4,2,1)


class GridService(QObject):
    changed=Signal(int)
    def __init__(self,value=16,parent=None):super().__init__(parent);self._value=16;self.set_value(value)
    @property
    def value(self):return self._value
    @property
    def category(self):
        return "MACRO" if self._value>=64 else "STRUCTURAL" if self._value>=16 else "COMPLEX STRUCTURAL" if self._value==8 else "DETAIL" if self._value==4 else "FINE DETAIL"
    def set_value(self,value):
        if value not in GRID_VALUES:raise ValueError(f"Unsupported DMD grid: {value}")
        if value!=self._value:self._value=value;self.changed.emit(value)
    def visible_levels(self,zoom):
        if zoom<.15:return (256,128,64)
        if zoom<.35:return (128,64,32)
        if zoom<1:return (64,32,16)
        if zoom<2.5:return (32,16,8)
        if zoom<6:return (16,8,4)
        return (8,4,2,1)


class SnapMode(str,Enum):
    GRID="GRID";VERTEX="VERTEX";EDGE="EDGE";CENTER="CENTER";SURFACE="SURFACE";ANGLE="ANGLE";GUIDE="GUIDE"


class SnapService(QObject):
    changed=Signal()
    def __init__(self,grid,parent=None):super().__init__(parent);self.grid=grid;self.enabled={SnapMode.GRID};self.angle_increment=15.0
    def set_enabled(self,mode,enabled):
        mode=SnapMode(mode);self.enabled.add(mode) if enabled else self.enabled.discard(mode);self.changed.emit()
    def snap_value(self,value,spacing=None):
        spacing=float(spacing or self.grid.value)
        return floor(float(value)/spacing+.5)*spacing
    def snap_point(self,x,y):return self.snap_value(x),self.snap_value(y)
    def snap_angle(self,value):return self.snap_value(value,self.angle_increment)
    def nearest_vertex(self,point,vertices,tolerance=8):
        candidates=sorted(vertices,key=lambda item:((item[0]-point[0])**2+(item[1]-point[1])**2,item))
        if not candidates:return None
        candidate=candidates[0]
        return candidate if (candidate[0]-point[0])**2+(candidate[1]-point[1])**2<=tolerance**2 else None
