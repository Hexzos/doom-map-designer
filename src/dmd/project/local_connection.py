"""Local, reversible edits of source-backed corridor components."""
from copy import deepcopy
from dataclasses import dataclass
from math import dist, hypot, isfinite
from .adaptive import CONTRACT, EPS, passage, shift
from .boundary_connections import BoundaryConnectionService, _edges, _sub, _dot, _shared
from .editable_geometry import edited_properties
from .generative_spatial import ProjectSpatialGeometry
from uuid import NAMESPACE_URL, uuid5
from .physical_commit import PhysicalCommitService, CommitScope
from .xyz import revision
from dmd.core.world_coordinates import require_world_points


@dataclass(frozen=True)
class Edit:
    corridor: str
    operation: str
    amount: float
    grid: float
    anchor: str = 'Center'
    room: str = ''
    end: int = 1
    opening_height: float = 112
    offset: float = 0


@dataclass(frozen=True)
class Axis:
    p: tuple
    along: tuple
    across: tuple
    length: float
    width: float

    def at(self,x,y):
        return shift(shift(self.p,self.along,x),self.across,y)

    def box(self,x,y,u,v):
        return tuple(self.at(a,b) for a,b in ((x,y),(u,y),(u,v),(x,v)))


def axis(obj):
    pts = tuple(obj.footprint)
    if len(pts)!=4:
        raise ValueError('Select a straight four-sided corridor.')
    if dist(*pts[:2]) < dist(*pts[1:3]):
        pts=pts[1:]+pts[:1]
    a,b,c,d=pts
    length,width=dist(a,b),dist(a,d)
    if min(length,width)<EPS:
        raise ValueError('Degenerate corridor.')
    frame=Axis(a,tuple(v/length for v in _sub(b,a)),tuple(v/width for v in _sub(d,a)),length,width)
    if abs(_dot(frame.along,frame.across))>EPS or dist(frame.at(length,width),c)>EPS:
        raise ValueError('Angled termination: edit the opening only.')
    return frame


def contact(c,r):
    return next(((a,b) for a,b in _edges(c.footprint) for u,v in _edges(r.footprint)
                 if (s:=_shared(a,b,u,v)) and abs(s[2]-dist(a,b))<EPS),None)


def neighbours(project,c):
    return [o for o in project.semantic_world.objects if o.id!=c.id and o.deck_id==c.deck_id
            and o.kind in ('ROOM','CORRIDOR') and any(_shared(a,b,u,v)
            for a,b in _edges(c.footprint) for u,v in _edges(o.footprint))]


def source(project,ids):
    keys={o.semantic_object_id if o.semantic_object_id else o.id
          for o in project.physical_world.objects if o.id in ids}
    keys.update(ids)
    selected=[o for o in project.semantic_world.objects if o.id in keys]
    if len(selected)!=1:
        raise ValueError('Select one source-backed Room or Corridor. Manual and network groups are protected.')
    obj=selected[0]
    if obj.kind=='CORRIDOR':
        return obj,None
    near=neighbours(project,obj)
    if obj.kind!='ROOM' or len(near) not in (1,2) or any(o.kind!='CORRIDOR' for o in near):
        raise ValueError('Room movement requires one or two opposite corridors. Other dependencies are protected.')
    return sorted(near,key=lambda o:(min(o.footprint),o.id))[0],obj


def component(project,c):
    pending=[c]
    result={}
    while pending:
        obj=pending.pop()
        if obj.id in result:
            continue
        result[obj.id]=obj
        if len(result)>12:
            raise ValueError('Large network protected.')
        pending.extend(o for o in neighbours(project,obj) if o.id not in result)
    return result


def materialize(p,keys):
    probe=deepcopy(p)
    world=probe.semantic_world
    world.objects[:]=[o for o in world.objects if o.id in keys]
    world.relationships[:]=[r for r in world.relationships if
                            {r.get('source_id'),r.get('target_id')}<=keys]
    for obj in world.objects:
        obj.generated_object_ids.clear()
    probe.physical_world.objects.clear()
    probe.physical_world.openings.clear()
    service=PhysicalCommitService()
    prop=service.propose(probe,scope=CommitScope.ALL)
    if not prop.can_commit or set(prop.affected_ids)!=keys:
        raise ValueError(next((d.message for d in prop.diagnostics),'Cannot prove a complete shell.'))
    service.commit(probe,prop)
    return probe


def pair(r):
    return frozenset((r.get('source_semantic_id'),r.get('target_semantic_id')))


def checked_component(p,c):
    comp=component(p,c)
    keys=set(comp)
    installed=[o for o in p.physical_world.objects if o.semantic_object_id in keys]
    if any((o.source_id and not (o.properties.get('import_session_id') and
            o.properties.get('user_overrides',{}).get('kind') and
            any(i.id==o.properties['import_session_id'] and o.id in i.semantic_object_ids for i in p.imports)))
           or o.properties.get('locked') or o.properties.get('curve_segments')
           or o.properties.get('protected') or o.height<=0 or o.thickness<=0
           or not o.deck_id for o in comp.values()):
        raise ValueError('Configure a native, unlocked Deck and straight edges first.')
    if sum(len(neighbours(p,o)) for o in comp.values())>=2*len(comp):
        raise ValueError('Cyclic network protected.')
    if any(o.kind=='ROOM' and len(neighbours(p,o))>2 for o in comp.values()):
        raise ValueError('Multiple room dependencies protected.')
    for r in p.semantic_world.relationships:
        ends={r.get('source_id'),r.get('target_id')}
        if ends & keys and r.get('kind')!='BOUNDARY_CONNECTION_DIAGNOSTIC' and (
                not ends<=keys or r.get('kind')!='OPENING_BOUNDARY'):
            raise ValueError('External or unsupported relationship protected.')
    if PhysicalCommitService._manual_conflicts(p,keys):
        raise ValueError('Manual or generated override protected.')
    if any(o.properties.get('physical_manual_divergence') or o.properties.get('manual_override')
           or o.properties.get('physical_group_state')!='GENERATED_CURRENT'
           or o.properties.get('regeneration_set') for o in installed):
        raise ValueError('Protected manual or generated group.')
    if not installed:
        if any(o.generated_object_ids or o.properties.get('authoring_locked') for o in comp.values()):
            raise ValueError('Missing installed geometry or locked source.')
        return comp,False
    reference=materialize(p,keys)
    originals={o.id:o for o in reference.physical_world.objects}
    if len(installed)!=len(originals):
        raise ValueError('Incomplete installation. Cannot restore safely.')
    for o in installed:
        expected=originals.get(o.id)
        if (not expected or o.brushes!=expected.brushes or o.properties.get('provenance')!='GENERATED_PHYSICAL'
                or o.properties.get('room_pair_edit') or o.properties.get('locked')
                or o.properties.get('advanced_unlocked_ids') or o.properties.get('component_unlocked_ids')
                or o.properties.get('brush_ids')!=expected.properties.get('brush_ids')
                or o.properties.get('brush_roles')!=expected.properties.get('brush_roles')
                or comp[o.semantic_object_id].generated_object_ids!=[o.id]):
            raise ValueError(f'{o.name}: modified surfaces or missing restoration data.')
    known=[r for r in p.physical_world.openings if pair(r)&keys]
    if sorted(known,key=lambda x:x['id'])!=sorted(reference.physical_world.openings,key=lambda x:x['id']):
        raise ValueError('Installed openings differ from the source. Protected.')
    return comp,True


def stage(p,e):
    if not all(isfinite(v) for v in (e.grid,e.amount,e.offset,e.opening_height)) or e.grid<=0:
        raise ValueError('Invalid Grid or dimensions.')
    if any(abs(v/e.grid-round(v/e.grid))>EPS for v in
           (0 if e.operation in ('Length','Extend') else e.amount,e.offset if e.operation=='Opening' else 0,
            e.opening_height if e.operation=='Opening' else 0)):
        raise ValueError('Use Grid steps.')
    q=deepcopy(p)
    w=q.semantic_world
    c=w.get(e.corridor)
    if c.kind!='CORRIDOR':
        raise ValueError('Select a corridor.')
    comp,built=checked_component(q,c)
    keys=set(comp)
    original=set(keys)
    links=[o for o in neighbours(q,c) if o.kind=='ROOM']
    peers=[o for o in neighbours(q,c) if o.kind=='CORRIDOR']
    op,n=e.operation,e.amount
    hubs=[o for o in comp.values() if o.kind=='ROOM' and len(neighbours(q,o))>1]
    opposite=None
    if hubs:
        if len(hubs)!=1 or op!='Move room' or e.room!=hubs[0].id or hubs[0] not in links:
            raise ValueError('Select the central Room to move two opposite corridors.')
        opposite=next(o for o in neighbours(q,hubs[0]) if o.id!=c.id)
        if opposite.kind!='CORRIDOR' or any(o.kind!='ROOM' for o in neighbours(q,opposite)):
            raise ValueError('Unsupported adjacent network.')
        links.extend(o for o in neighbours(q,opposite) if o.id!=e.room)
    if op in ('Remove','Split','Merge','Branch','Bend') and any(o.source_id for o in comp.values()):
        raise ValueError('Imported identity protected. Edit dimensions or disconnect instead.')
    if op in ('Disconnect','Remove','Merge') and any(
            obj.properties.get('draft_origin') for obj in comp.values()):
        raise ValueError('Generated layout dependency protected.')
    if peers and op!='Merge':
        raise ValueError('Branch or split dependency. Merge simple segments first.')
    if any(not contact(c,r) and not (opposite and contact(opposite,r)) for r in links):
        raise ValueError('Partial contact protected.')
    if op!='Opening':
        frame=axis(c)
        L,W=frame.length,frame.width
        if any(abs(v-round(v))>EPS for v in (*frame.along,*frame.across)):
            if op not in ('Height','Extend','Length'):
                raise ValueError('Oblique axis: only height and opening edits supported.')
        def end_of(r):
            a,b=contact(c,r)
            t=[_dot(_sub(pt,frame.p),frame.along) for pt in (a,b)]
            if abs(t[0]-t[1])>EPS:
                raise ValueError('Side dependency protected.')
            return int(t[0]>L/2)
        fixed={end_of(r):r for r in links if r in neighbours(q,c)}
        if len(fixed)!=len(links)-int(bool(opposite and len(neighbours(q,opposite))==2)):
            raise ValueError('Ambiguous endpoint.')
    removed=set()
    changed={c.id}
    def add_segment(points):
        child=deepcopy(c)
        child.id='semantic_'+uuid5(NAMESPACE_URL,repr((c.id,op,points))).hex
        if any(o.id==child.id for o in w.objects):
            raise ValueError('Segment identity already in use.')
        child.name=c.name+' extension'
        child.footprint=points
        child.generated_object_ids=[]
        for key in ('authoring_locked','physical_revision','automatic_display_name'):
            child.properties.pop(key,None)
        w.objects.append(child)
        keys.add(child.id)
        changed.add(child.id)
        return child

    def drop(obj):
        removed.add(obj.id)
        w.objects.remove(obj)
        keys.remove(obj.id)

    if op=='Opening':
        r=next((r for r in links if r.id==e.room),None)
        if not r:
            raise ValueError('Choose a connected Room.')
        relations=[t for t in w.relationships if t.get('contract')==CONTRACT and
                   {t['source_id'],t['target_id']}=={c.id,r.id}]
        if not relations:
            rel=dict(id=f'passage:{c.id}:{r.id}',contract=CONTRACT,kind='OPENING_BOUNDARY',
                     source_id=c.id,target_id=r.id,relationship='EXACT',segment=list(map(list,contact(c,r))))
            w.relationships.append(rel)
        else:
            rel=relations[0]
        rel.update(width=n,height=e.opening_height,offset=e.offset)
        passage(r,c,rel)
        changed.add(r.id)
    elif op in ('Length','Extend','Move room','Disconnect'):
        side=e.end
        if op in ('Move room','Disconnect'):
            side=next((i for i,r in fixed.items() if r.id==e.room),None)
            if side is None:
                raise ValueError('Choose a connected end.')
        elif side in fixed:
            raise ValueError('Fixed end. Move the Room or disconnect first.')
        delta=n-L if op=='Length' else -n if op=='Disconnect' else n
        if op=='Disconnect' and n<=0:
            raise ValueError('Set a positive separation.')
        if L+delta<max(W,4*c.thickness):
            raise ValueError('Insufficient length for this section.')
        if op=='Move room':
            r=fixed[side]
            if opposite:
                other=axis(opposite)
                edge=contact(opposite,r)
                if not edge or abs(_dot(frame.along,other.along))<1-EPS:
                    raise ValueError('Opposite straight runs required.')
                start=other.p in edge
                sign=(1 if side else -1)*(1 if start else -1)
                if sign*_dot(frame.along,other.along)<1-EPS:
                    raise ValueError('Runs must face opposite sides.')
                if other.length-delta<max(other.width,4*opposite.thickness):
                    raise ValueError('Opposite corridor too short.')
                opposite.footprint=other.box(delta if start else 0,0,other.length if start else other.length-delta,other.width)
                changed.add(opposite.id)
            r.footprint=tuple(shift(pt,frame.along,delta if side else -delta) for pt in r.footprint)
            changed.add(r.id)
        c.footprint=frame.box(0 if side else -delta,0,L+delta if side else L,W)
    elif op=='Width':
        if n<=2*c.thickness or n>L:
            raise ValueError('Insufficient width or length.')
        y={'Center':(W-n)/2,'Left':W-n,'Right':0}[e.anchor]
        c.footprint=frame.box(0,y,L,y+n)
    elif op=='Height':
        if n<64:
            raise ValueError('Insufficient clearance.')
        c.height=n
    elif op=='Remove':
        if not links:
            raise ValueError('No known connection to restore.')
        drop(c)
    elif op=='Split':
        if min(n,L-n)<max(W,4*c.thickness):
            raise ValueError('Segments too short.')
        c.footprint=frame.box(0,0,n,W)
        child=add_segment(frame.box(n,0,L,W))
    elif op=='Merge':
        if len(peers)!=1 or len(neighbours(q,peers[0]))>2:
            raise ValueError('Choose a single collinear neighbour.')
        other=peers[0]
        if any(other.properties.get(k)!=c.properties.get(k) for k in ('floor_thickness','ceiling_thickness','connection_finish')):
            raise ValueError('Different construction settings.')
        if (c.height,c.base_z,c.thickness,c.properties.get('material'))!=(other.height,other.base_z,other.thickness,other.properties.get('material')):
            raise ValueError('Incompatible materials or section.')
        pts=[(_dot(_sub(a,frame.p),frame.along),_dot(_sub(a,frame.p),frame.across)) for a in other.footprint]
        lo,hi=min(x for x,y in pts),max(x for x,y in pts)
        if set(pts)!={(lo,0),(hi,0),(lo,W),(hi,W)} or (lo!=L and hi!=0):
            raise ValueError('Only contiguous collinear segments.')
        c.footprint=frame.box(min(lo,0),0,max(hi,L),W)
        links.extend(o for o in neighbours(q,other) if o.kind=='ROOM')
        drop(other)
    elif op in ('Branch','Bend'):
        if n<W:
            raise ValueError('Increase branch length.')
        if op=='Bend' and e.end in fixed:
            raise ValueError('Bend needs a free end.')
        x=round((L-W)/2/e.grid)*e.grid if op=='Branch' else (L-W if e.end else 0)
        if op=='Branch' and min(x,L-x-W)<2*c.thickness:
            raise ValueError('Insufficient side margin.')
        add_segment(frame.box(x,W,x+W,W+n) if e.anchor!='Right' else frame.box(x,-n,x+W,0))
    else:
        raise ValueError('Unsupported operation.')

    for k in changed & keys:
        obj=w.get(k)
        require_world_points(obj.footprint)
        if op not in ('Opening','Height') and any(abs(v/e.grid-round(v/e.grid))>EPS for pt in obj.footprint for v in pt):
            raise ValueError('Contour off Grid. Change anchor or Grid.')
        obj.properties=edited_properties(obj,'LOCAL_CONNECTION')
    for r in links:
        targets=[o for o in w.objects if o.id in keys and o.kind=='CORRIDOR' and contact(o,r)]
        detached=op=='Remove' or (op=='Disconnect' and r.id==e.room)
        if len(targets)!=(2 if opposite and r.id==e.room else int(not detached)):
            raise ValueError('Lost or ambiguous contact with '+r.name)
        for rel in list(w.relationships):
            if rel.get('target_id')!=r.id or rel.get('source_id') not in original:
                continue
            if opposite and r.id==e.room:
                targets.sort(key=lambda o:o.id!=rel.get('source_id'))
            if detached:
                w.relationships.remove(rel)
            elif rel.get('contract')==CONTRACT:
                t=targets[0]
                rel.update(source_id=t.id,segment=list(map(list,contact(t,r))))
                passage(r,t,rel)
            elif rel.get('contract')!='SVG_AUTHORING_V2':
                rel['source_id']=targets[0].id
    w.relationships[:]=[r for r in w.relationships if not removed.intersection((r.get('source_id'),r.get('target_id')))]
    BoundaryConnectionService().refresh_project(q)
    return validate_and_install(q,original,keys,built,changed,removed,e)


def validate_and_install(q,original,keys,built,changed,removed,e):
    w=q.semantic_world
    pw=q.physical_world
    geo=ProjectSpatialGeometry()
    objects=[w.get(k) for k in sorted(keys)]
    outside=[o for o in pw.objects if o.semantic_object_id not in original]
    for obj in objects:
        if obj.id not in changed:
            continue
        if any(o.id not in keys for o in neighbours(q,obj)):
            raise ValueError('Unexpected contact with neighbouring geometry.')
        solids=geo.region_solids(obj.footprint,obj.base_z,obj.height)
        for o in w.objects:
            if o.id==obj.id or len(o.footprint)<3 or o.height<=0:
                continue
            if any(geo.intersects(a,b) for a in solids for b in geo.region_solids(o.footprint,o.base_z,o.height)):
                raise ValueError('Occupied by '+o.name)
        for o in outside:
            if any(geo.intersects(a,b) for a in solids for b in o.brushes):
                raise ValueError('Physical obstacle: '+o.name)
    for o in outside:
        if any(o.properties.get(k) in original for k in ('owner_id','parent_id','source_semantic_id')
               if isinstance(o.properties.get(k),str)):
            raise ValueError('Dependent geometry: '+o.name)
    after=materialize(q,keys)
    fresh=after.physical_world
    for i,o in enumerate(fresh.objects):
        for other in outside+fresh.objects[:i]:
            if any(geo.intersects(a,b) for a in o.brushes for b in other.brushes):
                raise ValueError('Interference: '+other.name)
    for o in objects:
        if o.kind=='ROOM':
            for peer in neighbours(q,o):
                if peer.kind=='CORRIDOR' and not any(pair(r)=={peer.id,o.id} for r in fresh.openings):
                    raise ValueError('Missing opening at '+o.name)
    if e.operation in ('Split','Merge','Branch','Bend'):
        for obj in objects:
            if obj.kind!='CORRIDOR':
                continue
            for other in neighbours(q,obj):
                if other.kind!='CORRIDOR':
                    continue
                shared=next(s for a,b in _edges(obj.footprint) for u,v in _edges(other.footprint)
                            if (s:=_shared(a,b,u,v)))
                x,y=[(a+b)/2 for a,b in zip(*shared[:2])]
                from dmd.core.geometry import create_box_brush
                check=create_box_brush(x-8,y-8,obj.base_z,x+8,y+8,obj.base_z+48)
                if any(geo.intersects(check,b) for b in fresh.brushes()):
                    raise ValueError('Internal seam blocked.')
    if built:
        replacements={o.id:o for o in fresh.objects}
        result=[]
        for old in pw.objects:
            if old.semantic_object_id not in original:
                result.append(old)
            elif old.semantic_object_id not in removed:
                obj=replacements.pop(old.id)
                if obj.brushes==old.brushes and old.semantic_object_id not in changed:
                    obj=old
                result.append(obj)
        pw.objects[:]=result+list(replacements.values())
        pw.openings[:]=[r for r in pw.openings if not pair(r)&original]+fresh.openings
        for obj in objects:
            installed=after.semantic_world.get(obj.id)
            obj.properties=installed.properties
            obj.generated_object_ids=installed.generated_object_ids
    return q,fresh.openings,keys
