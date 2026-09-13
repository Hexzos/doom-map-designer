"""True first-person noclip camera used only by FREE spatial views."""
from dataclasses import dataclass
from math import atan2,cos,degrees,radians,sin,sqrt,tan
from time import monotonic


CAMERA_SPEED=320.0
CAMERA_NEAR_CLIP=1.0
CAMERA_FAR_CLIP=131072.0
CAMERA_DEFAULT_VERTICAL_FOV=45.0


@dataclass
class FreeCameraState:
    position:tuple[float,float,float]=(384,-512,256)
    yaw:float=55
    pitch:float=-25
    fov_y:float=CAMERA_DEFAULT_VERTICAL_FOV
    near_clip:float=CAMERA_NEAR_CLIP
    far_clip:float=CAMERA_FAR_CLIP
    @property
    def look_forward(self):
        yaw=radians(self.yaw);pitch=radians(self.pitch);return (sin(yaw)*cos(pitch),cos(yaw)*cos(pitch),sin(pitch))
    @property
    def horizontal_forward(self):
        yaw=radians(self.yaw);return (sin(yaw),cos(yaw),0.0)
    @property
    def horizontal_right(self):
        yaw=radians(self.yaw);return (cos(yaw),-sin(yaw),0.0)
    @property
    def world_up(self):return (0.0,0.0,1.0)


class FirstPersonNoclipController:
    """Continuous camera-local movement with stable world-up and no collision."""
    def __init__(self,state=None,speed=CAMERA_SPEED):self.state=state or FreeCameraState();self.speed=float(speed);self.held={};self._last_tick=None;self.framed=False
    def frame_bounds(self,bounds):
        if not bounds or len(bounds)!=6:return False
        x1,y1,z1,x2,y2,z2=(float(value) for value in bounds);center=((x1+x2)/2,(y1+y2)/2,(z1+z2)/2);extent=max(x2-x1,y2-y1,z2-z1,32.0);distance=max(96.0,extent*1.65)
        self.state.position=(center[0]-distance*.72,center[1]-distance,center[2]+distance*.62);dx,dy,dz=(center[i]-self.state.position[i] for i in range(3));horizontal=sqrt(dx*dx+dy*dy);self.state.yaw=degrees(atan2(dx,dy))%360;self.state.pitch=degrees(atan2(dz,horizontal));self.framed=True;return True
    def look(self,yaw_delta,pitch_delta):self.state.yaw=(self.state.yaw+yaw_delta)%360;self.state.pitch=max(-89,min(89,self.state.pitch+pitch_delta))
    def press(self,direction,multiplier=1):
        self.held[direction]=float(multiplier)
        if self._last_tick is None:self._last_tick=monotonic()
    def release(self,direction):
        self.held.pop(direction,None)
        if not self.held:self._last_tick=None
    def clear_input(self):self.held.clear();self._last_tick=None
    def update(self,dt):
        if not self.held or dt<=0:return False
        forward=self.state.horizontal_forward;right=self.state.horizontal_right;up=self.state.world_up;vectors={"forward":forward,"backward":tuple(-v for v in forward),"right":right,"left":tuple(-v for v in right),"up":up,"down":tuple(-v for v in up)};velocity=[0.0,0.0,0.0]
        for direction,multiplier in self.held.items():
            for index,value in enumerate(vectors[direction]):velocity[index]+=value*multiplier
        magnitude=sqrt(sum(value*value for value in velocity))
        if magnitude<=1e-12:return False
        distance=self.speed*float(dt);self.state.position=tuple(self.state.position[i]+velocity[i]*distance/magnitude for i in range(3));return True
    def tick(self,now=None):
        if not self.held:return False
        now=monotonic() if now is None else now;previous=self._last_tick if self._last_tick is not None else now;self._last_tick=now;return self.update(min(.05,max(0.0,now-previous)))


def projection_focal(height,fov_y):
    if height<=0 or not 1.0<float(fov_y)<179.0:raise ValueError("CAMERA_PROJECTION_INVALID")
    return height/(2*tan(radians(float(fov_y))/2))

def project_point(point,camera,width,height,focal=None):
    # DMD world and authoring data are right-handed with +Z up.  The camera
    # basis is (right, up, forward), therefore up is right × forward.  The old
    # forward × right order reflected Z only in Free View.
    relative=tuple(point[i]-camera.position[i] for i in range(3));forward=camera.look_forward;right=camera.horizontal_right;up=(right[1]*forward[2]-right[2]*forward[1],right[2]*forward[0]-right[0]*forward[2],right[0]*forward[1]-right[1]*forward[0]);depth=sum(relative[i]*forward[i] for i in range(3))
    if depth<=camera.near_clip or depth>camera.far_clip:return None
    focal=projection_focal(height,camera.fov_y) if focal is None else float(focal)
    x=sum(relative[i]*right[i] for i in range(3));y=sum(relative[i]*up[i] for i in range(3));return (width/2+focal*x/depth,height/2-focal*y/depth,depth)
