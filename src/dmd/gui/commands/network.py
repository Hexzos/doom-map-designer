"""Topology derived from persistent PhysicalWorld receipts, never spatial proximity."""
from copy import deepcopy
from hashlib import sha256
import json
from dmd.persistence import serialize_project,deserialize_project
from dmd.project.model import new_id
from dmd.project.physical_editing import PhysicalEditingService
from .attach import finish,plan,ports,Module
from .vertical import group,caps


class Network:
    def __init__(self,p):
        self.nodes={}
        self.links={}
        self.errors=[]
        self.adj={}
        self.cycles=[]
        for o in p.physical_world.objects:
            if o.id in self.nodes:self.errors.append('Repeated physical identity')
            self.nodes[o.id]=o
            self.adj[o.id]=set()
        roots={i:i for i in self.nodes}
        def root(i):
            while roots[i]!=i:
                roots[i]=roots[roots[i]]
                i=roots[i]
            return i
        def join(a,b):
            if b in self.adj[a]:
                self.errors.append('Duplicate connection')
                return
            self.adj[a].add(b)
            self.adj[b].add(a)
            x,y=root(a),root(b)
            if x==y:self.cycles.append((a,b))
            else:roots[x]=y
        used=set()
        for key,o in self.nodes.items():
            props=o.properties
            for e in [props.get('room_pair_edit',{}),*props.get('previous_room_edits',())]:
                pair=e.get('rooms') or e.get('supports')
                if not pair:continue
                if len(pair)!=2 or len(set(pair))!=2 or key in pair or any(i not in self.nodes for i in pair):
                    self.errors.append('Missing or ambiguous endpoint on '+o.name)
                    continue
                if key in self.links:self.errors.append('Repeated assembly identity')
                self.links[key]=tuple(pair)
                for i in pair:
                    join(key,i)
                for source,pieces in e.get('cuts',{}).items():
                    if source in used or not pieces or sum(set(pieces)<=set(PhysicalEditingService().brush_ids(self.nodes[i])) for i in pair)!=1:
                        self.errors.append('Missing or reused wall pieces')
                    used.add(source)
        owners={o.semantic_object_id:o.id for o in self.nodes.values() if o.semantic_object_id}
        for entry in p.physical_world.openings:
            a,b=[owners.get(entry.get(k)) for k in ('source_semantic_id','target_semantic_id')]
            if a and b and a!=b and b not in self.adj[a]:join(a,b)
            elif not (a and b):self.errors.append('Unresolved historical opening')
        self.components={}
        for key in self.nodes:self.components.setdefault(root(key),set()).add(key)
        self.branches={k for k,v in self.adj.items() if len(v)>=3}

    def component(self,key):
        return next(c for c in self.components.values() if key in c)

    def affected(self,key):
        return tuple(i for i,v in self.links.items() if key in v or i==key)

    def available(self,p,key,grid,profile=(64,112)):
        result=list(ports(p,key,profile,grid))
        try:result.extend(a for a in caps(p,key,(96,96),grid) if a.state=='AVAILABLE')
        except ValueError:pass
        return tuple(result)


def fingerprint(o):
    from dataclasses import asdict
    return sha256(json.dumps(asdict(o),sort_keys=True,default=str).encode()).hexdigest()


def record(link,originals,changed):
    # Original support planes and surfaces are local restoration data, not graph nodes.
    from dmd.persistence.dmd_v1 import _brush_to_data
    old={}
    for prev,after in zip(originals,changed):
        rec=after.properties['room_pair_edit']
        if 'source' not in rec:return
        j=PhysicalEditingService().brush_ids(prev).index(rec['source'])
        old[prev.id]=dict(index=j,brush=_brush_to_data(prev.brushes[j]),properties=deepcopy(prev.properties),
                          installed=fingerprint(after))
    link.properties['restore_v1']=dict(ends=old,connector=fingerprint(link))


def disconnect(p,key,grid):
    network=Network(p)
    if network.errors or network.affected(key) not in ((key,),()):
        raise ValueError('Connection has other branches or unresolved references.')
    q=deepcopy(p)
    link=group(q,key)
    saved=link.properties.pop('restore_v1',None)
    if not saved or saved['connector']!=fingerprint(link):
        raise ValueError('No intact original supports. Keep this connection.')
    if len(saved['ends'])!=2:raise ValueError('Missing original supports.')
    removed=list(link.brushes)
    q.physical_world.objects.remove(link)
    from dmd.core.geometry import Brush,Plane,SurfaceState
    for owner,data in saved['ends'].items():
        o=group(q,owner)
        if fingerprint(o)!=data['installed']:
            raise ValueError('Connected support changed. Restore later edits first.')
        j=data['index']
        n=len(o.properties['room_pair_edit']['pieces'])
        br=data['brush']
        restored=Brush([Plane(*v) for v in br['planes']],br['material'],[SurfaceState(**v) for v in br.get('surfaces',[])])
        from .vertical import geo
        if any(geo.intersects(restored,b) for other in q.physical_world.objects if other.id!=owner for b in other.brushes):
            raise ValueError('A later object occupies the opening.')
        removed.extend(o.brushes[j:j+n])
        o.brushes=(*o.brushes[:j],restored,*o.brushes[j+n:])
        o.properties=data['properties']
    return finish(q,None,None,grid,{o.id for o in q.physical_world.objects},set(saved['ends']),removed,None)


PREFAB='dmd.local-prefab.v1'


def prefab(project,key,name,category):
    from dmd.project.model import DMDProject
    graph=Network(project)
    if graph.errors or key not in graph.nodes:raise ValueError('Select an intact room network.')
    ids=graph.component(key)
    items=[o for o in project.physical_world.objects if o.id in ids]
    owners={o.semantic_object_id for o in items if o.semantic_object_id}
    sources=[o for o in project.semantic_world.objects if o.id in owners]
    if not sources or len(sources)!=len(owners) or any(o.kind!='ROOM' or not o.properties.get('layout') or o.source_id for o in sources):
        raise ValueError('Use native modular rooms with physical connectors.')
    if any(o.import_session_id or o.properties.get('generation') or o.properties.get('structural_replacement') for o in items):
        raise ValueError('External or generated dependencies cannot be copied safely.')
    if any(o.semantic_object_id in owners and o.id not in ids for o in project.physical_world.objects):
        raise ValueError('Independent geometry depends on this room.')
    if any(owners.intersection((r.get('source_id'),r.get('target_id'))) for r in project.semantic_world.relationships):
        raise ValueError('Semantic relationships require a complete project.')
    if any(owners.intersection((r.get('source_semantic_id'),r.get('target_semantic_id'))) for r in project.physical_world.openings):
        raise ValueError('Use physical connections only.')
    q=DMDProject.new(name)
    q.decks=deepcopy([d for d in project.decks if d.id in {o.deck_id for o in sources}])
    q.semantic_world.objects=deepcopy(sources)
    q.physical_world.objects=deepcopy(items)
    q.extensions[PREFAB]=dict(version=1,name=name,category=category,anchor=key)
    return serialize_project(q)


def instantiate(project,text,grid,origin,turn,deck,reservations=None):
    from dmd.project.physical_editing import PlaneSolidService
    from .vertical import geo,reserve
    template=deserialize_project(text)
    meta=template.extensions.get(PREFAB,{})
    if meta.get('version')!=1 or turn not in range(4) or not template.decks:
        raise ValueError('Unsupported prefab version or rotation.')
    if len(template.decks)!=1:raise ValueError('Choose a single Deck assembly. Multiple elevations are allowed.')
    if not template.physical_world.objects or len(template.physical_world.objects)>128:
        raise ValueError('Choose a smaller assembly.')
    if len(Network(template).component(meta['anchor']))!=len(template.physical_world.objects):
        raise ValueError('Incomplete prefab.')
    template=deserialize_project(prefab(template,meta['anchor'],meta['name'],meta['category']))
    mapping={}
    def identify(value):
        if isinstance(value,str) and value.startswith(('physical:','brush:','layout:','rebuild:')):
            mapping.setdefault(value,new_id(value.split(':')[0]))
        if isinstance(value,dict):
            for k,v in value.items():identify(k);identify(v)
        if isinstance(value,list):
            for v in value:identify(v)
    for o in template.physical_world.objects:
        mapping[o.id]=new_id('physical')
        o.properties.pop('restore_v1',None)
    for o in template.semantic_world.objects:mapping[o.id]=new_id('layout')
    raw=json.loads(serialize_project(template))
    identify(raw)
    def remap(v):
        if isinstance(v,dict):return {mapping.get(k,k):remap(x) for k,x in v.items()}
        if isinstance(v,list):return [remap(x) for x in v]
        return mapping.get(v,v) if isinstance(v,str) else v
    local=deserialize_project(json.dumps(remap(raw)))
    service=PlaneSolidService()
    def rotate(x,y):
        return ((x,y),(-y,x),(-x,-y),(y,-x))[turn]
    anchor=group(local,mapping[meta['anchor']])
    minima=[min(c) for c in zip(*(v for br in anchor.brushes for v in geo.vertices(br)))]
    source=next((x for x in local.semantic_world.objects if x.id==anchor.semantic_object_id),None)
    offset=rotate(*minima[:2])+(source.base_z if source else minima[2],)
    delta=tuple(a-b for a,b in zip(origin,offset))
    def point(v):
        return tuple(a+b for a,b in zip(rotate(*v[:2])+tuple(v[2:]),delta))
    def transform_bounds(v):
        ends=[point(v[:3]),point(v[3:])]
        return [fn(c) for fn in (min,max) for c in zip(*ends)]
    def spatial(v):
        if isinstance(v,list):
            for x in v:spatial(x)
        if isinstance(v,dict):
            for k,x in v.items():
                if k in ('bounds','cut') and isinstance(x,list) and len(x)==6:v[k]=transform_bounds(x)
                elif k=='diagonal' and turn%2:v[k]=[1-x[0],-x[1]]
                else:spatial(x)
    for o in local.semantic_world.objects:
        o.footprint=tuple(point(v) for v in o.footprint)
        o.base_z+=delta[2]
        o.deck_id=deck
        spec=o.properties['layout']
        spec.update(deck=deck,x=o.footprint[0][0],y=o.footprint[0][1],z=o.base_z,
                    rotation=(spec.get('rotation',0)+90*turn)%360)
    for o in local.physical_world.objects:
        spatial(o.properties)
        o.properties['deck_id']=deck
        if 'base_z' in o.properties:o.properties['base_z']+=delta[2]
        o.brushes=tuple(service.translated(service.rotated_z(br,90*turn,(0,0,0)),*delta) for br in o.brushes)
    if any(o.properties.get('vertical_caps') for o in local.physical_world.objects):
        from .vertical import restore_caps
        for o in local.physical_world.objects:
            if o.properties.get('vertical_caps'):restore_caps(o,geo)
    if Network(local).errors:raise ValueError('Invalid internal references.')
    q=deepcopy(project)
    if not q.decks and deck=='default':
        from dmd.core.deck_region import DEFAULT_DECK
        q.add_deck(deepcopy(DEFAULT_DECK))
    if not any(d.id==deck for d in q.decks):raise ValueError('Select a valid Deck.')
    for o in local.physical_world.objects:
        verts=[v for br in o.brushes for v in geo.vertices(br)]
        bounds=tuple(fn(c) for fn in (min,max) for c in zip(*verts))
        if max(map(abs,bounds))>32768:raise ValueError('Move closer to the origin.')
        reserve(q,deck,bounds,grid,reservations)
    q.semantic_world.objects.extend(local.semantic_world.objects)
    q.physical_world.objects.extend(local.physical_world.objects)
    return finish(q,None,None,grid,{o.id for o in project.physical_world.objects},set(),[],anchor.id)


def replace_passage(p,key,grid,profile,reservations=None):
    q,_,_,frame,_=disconnect(p,key,grid)
    rec=group(p,key).properties['room_pair_edit']
    if 'rooms' not in rec or rec.get('diagonal'):raise ValueError('Select a straight connection.')
    a,b=rec['rooms']
    source_ids=set(rec['cuts'])
    pair=[next((v for v in ports(q,k,profile,grid) if v.brush in source_ids),None) for k in (a,b)]
    if not all(pair):raise ValueError('Section does not fit these supports.')
    result=plan(q,grid,Module(),pair[0].deck,None,pair[0],end_port=pair[1],reservations=reservations)
    return result


def dock(project,text,grid,owner,label,turn,run,reservations=None):
    from .vertical import geo
    clear=(64,112)
    a=next((v for v in ports(project,owner,clear,grid) if v.label==label),None)
    if not a:raise ValueError('Choose a free Standard wall on the selected room.')
    template=deserialize_project(text)
    k=template.extensions.get(PREFAB,{}).get('anchor')
    if not k:raise ValueError('Open a DMD prefab with a room anchor.')
    def opposite(v):
        x,y,_=v.normal
        return ((x,y),(-y,x),(-x,-y),(y,-x))[turn]==tuple(-i for i in a.normal[:2])
    b=next((v for v in ports(template,k,clear,grid) if opposite(v)),None)
    if not b:raise ValueError('Rotate the prefab to present a free wall.')
    x,y=b.local[:2]
    dx,dy=((x,y),(-y,x),(-x,-y),(y,-x))[turn]
    origin=(a.point[0]+run*a.normal[0]-dx,a.point[1]+run*a.normal[1]-dy,a.base)
    q,_,_,_,last=instantiate(project,text,grid,origin,turn,a.deck,reservations)
    other=next((v for v in ports(q,last,clear,grid) if v.normal==tuple(-x for x in a.normal)),None)
    if not other:raise ValueError('Cannot align prefab wall.')
    result=plan(q,grid,Module(),a.deck,None,a,end_port=other,reservations=reservations)
    return finish(result[0],None,None,grid,{o.id for o in project.physical_world.objects},{owner},[],last)
