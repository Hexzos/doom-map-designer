"""Vertical assembly on detached Layout groups. All installation belongs to Attach."""
from copy import deepcopy
from dataclasses import replace
from math import hypot
from dmd.core.geometry import create_box_brush, Plane
from dmd.core.straight_staircase import StraightStaircase
from dmd.core.vertical_connector import ConnectorAnchor, ConnectorStop, VerticalConnector, VerticalConnectorType
from dmd.project.model import DMDProject, SemanticObject, new_id
from dmd.project.physical_editing import PhysicalEditingService, create_manual_block
from dmd.project.modular_layout import _validate_site
from .attach import (Port, Module, ProjectSpatialGeometry, ports, plan, finish, shell,
                     connected_shell, spec_for_deck, corridor_receipt)

SHAFTS=('Direct vertical','Vertical shaft','Elevator shaft')
FLIGHTS=('Straight stair','L stair','U stair','Straight ramp','L ramp','Inclined corridor')
geo=ProjectSpatialGeometry()
edit=PhysicalEditingService()


def box(*limits):
    return create_box_brush(*limits,material='textures/common/caulk')


def group(p,key):
    matches=[o for o in p.physical_world.objects if o.id==key]
    if len(matches)!=1:raise ValueError('STALE: select the room again.')
    return matches[0]


def restore_caps(obj,geom):
    # Reconstruct the reference slab for the existing wall coverage check only.
    clone=deepcopy(obj)
    ids=edit.brush_ids(obj)
    parts=list(obj.brushes)
    indexes=list(range(len(parts)))
    for rec in obj.properties['vertical_caps']:
        slots=[ids.index(k) for k in rec['pieces']]
        full=box(*rec['bounds'])
        expected=geom.subtract(full,box(*rec['cut']))
        # A quarter turn can reverse which pair of strips spans the slab.
        # Verify equality of the union, not the decomposition order.
        actual=[parts[i] for i in slots]
        if len(set(slots))!=len(expected) or len(slots)!=4:
            raise ValueError('STALE: incomplete slab.')
        for i,br in enumerate(actual):
            if geom.subtract(br,full) or geom.intersects(br,box(*rec['cut'])) or any(
                    geom.intersects(br,other) for other in actual[:i]):
                raise ValueError('STALE: invalid slab fragments.')
            expected=[piece for part in expected for piece in geom.subtract(part,br)]
        if expected:raise ValueError('STALE: slab opening changed.')
        parts[slots[0]]=full
        for i in slots[1:]:parts[i]=None
    indexes=[i for i,b in enumerate(parts) if b is not None]
    clone.brushes=tuple(parts[i] for i in indexes)
    clone.properties.pop('vertical_caps')
    return clone,indexes


def inspect(p,key):
    obj=group(p,key)
    if not any(s.id==obj.semantic_object_id and s.kind=='ROOM' for s in p.semantic_world.objects):
        raise ValueError('INCOMPATIBLE: slabs require a native room.')
    if not obj.semantic_object_id or corridor_receipt(obj) or any(obj.properties.get(k) for k in
            ('physical_locked','physical_hidden','generation','structural_replacement')):
        raise ValueError('INCOMPATIBLE: choose an unlocked rectangular Layout room.')
    if len(obj.brushes)==6:return shell(obj,geo)
    return connected_shell(obj,geo,p.physical_world,p.semantic_world.objects)


def caps(p,key,clear,grid):
    obj=group(p,key)
    outer,inner,_=inspect(p,key)
    deck=obj.properties.get('deck_id')
    if not deck:raise ValueError('Missing Deck.')
    for side in (0,1):
        normal=2*side-1
        rec=next((r for r in obj.properties.get('vertical_caps',[]) if r['sign']==normal),None)
        pt=[round((sum(inner[i])-clear[i])/(2*grid))*grid+clear[i]/2 for i in (0,1)]
        pt.append(outer[2][side])
        state='AVAILABLE'
        reason=''
        if rec:
            state,reason='OCCUPIED','Slab already connected'
        elif any(pt[i]-clear[i]/2<inner[i][0]+16 or pt[i]+clear[i]/2>inner[i][1]-16 for i in (0,1)):
            state,reason='INSUFFICIENT_CLEARANCE','Reduce width or depth to leave a 16 unit rim'
        idx=0 if not side else 1+sum(len(r['pieces'])-1 for r in obj.properties.get('vertical_caps',[]) if r['sign']==-1)
        b=geo._metrics(obj.brushes[idx]).bounds
        if not rec and (b[2+3*side]!=pt[2] or b[5-3*side]!=inner[2][side]):
            state,reason='INCOMPATIBLE','Slab support changed'
        yield Port(key,edit.brush_ids(obj)[idx],deck,2,normal,tuple(pt),inner[2][0],clear,
                   tuple(pt[i]-outer[i][0] for i in range(3)),abs(inner[2][side]-pt[2]),state,reason,
                   rec['source'] if rec else None)


def split(obj,port,cut):
    idx=edit.brush_ids(obj).index(port.brush)
    original=obj.brushes[idx]
    pieces=geo.subtract(original,box(*cut))
    if len(pieces) not in ((4,) if port.axis==2 else (2,3)):
        raise ValueError('Cannot certify the cut. Leave more space around the opening.')
    props=edit.mark_modified(obj,'CONNECT')
    keys=[new_id('brush') for _ in pieces]
    props['brush_ids'][idx:idx+1]=keys
    if props.get('brush_roles'):
        roles=list(props['brush_roles'])
        roles[idx:idx+1]=[roles[idx]]*len(keys)
        props['brush_roles']=roles
    if props.get('room_pair_edit'):
        props['previous_room_edits']=[*props.get('previous_room_edits',()),props['room_pair_edit']]
    rec=dict(action='Level connection',source=port.brush,pieces=keys,cut=list(cut),
             bounds=list(geo._metrics(original).bounds),sign=port.sign)
    props['room_pair_edit']=rec
    if port.axis==2:props['vertical_caps']=[*props.get('vertical_caps',()),rec]
    obj.properties=props
    obj.brushes=(*obj.brushes[:idx],*pieces,*obj.brushes[idx+1:])
    if any(geo.intersects(b,box(*cut)) for b in obj.brushes):
        raise ValueError('Obstructed opening.')
    return original


def reserve(p,deck,bounds,grid,reservations):
    x,y,z,X,Y,Z=bounds
    local=DMDProject(p.identity,decks=deepcopy(p.decks))
    local.semantic_world.objects.append(SemanticObject('probe','Level link','CORRIDOR',deck,
        footprint=((x,y),(X,y),(X,Y),(x,Y)),base_z=z+8,height=Z-z-16,thickness=8,construction='HOLLOW'))
    _validate_site(p,local,spec_for_deck(deck),grid,reservations)


def passage(a,b,kind,run,t,riser):
    width,head=a.clear
    axis=a.axis
    n=a.sign
    u=1-axis
    start=a.point[axis]
    y=a.point[u]-width/2
    low,high=sorted((a.base,b.base))
    rise=high-low
    def bounds(i,j,l,r,z,Z):
        x,X=sorted((start+n*i,start+n*j))
        return (x,l,z,X,r,Z) if not axis else (l,x,z,r,X,Z)
    def block(*args):return box(*bounds(*args))
    # Flat cover and two sealed end returns surround the inclined free space.
    envelope=bounds(0,run,y-t,y+width+t,low-t,high+head+t)
    pieces=[block(0,run,y-t,y+width+t,high+head,high+head+t),
            block(0,run,y-t,y,low-t,high+head),
            block(0,run,y+width,y+width+t,low-t,high+head)]
    reverse=a.base>b.base
    def along(i,j):
        return (run-j,run-i) if reverse else (i,j)
    pieces.append(block(*along(0,t),y,y+width,low+head,high+head))
    # Level approaches at both ends keep the frame outside the slope.
    pieces.append(block(*along(0,32),y,y+width,low-t,low))
    pieces.append(block(*along(run-32,run),y,y+width,low-t,high))
    length=run-64
    if length<=0:raise ValueError('Allow 32 units at each end.')
    if 'stair' in kind:
        count=rise//riser
        if not count or rise%riser or length%count or length/count<32:
            raise ValueError('Use equal rises and treads of at least 32 plus two 32 unit approaches.')
        def anchor(d,z):
            i=run-d if reverse else d
            x=start+n*i
            return ConnectorAnchor(*( (x,y+width/2) if not axis else (y+width/2,x) ),z,a.deck)
        stops=(ConnectorStop('low',anchor(32,low)),ConnectorStop('high',anchor(run-32,high)))
        stairs=StraightStaircase(VerticalConnector('link','Flight',VerticalConnectorType.STAIRCASE,stops),
                                 width,riser,length/count,'textures/common/caulk',riser)
        for br in stairs.generate_brushes():
            x0,y0,_,x1,y1,z=geo._metrics(br).bounds
            pieces.append(box(x0,y0,low-t,x1,y1,z))
    else:
        if rise*2>length:raise ValueError('Increase the run. Maximum slope 1:2.')
        slope=rise/length
        br=block(32,run-32,y,y+width,low-t,high)
        # Replace only the upward plane with a normalized plane through the endpoints.
        dx=n*(-1 if reverse else 1)*slope
        offset=dx*(start+n*(run-32 if reverse else 32))-low
        norm=hypot(dx,1)
        index=next(i for i,p in enumerate(br.planes) if p.c==1)
        br.planes[index]=Plane(*((0,-dx/norm) if axis else (-dx/norm,0)),1/norm,offset/norm)
        pieces.append(br)
    cuts=[bounds(-a.thickness,0,y,y+width,a.base,a.base+head),
          bounds(run,run+b.thickness,y,y+width,b.base,b.base+head)]
    return envelope,pieces,cuts


def levels(project,grid,module,port,kind,rise,run=320,t=16,riser=16,deck=None,
           reservations=None,landing=160,rotation=0,end_port=None):
    if grid not in (8,16) or any(x%grid for x in (*port.clear,rise,run,t,riser,landing)):
        raise ValueError('Match all lengths to Grid 8 or 16.')
    if len(port.clear)!=2 or min(port.clear)<48 or max(port.clear)>512:
        raise ValueError('Clear section must be between 48 and 512.')
    if not 16<=abs(rise)<=1024 or t not in (8,16,32) or riser not in (8,16):
        raise ValueError('Rise 16?1024, casing 8/16/32 and step 8/16 required.')
    if rotation%180:module=replace(module,x=module.y,y=module.x)
    if module.bevel or kind not in SHAFTS+FLIGHTS:
        raise ValueError('Use a square-corner destination.')
    if (port.axis==2)!=(kind in SHAFTS):
        raise ValueError('Pick a slab for a shaft or wall for stairs and ramps.')
    if port.axis!=2 and port.clear not in ((48,96),(64,112),(96,128),(128,128),(192,160),(256,192)):
        raise ValueError('Select a certified passage profile.')
    if port.state!='AVAILABLE':raise ValueError(port.state+': '+port.diagnostic)
    deck=deck or port.deck
    before={o.id for o in project.physical_world.objects}
    if end_port:
        if kind.startswith(('L ','U ')) or port.owner==end_port.owner or port.normal!=tuple(-v for v in end_port.normal):
            raise ValueError('Pick opposing ports for a straight level change.')
        if end_port.state!='AVAILABLE' or end_port.clear!=port.clear:
            raise ValueError('Incompatible receiving opening.')
        deck=end_port.deck
        rise=end_port.base-port.base
        if port.axis==2:
            if port.sign*rise<=0:raise ValueError('Pick the floor above or ceiling below.')
        else:
            run=port.sign*(end_port.point[port.axis]-port.point[port.axis])
        if not 16<=abs(rise)<=1024 or rise%grid or (port.axis!=2 and (not 96<=run<=2048 or run%grid)):
            raise ValueError('Existing gap or rise is outside the supported range.')
    staged=deepcopy(project) if end_port else project
    proposal=result=None
    removed=[]
    changed=set()
    turns={'L stair':[0,1],'U stair':[0,1,2],'L ramp':[0,1]}.get(kind,[0])
    legs=2 if len(turns)>1 else 1
    if rise%(grid*legs):raise ValueError('Split the rise evenly between flights on Grid.')
    if port.axis!=2 and (not 96<=run<=2048 or min(port.clear)<48 or port.clear[1]<96):
        raise ValueError('Check run 96?2048 and clear height at least 96.')
    if reservations is not None:reservations=tuple(reservations)
    last=port.owner
    for i,turn in enumerate(turns):
        final=i==len(turns)-1
        m=module if final else Module(landing,landing,max(160,module.height),16)
        size=m.size(grid)
        if not i:
            a=port
            find=caps if a.axis==2 else ports
            if a not in find(staged,last,a.clear,grid):raise ValueError('STALE: select a free support again.')
        else:
            normal=port.tangent if turn==1 else tuple(-v for v in port.normal)
            a=next((p for p in ports(staged,last,port.clear,grid) if p.normal==normal),None)
            if not a:raise ValueError('Increase landing size for the turn.')
        pos=list(a.point[:2])
        if a.axis==2:
            z=a.base+a.sign*abs(rise)
            for j in (0,1):pos[j]-=size[j]/2
        else:
            z=a.base+(0 if kind=='U stair' and i==1 else rise/legs)
            pos[a.axis]+=a.sign*run-(size[a.axis] if a.sign<0 else 0)
            pos[1-a.axis]-=size[1-a.axis]/2
        if any(x%grid for x in pos):raise ValueError('Change room width or opening by a grid step to align centres.')
        if end_port:target=end_port.owner
        else:staged,proposal,result,_,target=plan(staged,grid,m,deck,(*pos,z),reservations=reservations)
        b=next((p for p in find(staged,target,a.clear,grid)
                if p.normal==tuple(-x for x in a.normal) and p.state=='AVAILABLE'),None)
        if not b or (end_port and b!=end_port) or any(a.point[j]!=b.point[j] for j in range(2) if j!=a.axis):
            raise ValueError('Opening does not fit destination. Increase room size.')
        if a.axis!=2:
            for support in (a,b):
                outer,inner,_=inspect(staged,support.owner)
                u=1-a.axis
                half=a.clear[0]/2+t
                if (a.point[u]-half<outer[u][0] or a.point[u]+half>outer[u][1]
                        or support.base+a.clear[1]>inner[2][1]):
                    raise ValueError('Check frame support and headroom.')
        if a.axis==2:
            x,y=(a.point[j]-a.clear[j]/2 for j in range(2))
            X,Y=x+a.clear[0],y+a.clear[1]
            if a.sign*(b.point[2]-a.point[2])<grid:
                raise ValueError('Increase floor-to-floor rise beyond room height and both slabs.')
            lo,hi=sorted((a.point[2],b.point[2]))
            for support in (a,b):
                outer,_,_=inspect(staged,support.owner)
                if (x-t<outer[0][0] or X+t>outer[0][1] or y-t<outer[1][0] or Y+t>outer[1][1]):
                    raise ValueError('Shaft casing exceeds slab support.')
            envelope=(x-t,y-t,lo,X+t,Y+t,hi)
            pieces=geo.subtract(box(*envelope),box(x,y,lo,X,Y,hi))
            if len(pieces)!=4:raise ValueError('Shaft lining failed.')
            cuts=[]
            for p in (a,b):
                l,h=sorted((p.point[2],p.point[2]-p.sign*p.thickness))
                cuts.append((x,y,l,X,Y,h))
        elif z==a.base:
            from .room_pair import RoomPairCommand
            cmd=RoomPairCommand(staged,(last,target),'Connect',grid,None,profile=a.clear,centre_at=a.point[1-a.axis])
            cmd.after[-1].properties['deck_id']=deck
            vs=[v for br in cmd.after[-1].brushes for v in geo.vertices(br)]
            reserve(staged,deck,tuple(fn(c) for fn in (min,max) for c in zip(*vs)),grid,reservations)
            cmd.redo()
            last=target
            continue
        else:
            envelope,pieces,cuts=passage(a,b,kind,run,t,riser)
        reserve(staged,deck,envelope,grid,reservations)
        # Keep the whole connector and both throats clear, including physical
        # openings and externally supplied reservations at the supporting slabs.
        from dmd.project.generative_spatial import capture_query_data
        from dmd.core.generative.contracts import GeneratedCandidate, SemanticScope
        from dmd.project.generative_context import capture_context
        from dmd.core.generative.spatial import SpatialQueries,ConstraintState
        if reservations or staged.physical_world.openings:
            ctx=capture_context(staged,scope=SemanticScope.DECK,deck_id=deck,grid_step=grid)
            data=capture_query_data(staged,staged.semantic_world.objects,reservations)
            queries=SpatialQueries(replace(ctx,query_data=data),geo)
            for cut in cuts:
                candidate=GeneratedCandidate.from_brush('throat',(),box(*cut))
                if queries.respects_openings(candidate).state is not ConstraintState.SATISFIED or (
                        reservations and queries.respects_reservations(candidate).state is not ConstraintState.SATISFIED):
                    raise ValueError('Opening or reservation conflicts with the cut.')
        for j,br in enumerate(pieces):
            if any(geo.intersects(br,other) for other in pieces[:j]):
                raise ValueError('Connector components overlap.')
        world=staged.physical_world
        for p,cut in zip((a,b),cuts):
            obj=deepcopy(group(staged,p.owner))
            if any(geo.intersects(br,box(*cut)) for o in world.objects if o.id!=p.owner for br in o.brushes):
                raise ValueError('The opening is obstructed.')
            original=split(obj,p,cut)
            world.objects[world.objects.index(group(staged,p.owner))]=obj
            if p.owner in before:
                removed.append(original)
                changed.add(p.owner)
        link=create_manual_block(kind,envelope)
        link.brushes=tuple(pieces)
        link.properties.update(brush_ids=[new_id('brush') for _ in pieces],deck_id=deck,
            room_pair_edit={'action':kind,'supports':[last,target]},
            level_passages=[dict(owner=p.owner,cut=list(c)) for p,c in zip((a,b),cuts) if p.axis!=2])
        world.objects.append(link)
        last=target
    return finish(staged,proposal,result,grid,before,changed,removed,last)
