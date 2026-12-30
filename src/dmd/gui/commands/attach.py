"""Cardinal proposals over the existing Layout and RoomPair transactions."""
from dataclasses import dataclass,replace
from copy import deepcopy
from dmd.project.modular_layout import Layout,stage_layout,place_layout,has_site
from dmd.project.generative_spatial import ProjectSpatialGeometry
from dmd.project.physical_editing import PhysicalEditingService
from dmd.project.generative_preview import PreviewFrame,PreviewWireframe
from dmd.project.validation import validate_project
from dmd.core.geometry import create_box_brush
from .room_pair import RoomPairCommand,shell,connected_shell,corridor_receipt,shaped_shell,wall_span

ROOMS={'Compact':(128,128,128),'Small':(192,256,128),'Standard':(256,256,160),
       'Medium':(512,384,192),'Large':(768,512,256),'Hall':(1024,768,384),'Hangar':(2048,1536,512)}
PROFILES={'Service':(48,96),'Standard':(64,112),'Industrial':(96,128),'Double':(128,128),
          'Large':(192,160),'Hangar':(256,192)}
ROUTES={'Straight':(0,), 'Coupler':(0,), 'L left':(0,1),'L right':(0,-1),
        'Transition to Industrial':(0,0),'Diagonal left':(0,), 'Diagonal right':(0,), 'Offset':(0,1,0),'Detour':(0,1,0,-1,0),
        'U left':(0,1,2),'U right':(0,-1,2),'S left':(0,1,0,-1,0,1,0),
        'S right':(0,-1,0,1,0,-1,0),'Zigzag':(0,1,0,1,0),'Zigzag right':(0,-1,0,-1,0)}
STYLES=('Industrial/UAC','Ancient','Fortress','Urban','Classic Infernal','Laboratory','Infrastructure')


@dataclass(frozen=True)
class Port:
    owner:str
    brush:str
    deck:str
    axis:int
    sign:int
    point:tuple
    base:float
    clear:tuple
    local:tuple
    thickness:float=0
    state:str='AVAILABLE'
    diagnostic:str=''
    opening:str|None=None
    @property
    def normal(self):return tuple(self.sign if i==self.axis else 0 for i in range(3))
    @property
    def tangent(self):return (1,0,0) if self.axis==2 else (-self.normal[1],self.normal[0],0)
    @property
    def label(self):return ('+' if self.sign>0 else '-')+'XYZ'[self.axis]
    @property
    def id(self):return self.owner,self.brush,self.label


def ports(project,owner,profile,grid):
    obj=next((o for o in project.physical_world.objects if o.id==owner),None)
    if not obj or any(obj.properties.get(k) for k in ('physical_locked','physical_hidden','generation','structural_replacement')):
        raise ValueError('Select an unlocked rectangular room.')
    geo=ProjectSpatialGeometry()
    source=next((s for s in project.semantic_world.objects if s.id==obj.semantic_object_id),None)
    if source and source.properties.get('layout',{}).get('bevel'):
        outer,inner,walls=shaped_shell(obj,source,geo)
    elif len(obj.brushes)==6 and not corridor_receipt(obj):
        outer,inner,walls=shell(obj,geo)
    else:
        outer,inner,walls=connected_shell(obj,geo,project.physical_world,project.semantic_world.objects)
    deck=obj.properties.get('deck_id')
    if not deck:raise ValueError('Select a built room on a Deck.')
    width,height=profile
    for (axis,side),index in walls.items():
        if axis==2:continue
        u=1-axis
        left,right=wall_span(obj,index,axis,inner,geo)
        start=round((left+right-width)/(2*grid))*grid
        if start-16<left or start+width+16>right or inner[2][1]-inner[2][0]<height:continue
        point=[0,0,inner[2][0]+height/2]
        point[axis]=outer[axis][side]
        point[u]=start+width/2
        yield Port(owner,PhysicalEditingService().brush_ids(obj)[index],deck,axis,2*side-1,
                   tuple(point),inner[2][0],profile,tuple(point[i]-outer[i][0] for i in range(3)),abs(inner[axis][side]-outer[axis][side]))


@dataclass(frozen=True)
class Module:
    x:int=256
    y:int=256
    height:int=160
    wall:int=16
    bevel:int=0
    facets:int=1
    style:str=STYLES[0]

    def size(self,grid):
        if grid not in (8,16) or any(type(v)!=int or v%grid for v in (self.x,self.y,self.height,self.wall,self.bevel)):
            raise ValueError('Use Grid 8 or 16 and matching dimensions.')
        if not (96<=min(self.x,self.y) and max(self.x,self.y)<=2048 and 128<=self.height<=512 and
                8<=self.wall<=64 and self.bevel>=0 and self.style in STYLES):
            raise ValueError('Check interior size (96-2048), height (128-512) and wall (8-64).')
        return self.x+2*self.wall,self.y+2*self.wall


def direction(port,turn):
    if turn==2:return tuple(-v for v in port.normal)
    return port.normal if not turn else tuple(turn*v for v in port.tangent)


def plan(project,grid,module,deck,origin,port=None,route='Straight',run=128,rotation=0,
         overrides=(),reservations=None,end_port=None):
    """No live mutations. Only local lists and the groups changed by Connect are replaced."""
    geo=ProjectSpatialGeometry()
    proposal=result=None
    staged=project
    before={o.id for o in project.physical_world.objects}
    affected=set()
    removed=[]
    def insert(m,x,y,z):
        nonlocal staged,proposal,result
        w,d=m.size(grid)
        if any(abs(n)>32768 for n in (x,y,x+w,y+d,z-m.wall,z+m.height+m.wall)):
            raise ValueError('Move closer to the project origin.')
        spec=Layout(deck,'ROOM',0,x,y,w,96,m.height,m.wall,128,z,0,d,m.bevel,m.style,m.facets)
        if has_site(staged):
            staged,proposal,result,_=place_layout(staged,spec,grid,reservations,preview_only=True)
        else:
            staged,proposal,result,_=stage_layout(staged,spec,grid,reservations)
        return staged.physical_world.objects[-1].id
    if rotation not in (0,90,180,270):raise ValueError('Choose a quarter turn.')
    if rotation%180:module=replace(module,x=module.y,y=module.x)
    if port is None:
        last=insert(module,*origin)
    else:
        if port.deck!=deck or port not in ports(project,port.owner,port.clear,grid):
            raise ValueError('The chosen wall is no longer available.')
        if route not in ROUTES or port.clear not in PROFILES.values():raise ValueError('Unsupported route or passage.')

        if type(run)!=int or run%grid or not 32<=run<=2048:raise ValueError('Choose a grid length from 32 to 2048.')
        turns=ROUTES[route]
        if end_port:
            if end_port not in ports(project,end_port.owner,end_port.clear,grid):
                raise ValueError('Receiving port changed. Pick it again.')
            if end_port.owner==port.owner or end_port.deck!=deck or end_port.base!=port.base:
                raise ValueError('Pick another room on the same level.')
            if len(turns)==1:
                staged=deepcopy(project)
            if end_port.normal!=tuple(-v for v in direction(port,turns[-1])):
                raise ValueError('Choose a receiving wall facing the final leg.')
        last=port.owner
        for i,turn in enumerate(turns):
            normal=direction(port,turn)
            clear=PROFILES['Industrial'] if i and route=='Transition to Industrial' else port.clear
            if i:
                port_i=next((p for p in ports(staged,last,clear,grid) if p.normal==normal),None)
                if not port_i:raise ValueError('Bend needs a longer free wall.')
            else:port_i=port
            # A bend uses a sealed intermediate chamber. Reuse the same wall cuts.
            side=max(128,port.clear[0]+32)
            m=module if i==len(turns)-1 else Module(side,side,module.height,16,style=module.style)
            distance=64 if route=='Coupler' else run
            if i<len(overrides):m,distance=overrides[i]
            if type(distance)!=int or distance%grid or not 32<=distance<=2048:
                raise ValueError('Choose rectangular modules and grid-aligned lengths from 32 to 2048.')
            final=bool(end_port and i==len(turns)-1)
            size=m.size(grid)
            a=port_i.axis
            u=1-a
            if final:
                distance=port_i.sign*(end_port.point[a]-port_i.point[a])
                if not 32<=distance<=2048 or (not route.startswith('Diagonal') and end_port.point[u]!=port_i.point[u]):
                    raise ValueError('Align the final leg by adjusting the preceding runs.')
            elif end_port and i==len(turns)-2 and normal!=direction(port,turns[-1]):
                distance=port_i.sign*(end_port.point[a]-port_i.point[a])-size[a]/2
                if distance%grid or not 32<=distance<=2048:
                    raise ValueError('The bend does not fit. Change the earlier runs or the route.')
            if final and route=='Coupler' and distance!=64:
                raise ValueError('Coupler needs exactly 64 units.')
            pos=list(port_i.point)
            pos[a]+=port_i.sign*distance-(size[a] if port_i.sign<0 else 0)
            drift=0
            if route.startswith('Diagonal'):
                if distance<96 or clear[0]<64:
                    raise ValueError('Diagonal requires run >= 96 and clear width >= 64.')
                drift=(distance-64)*port.tangent[u]*(1 if route.endswith('left') else -1)
                pos[u]+=drift
            pos[u]-=size[u]/2
            if not final and any(v%grid for v in pos[:2]):raise ValueError('Centre misses Grid. Change width by one grid step.')
            target=end_port.owner if final else insert(m,*pos[:2],port.base)
            opposite=next((p for p in ports(staged,target,clear,grid) if p.normal==tuple(-v for v in normal)),None)
            if (final and (not opposite or opposite.id!=end_port.id)) or not opposite or opposite.point[u]!=port_i.point[u]+drift:
                raise ValueError('Opening does not fit the receiving wall.')
            cmd=RoomPairCommand(staged,(last,target),'Connect',grid,None,profile=clear,centre_at=port_i.point[u],drift=drift,run_axis=a)
            # Check all supplied external reservations against the full corridor.
            corridor=cmd.after[-1]
            corridor.properties['deck_id']=deck
            if 'restore_v1' in corridor.properties:
                from .network import record
                corridor.properties.pop('restore_v1')
                record(corridor,cmd.before,cmd.after[:2])
            bounds=[geo.bounds(b) for b in corridor.brushes]
            limits=tuple(fn(getattr(b,k) for b in bounds) for fn,keys in
                        ((min,('min_x','min_y','min_z')),(max,('max_x','max_y','max_z'))) for k in keys)
            from dmd.project.modular_layout import _validate_site
            from dmd.project.model import DMDProject,SemanticObject
            local=DMDProject(project.identity,decks=deepcopy(staged.decks))
            x,y,z,X,Y,Z=limits
            local.semantic_world.objects.append(SemanticObject('probe','Passage','CORRIDOR',deck,
                footprint=((x,y),(X,y),(X,Y),(x,Y)),base_z=z+16,height=Z-z-32,thickness=16,construction='HOLLOW'))
            _validate_site(staged,local,spec_for_deck(deck),grid,reservations)
            cmd.redo()
            if last in before:
                removed.extend(cmd.originals[:1] if port_i.sign>0 else cmd.originals[1:])
            if final:
                removed.extend(cmd.originals[1:] if port_i.sign>0 else cmd.originals[:1])
                affected.add(target)
            affected.add(last)
            last=target
    return finish(staged,proposal,result,grid,before,affected,removed,last)


def finish(staged,proposal,result,grid,before,affected,removed,last):
    geo=ProjectSpatialGeometry()
    validate_project(staged)
    def wire(key,brush):
        metrics=geo._metrics(brush)
        return PreviewWireframe(key,metrics.vertices,metrics.edges)
    wires=[]
    for o in staged.physical_world.objects:
        if o.id in before and o.id not in affected:continue
        for j,b in enumerate(o.brushes):
            if any(abs(v/grid-round(v/grid))>1e-6 for pt in geo.vertices(b) for v in pt):
                raise ValueError('Wall cuts must match the active grid.')
            wires.append(wire(str(len(wires)),b))
    frame=PreviewFrame('attach',tuple(wires),tuple(wire(str(i),b) for i,b in enumerate(removed)))
    return staged,proposal,result,frame,last


def spec_for_deck(deck):
    return Layout(deck,'ROOM',0,0,0,160,96,160,16,128)
