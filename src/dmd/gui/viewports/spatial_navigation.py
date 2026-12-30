from dataclasses import dataclass
from enum import Enum
from math import atan2,cos,degrees,hypot,radians,sin
from time import monotonic

from PySide6.QtCore import Qt
from dmd.gui.viewports.first_person_noclip import FirstPersonNoclipController,FreeCameraState


class SpatialView(str,Enum):
    FREE="Free";PERSPECTIVE="Perspective";TOP="Top";BOTTOM="Bottom";FRONT="Front";BACK="Back";LEFT="Left";RIGHT="Right";ORBITAL="Orbital"


ORTHOGRAPHIC_VIEWS=frozenset({SpatialView.TOP,SpatialView.BOTTOM,SpatialView.FRONT,SpatialView.BACK,SpatialView.LEFT,SpatialView.RIGHT})
CAMERA_SPEED=320.0
CAMERA_FAST_MULTIPLIER=3.0
CAMERA_PRECISION_MULTIPLIER=.25
CAMERA_TAP_SECONDS=1/120
CAMERA_TICK_MS=16
CAMERA_NEAR_CLIP=1.0  # Stable close-inspection target for a future depth-buffer renderer.


@dataclass
class CameraState:
    position:tuple[float,float,float]=(384,-512,256)
    target:tuple[float,float,float]=(0,0,64)
    distance:float=768
    yaw:float=55
    pitch:float=-25
    view:SpatialView=SpatialView.FREE
    pan_x:float=0
    pan_y:float=0
    fov_y:float=45.0
    near_clip:float=1.0
    far_clip:float=131072.0
    @property
    def look_forward(self):
        yaw=radians(self.yaw);pitch=radians(self.pitch);return (sin(yaw)*cos(pitch),cos(yaw)*cos(pitch),sin(pitch))
    @property
    def horizontal_right(self):
        yaw=radians(self.yaw);return (cos(yaw),-sin(yaw),0.0)


class SpatialNavigationService:
    """Per-view state router; FREE delegates only to FirstPersonNoclipController."""
    def __init__(self,mode=SpatialView.FREE):
        self.mode=SpatialView(mode);self.states={view:CameraState(view=view) for view in SpatialView if view is not SpatialView.FREE};self.free=FirstPersonNoclipController();self.free.state.view=SpatialView.FREE
    @property
    def state(self):return self.free.state if self.mode is SpatialView.FREE else self.states[self.mode]
    @property
    def held(self):return self.free.held
    @property
    def _last_tick(self):return self.free._last_tick
    @_last_tick.setter
    def _last_tick(self,value):self.free._last_tick=value
    def set_mode(self,mode):self.clear_input();self.mode=SpatialView(mode);return self.state
    def reset_current(self):
        if self.mode is SpatialView.FREE:self.free=FirstPersonNoclipController();self.free.state.view=SpatialView.FREE
        else:self.states[self.mode]=CameraState(view=self.mode)
        return self.state
    def reset_all(self):self.states={view:CameraState(view=view) for view in SpatialView if view is not SpatialView.FREE};self.free=FirstPersonNoclipController();self.free.state.view=SpatialView.FREE;return self.state
    def move(self,direction,seconds=.1,multiplier=1):
        if self.mode is not SpatialView.FREE:return False
        self.free.press(direction,multiplier);changed=self.free.update(seconds);self.free.release(direction);return changed
    def press(self,direction,multiplier=1):
        if self.mode is not SpatialView.FREE:return False
        self.free.press(direction,multiplier);return True
    def release(self,direction):self.free.release(direction)
    def tick(self,now=None):return self.free.tick(now) if self.mode is SpatialView.FREE else False
    def update(self,dt):return self.free.update(dt) if self.mode is SpatialView.FREE else False
    def look(self,yaw_delta,pitch_delta):
        if self.mode is not SpatialView.FREE:return False
        self.free.look(yaw_delta,pitch_delta);return True
    def rotate_perspective_quarter(self,direction=1):
        """Orbit the persistent Perspective camera through four world quadrants."""
        if self.mode is not SpatialView.PERSPECTIVE:return False
        state=self.states[SpatialView.PERSPECTIVE];tx,ty,tz=state.target;px,py,pz=state.position;dx,dy=px-tx,py-ty
        if int(direction)>=0:dx,dy=dy,-dx
        else:dx,dy=-dy,dx
        state.position=(tx+dx,ty+dy,pz);look_x,look_y,look_z=tx-state.position[0],ty-state.position[1],tz-pz;horizontal=hypot(look_x,look_y)
        state.yaw=degrees(atan2(look_x,look_y))%360;state.pitch=degrees(atan2(look_z,horizontal))
        return True
    def orbit_perspective(self,yaw_delta,pitch_delta):
        if self.mode is not SpatialView.PERSPECTIVE:return False
        state=self.states[SpatialView.PERSPECTIVE];state.yaw=(state.yaw+float(yaw_delta))%360;state.pitch=max(-89,min(89,state.pitch+float(pitch_delta)));forward=state.look_forward;state.position=tuple(state.target[i]-forward[i]*state.distance for i in range(3));return True
    def pan_perspective(self,right_amount,up_amount):
        if self.mode is not SpatialView.PERSPECTIVE:return False
        state=self.states[SpatialView.PERSPECTIVE];right=state.horizontal_right;delta=(right[0]*right_amount,right[1]*right_amount,float(up_amount));state.position=tuple(state.position[i]+delta[i] for i in range(3));state.target=tuple(state.target[i]+delta[i] for i in range(3));return True
    def dolly_perspective(self,factor):
        if self.mode is not SpatialView.PERSPECTIVE:return False
        state=self.states[SpatialView.PERSPECTIVE];state.distance=max(32,state.distance*float(factor));forward=state.look_forward;state.position=tuple(state.target[i]-forward[i]*state.distance for i in range(3));return True
    def clear_input(self):self.free.clear_input()
    @staticmethod
    def direction_for_key(key,modifiers=Qt.KeyboardModifier.NoModifier):
        # DMD Standard safe fallback. Keypad digits are optional aliases.
        arrows={Qt.Key.Key_Up:"forward",Qt.Key.Key_Down:"backward",Qt.Key.Key_Left:"left",Qt.Key.Key_Right:"right",Qt.Key.Key_PageUp:"up",Qt.Key.Key_PageDown:"down"}
        if key in arrows:return arrows[key]
        return {Qt.Key.Key_8:"forward",Qt.Key.Key_2:"backward",Qt.Key.Key_4:"left",Qt.Key.Key_6:"right",Qt.Key.Key_9:"up",Qt.Key.Key_3:"down"}.get(key) if modifiers & Qt.KeyboardModifier.KeypadModifier else None
    @staticmethod
    def speed_multiplier(modifiers):
        if modifiers & Qt.KeyboardModifier.ShiftModifier:return CAMERA_FAST_MULTIPLIER
        if modifiers & Qt.KeyboardModifier.ControlModifier:return CAMERA_PRECISION_MULTIPLIER
        return 1
