"""Direct physical editing of two rectangular rooms, including clipboard copies."""
from copy import deepcopy
from math import ceil, prod, isclose
from .brush_commands import _BrushCommand
from dmd.project.generative_spatial import ProjectSpatialGeometry
from dmd.project.physical_editing import PhysicalEditingService, PlaneSolidService, create_manual_block
from dmd.project.model import new_id
from dmd.core.geometry import create_box_brush


def corridor_receipt(obj):
    edits=[obj.properties.get('room_pair_edit',{}),*obj.properties.get('previous_room_edits',())]
    return next((r for r in edits if r.get('rooms')),{})


def recover_moved_layout(project, selected, openings, geo):
    """Recover only a rigid translation of an intact native layout from older files."""
    from dmd.project.modular_layout import Layout, stage_layout
    from dmd.project.model import DMDProject
    sources={s.id:s for s in project.semantic_world.objects}
    handled=set()
    for obj in selected:
        if obj.properties.get("physical_last_operation")!="GROUP_MOVE":continue
        source=sources.get(obj.semantic_object_id)
        if not source or not source.properties.get("layout"):continue
        related=[r for r in openings if source.id in (r.get('source_semantic_id'),r.get('target_semantic_id'))]
        if not related:continue
        floor=geo.bounds(obj.brushes[0])
        def current(r):
            x,y,z,X,Y,Z=r['bounds']
            crosses=(x<floor.min_x<X or x<floor.max_x<X) and floor.min_y<=y<Y<=floor.max_y
            crosses|=(y<floor.min_y<Y or y<floor.max_y<Y) and floor.min_x<=x<X<=floor.max_x
            if not crosses or z!=floor.max_z:return False
            cut=create_box_brush(*r['bounds'])
            return not any(geo.intersects(cut,b) for b in obj.brushes)
        if all(map(current,related)):continue
        spec=Layout(**source.properties["layout"])
        if spec in handled:continue
        handled.add(spec)
        template=DMDProject.new("Verify placement")
        template.decks=deepcopy(project.decks)
        original=stage_layout(template,spec,1)[0].physical_world
        delta=(floor.min_x-min(p[0] for p in source.footprint),
               floor.min_y-min(p[1] for p in source.footprint),floor.max_z-source.base_z)
        for expected in original.objects:
            matches=[o for o in project.physical_world.objects if o.semantic_object_id==expected.semantic_object_id]
            if len(matches)!=1 or len(matches[0].brushes)!=len(expected.brushes):break
            if any(sorted(geo.vertices(actual))!=sorted(tuple(v[i]+delta[i] for i in range(3))
                    for v in geo.vertices(old)) for actual,old in zip(matches[0].brushes,expected.brushes)):break
        else:
            for record in original.openings:
                for opening in openings:
                    if (opening.get('id')==record['id'] and opening['bounds']==record['bounds']
                            and all(opening.get(k)==record.get(k) for k in
                                    ('source_semantic_id','target_semantic_id','width','height'))):
                        opening['bounds']=[v+delta[i%3] for i,v in enumerate(record['bounds'])]


def connected_shell(obj, geo, world, world_source):
    """Certify a rectangular shell with known passage voids, without editing it."""
    if obj.properties.get('vertical_caps'):
        from .vertical import restore_caps
        restored,indexes=restore_caps(obj,geo)
        outer,inner,walls=connected_shell(restored,geo,world,world_source)
        return outer,inner,{k:indexes[j] for k,j in walls.items()}
    def span(br):
        if len(br.planes)<6 or any(sorted(map(abs,(p.a,p.b,p.c)))!=[0,0,1] for p in br.planes):
            raise ValueError("Expected rectangular structural pieces.")
        b=geo.bounds(br)
        return ((b.min_x,b.max_x),(b.min_y,b.max_y),(b.min_z,b.max_z))
    spans=[span(br) for br in obj.brushes]
    if len(spans)<4:
        raise ValueError("Missing structural pieces.")
    floor,roof=spans[:2]
    if floor[:2]!=roof[:2] or floor[2][1]>=roof[2][0]:
        raise ValueError("Cannot identify the floor and ceiling.")
    z=(floor[2][1],roof[2][0])
    # A straight corridor has two open ends and two lateral walls.
    linked=corridor_receipt(obj)
    corridor=bool(linked.get('rooms')) or any(s.id==obj.semantic_object_id and s.kind=='CORRIDOR'
                                               for s in world_source)
    groups={}
    for j,s in enumerate(spans[2:],2):
        options=[(i,k) for i in range(2) for k in range(2)
                 if s[i][k]==floor[i][k] and s[i]!=floor[i]]
        if len(options)>1:
            options=[(i,k) for i,k in options if s[i][1]-s[i][0]<s[1-i][1]-s[1-i][0]]
        if len(options)!=1 or not z[0]<=s[2][0]<s[2][1]<=z[1]:
            raise ValueError("Cannot identify a wall safely.")
        groups.setdefault(options[0],[]).append(j)
    axes=[i for i in range(2) if (i,0) in groups and (i,1) in groups]
    if len(groups)!=(2 if corridor else 4) or len(axes)*2!=len(groups):
        raise ValueError("Incomplete wall structure.")
    inner=list(floor[:2])+[z]
    for i in axes:
        inner[i]=(spans[groups[i,0][0]][i][1],spans[groups[i,1][0]][i][0])
        if inner[i][0]>=inner[i][1]:
            raise ValueError("No clear interior.")
    voids=[create_box_brush(*r['bounds']) for r in world.openings if obj.semantic_object_id and
           obj.semantic_object_id in (r.get('source_semantic_id'),r.get('target_semantic_id'))]
    for other in world.objects:
        for endpoint in other.properties.get('level_passages',()):
            if endpoint['owner']==obj.id:
                voids.append(create_box_brush(*endpoint['cut']))
        receipt=corridor_receipt(other)
        if obj.id not in receipt.get('rooms',()):continue
        if receipt.get('diagonal'):
            if len(other.brushes)!=12:raise ValueError('Incomplete diagonal.')
            base=next((side for side in (span(other.brushes[0]),span(other.brushes[8]))
                       if side[receipt['diagonal'][0]][0]==floor[receipt['diagonal'][0]][1]
                       or side[receipt['diagonal'][0]][1]==floor[receipt['diagonal'][0]][0]),None)
            if base is None:raise ValueError('Detached diagonal.')
        else:base=span(other.brushes[0])
        run=next((i for i in axes if base[i][0]==floor[i][1] or base[i][1]==floor[i][0]),None)
        if run is None:raise ValueError("Disconnected corridor.")
        gap=list(base)
        gap[run]=floor[run][0],inner[run][0]
        if base[run][0]==floor[run][1]:gap[run]=inner[run][1],floor[run][1]
        gap[1-run]=(base[1-run][0]+16,base[1-run][1]-16)
        gap[2]=(z[0],z[0]+receipt.get('clearance',[64,112])[1])
        voids.append(create_box_brush(*(v[k] for k in range(2) for v in gap)))
    walls={}
    volumes=0
    for (i,k),indexes in groups.items():
        u=1-i
        bounds=list(floor[:2])+[z]
        bounds[i]=spans[indexes[0]][i]
        bounds[u]=(min(spans[j][u][0] for j in indexes),max(spans[j][u][1] for j in indexes))
        if bounds[u][0]>inner[u][0] or bounds[u][1]<inner[u][1] or any(spans[j][i]!=bounds[i] for j in indexes):
            raise ValueError("Incomplete wall coverage.")
        volumes+=prod(b-a for a,b in bounds)
        pending=[create_box_brush(*(v[t] for t in range(2) for v in bounds))]
        for solid in [obj.brushes[j] for j in indexes]+voids:
            pending=[part for br in pending for part in geo.subtract(br,solid)]
        if pending:raise ValueError("A wall gap does not match a recorded opening. Check the original layout and its connected walls.")
        if len(indexes)==1 and spans[indexes[0]]==tuple(bounds):
            walls[i,k]=indexes[0]
    if volumes!=(prod(b-a for a,b in floor[:2])-prod(b-a for a,b in inner[:2]))*(z[1]-z[0]):
        raise ValueError("Invalid structural coverage.")
    for j,br in enumerate(obj.brushes[2:],2):
        if any(geo.intersects(br,b) for b in list(obj.brushes[2:j])+voids):
            raise ValueError("Overlapping wall or blocked opening.")
    return [*floor[:2],(floor[2][0],roof[2][1])],inner,walls


def shell(obj, geo):
    if len(obj.brushes)!=6:
        raise ValueError("Choose two closed rectangular rooms with six structural brushes each.")
    spans=[]
    for brush in obj.brushes:
        if len(brush.planes)!=6 or any(sorted(map(abs,(p.a,p.b,p.c))) != [0,0,1] for p in brush.planes):
            raise ValueError("Only axis-aligned rooms are supported.")
        b=geo.bounds(brush)
        spans.append(((b.min_x,b.max_x),(b.min_y,b.max_y),(b.min_z,b.max_z)))
    outer=[]
    inner=[]
    walls={}
    for i in range(3):
        cuts=sorted({x for s in spans for x in s[i]})
        if len(cuts)!=4:
            raise ValueError("The wall boundaries are not clear.")
        outer.append((cuts[0],cuts[3]))
        inner.append((cuts[1],cuts[2]))
        for side,edge in enumerate((cuts[:2],cuts[2:])):
            matches=[j for j,s in enumerate(spans) if list(s[i])==edge and
                     all(s[k][0]<=min(t[k][1] for t in spans) and
                         s[k][1]>=max(t[k][0] for t in spans) for k in range(3) if k!=i)]
            if len(matches)!=1:
                raise ValueError("Incomplete room wall. Choose a closed room.")
            walls[i,side]=matches[0]
    if len(set(walls.values()))!=6:
        raise ValueError("Ambiguous room shell.")
    def volume(bounds):
        return prod(hi-lo for lo,hi in bounds)
    for i,s in enumerate(spans):
        for t in spans[:i]:
            if all(min(a[1],b[1])>max(a[0],b[0]) for a,b in zip(s,t)):
                raise ValueError("The room has overlapping structural brushes.")
    if not isclose(sum(map(volume,spans)),volume(outer)-volume(inner),rel_tol=0,abs_tol=1e-5):
        raise ValueError("Incomplete shell. Repair the room before connecting it.")
    return outer,inner,walls


def shaped_shell(obj, source, geo):
    """Certify intact cardinal spans of a convex, grid-return layout."""
    layout=source.properties.get('layout',{})
    if not layout.get('bevel') or source.kind!='ROOM':
        raise ValueError('Choose a supported room.')
    from dmd.core.geometry import create_convex_prism_brush
    ring=source.footprint
    t=source.thickness
    z=source.base_z
    top=z+source.height
    outer=tuple((min(c),max(c)) for c in zip(*ring))+((z-t,top+t),)
    inner=tuple((a+t,b-t) for a,b in outer)
    centre=[sum(b)/2 for b in outer]
    inside=[tuple(v+(t if v<centre[i] else -t) for i,v in enumerate(pt)) for pt in ring]
    def points(b):
        return frozenset(tuple(round(v,6) for v in pt) for pt in geo.vertices(b))
    def prism(poly,a,b):
        return create_convex_prism_brush(poly,a,b,'textures/common/caulk')
    if len(obj.brushes)<len(ring)+2 or any(points(obj.brushes[j])!=points(prism(ring,a,b))
            for j,(a,b) in enumerate(((z-t,z),(top,top+t)))):
        raise ValueError('Floor or ceiling differs from the shaped room.')
    walls={}
    for i,pt in enumerate(ring):
        poly=[ring[i-1],pt,inside[i],inside[i-1]]
        wall=prism(poly,z,top)
        pieces=[j for j,b in enumerate(obj.brushes[2:],2) if geo.intersects(b,wall)]
        if not pieces or any(geo.subtract(obj.brushes[j],wall) for j in pieces):
            raise ValueError('Cannot verify the corner returns.')
        if len(pieces)!=1 or points(obj.brushes[pieces[0]])!=points(wall):
            edits=[obj.properties.get('room_pair_edit',{}),*obj.properties.get('previous_room_edits',())]
            ids=PhysicalEditingService().brush_ids(obj)
            if not any(set(e.get('pieces',()))=={ids[j] for j in pieces} for e in edits):
                raise ValueError('Unrecorded change to the shaped wall.')
            continue
        for axis in (0,1):
            if pt[axis]==ring[i-1][axis] and pt[axis] in outer[axis]:
                walls[axis,outer[axis].index(pt[axis])]=pieces[0]
    return outer,inner,walls


def wall_span(obj,index,axis,inner,geo):
    u=1-axis
    coords=[v[u] for v in geo.vertices(obj.brushes[index])
            if any(abs(v[axis]-x)<1e-6 for x in inner[axis])]
    if not coords:raise ValueError('Cannot verify interior face.')
    return max(min(coords),inner[u][0]),min(max(coords),inner[u][1])


class RoomPairCommand(_BrushCommand):
    def __init__(self,project,ids,operation,grid,on_change,offset=0,faces=(),*,profile=(64,112),centre_at=None,drift=0,run_axis=None):
        super().__init__(project,operation,on_change)
        world=project.physical_world
        geo=ProjectSpatialGeometry()
        edit=PhysicalEditingService()
        selected=[]
        for key in ids:
            matches=[o for o in world.objects if o.id==key or key in edit.brush_ids(o)]
            if len(matches)!=1:
                raise ValueError("Select two physical rooms in Object mode.")
            if matches[0] not in selected:
                selected.append(matches[0])
        if len(selected)!=2 or operation not in ('Joint','Connect'):
            raise ValueError("Select exactly two rooms in Object mode.")
        if project.imported_meshes or world.extensions.get('dmd.brush-replica'):
            raise ValueError("Cannot verify free space around reference geometry.")
        for obj in selected:
            if any(obj.properties.get(k) for k in ('physical_locked','physical_hidden','generation','structural_replacement')):
                raise ValueError("Select unlocked rooms without generated additions.")
            if operation=='Joint' and obj.semantic_object_id and any(obj.semantic_object_id in
                    (r.get('source_semantic_id'),r.get('target_semantic_id')) for r in world.openings):
                raise ValueError("This room already has a connected passage.")
        if faces and (operation!='Connect' or len(faces)!=2 or
                      {r.brush_id for r in faces}!=set(ids)):
            raise ValueError("Select one facing wall per room with Shift+click.")
        for obj in selected:
            chosen=set(ids).intersection(edit.brush_ids(obj))
            if not faces and obj.id not in ids and len(chosen)!=len(obj.brushes):
                raise ValueError("Select both whole rooms in Object mode, not individual faces.")
        self.before=deepcopy(selected)
        selected=deepcopy(selected)
        a,b=selected
        self.group_ids=(a.id,b.id)
        self.originals=[]
        self.proposed=[]
        self.mapping={}
        if operation=='Joint' and any(o.properties.get('room_pair_edit') for o in selected):
            raise ValueError("Undo the existing room edit before reconnecting.")
        if any(abs(x/grid-round(x/grid))>1e-6 for o in selected for br in o.brushes
               for vertex in geo.vertices(br) for x in vertex):
            raise ValueError("Room edges miss Grid. Choose a finer grid.")
        self.old_openings=deepcopy(world.openings)
        from copy import copy
        world=copy(world)
        world.openings=deepcopy(self.old_openings)
        self.new_openings=world.openings
        if operation=='Connect':
            recover_moved_layout(project,selected,world.openings,geo)
        def inspect(obj):
            src=next((s for s in project.semantic_world.objects if s.id==obj.semantic_object_id),None)
            if operation=='Connect' and src and src.properties.get('layout',{}).get('bevel'):
                return shaped_shell(obj,src,geo)
            if operation=='Connect' and (len(obj.brushes)!=6 or corridor_receipt(obj)
                    or any(s.id==obj.semantic_object_id and s.kind=='CORRIDOR' for s in project.semantic_world.objects)):
                return connected_shell(obj,geo,world,project.semantic_world.objects)
            return shell(obj,geo)
        A,I,W=inspect(a)
        B,J,V=inspect(b)
        # A straight corridor needs opposed faces and a common lateral interval.
        axes=sorted((i for i in (0,1) if A[i][1]<B[i][0] or B[i][1]<A[i][0]),
                    key=lambda i:max(A[i][0],B[i][0])-min(A[i][1],B[i][1]))
        if drift:
            if run_axis not in axes or operation!='Connect':raise ValueError('Missing diagonal gap.')
            axes=[run_axis]
        if len(axes)!=1 or I[2][0]!=J[2][0] or (operation=="Joint" and I[2]!=J[2]) or len({o.properties.get('deck_id') for o in selected if o.properties.get('deck_id')})>1:
            raise ValueError("Choose facing rooms on one level with a gap along X or Y.")
        axis=axes[0]
        if A[axis][0]>B[axis][0]:
            a,b,A,B,I,J,W,V=b,a,B,A,J,I,V,W
            if drift:
                centre_at+=drift
                drift=-drift
        if operation=='Connect' and ((axis,1) not in W or (axis,0) not in V):
            raise ValueError("Choose a free wall. This side is already open or connected.")
        if faces:
            for obj,index in ((a,W[axis,1]),(b,V[axis,0])):
                ref=next((r for r in faces if r.physical_object_id==obj.id),None)
                planes=obj.brushes[index].planes
                if (not ref or ref.component_type!='FACE' or ref.brush_id!=edit.brush_ids(obj)[index]
                        or not 0<=ref.topology_index<len(planes)):
                    raise ValueError("Pick the two walls facing the gap, one per room.")
                plane=planes[ref.topology_index]
                if abs((plane.a,plane.b)[axis])!=1:
                    raise ValueError("Pick a broad vertical face of each facing wall.")
        u=1-axis
        low=max(I[u][0],J[u][0]-drift)
        high=min(I[u][1],J[u][1]-drift)
        if low>=high:
            raise ValueError("Align the rooms so their interiors overlap across the gap.")
        start,end=A[axis][1],B[axis][0]
        z,top=I[2][0],min(I[2][1],J[2][1])
        def box(x0,x1,y0,y1,z0,z1):
            return create_box_brush(*( (x0,y0,z0,x1,y1,z1) if axis==0 else (y0,x0,z0,y1,x1,z1) ), material="textures/common/caulk")
        others=[brush for o in world.objects if o.id not in (a.id,b.id) for brush in o.brushes]
        others.extend(create_box_brush(*o['bounds']) for o in world.openings)
        if operation=='Joint':
            half=(end-start)/2
            if abs(half/grid-round(half/grid))>1e-6:
                raise ValueError("Half the gap misses Grid. Choose a finer grid.")
            for obj,bounds,delta in ((a,A,half),(b,B,-half)):
                sweep=box(bounds[axis][0]+min(0,delta),bounds[axis][1]+max(0,delta),
                          *bounds[u],*bounds[2])
                if any(geo.intersects(sweep,o) for o in others):
                    raise ValueError("Another object occupies the move. Clear the space first.")
                offset=(delta,0,0) if axis==0 else (0,delta,0)
                self.originals.extend(obj.brushes)
                obj.brushes=tuple(PlaneSolidService().translated(br,*offset) for br in obj.brushes)
                self.proposed.extend(obj.brushes)
                obj.properties=edit.mark_group_transformed(obj,'MOVE')
                obj.properties['room_pair_edit']={'action':'Align Rooms','offset':list(offset)}
            self.after=selected
            self.description=f"Move both rooms {half:g} units each along {'XY'[axis]} toward the midpoint. Keep both walls."
            return
        t=max(16,grid)
        for obj,index,inside in ((a,W[axis,1],I),(b,V[axis,0],J)):
            left,right=wall_span(obj,index,axis,inside,geo)
            shift=drift if obj is b else 0
            low,high=max(low,left-shift),min(high,right-shift)
        width,height=profile
        if profile not in ((48,96),(64,112),(96,128),(128,128),(192,160),(256,192)) or grid<=0 or width%grid or height%grid:
            raise ValueError("Choose a supported opening and Grid 8 or 16.")
        y=(centre_at-width/2 if centre_at is not None else round(((low+high-width)/2)/grid)*grid)+(offset or 0)
        if y-t<low or y+width+t>high or z+height>top or any(0<room[2][1]-z-height<t for room in (I,J)):
            raise ValueError("Not enough space for the corridor and its frame.")
        full=box(start,end,y-t,y+width+t,z-t,z+height+t)
        cut=box(I[axis][1],J[axis][0],y,y+width,z,z+height)
        if any(abs(x/grid-round(x/grid))>1e-6 for br in (full,cut) for v in geo.vertices(br) for x in v):
            raise ValueError("Wall or floor misses Grid. Choose a finer grid.")
        # Try the closest grid slots to the common centre. An explicit slide is exact.
        centre=y
        def slots():
            yield centre
            if offset is not None:return
            for distance in range(1,257):
                step=distance*grid
                if centre-step<low+t and centre+step>high-width-t:break
                if centre-step>=low+t:yield centre-step
                if centre+step<=high-width-t:yield centre+step
        # AABB only rejects separated pairs. Touching stays with exact CSG.
        def near(o):
            b=geo.bounds(o)
            return (getattr(b,'max_'+'xy'[axis])>=I[axis][1] and
                    getattr(b,'min_'+'xy'[axis])<=J[axis][0] and
                    b.max_z>=z-t and b.min_z<=z+height+t)
        others=[o for o in others if near(o)]
        for y in slots():
            if y!=centre:
                full=box(start,end,y-t,y+width+t,z-t,z+height+t)
                cut=box(I[axis][1],J[axis][0],y,y+width,z,z+height)
            if not any(geo.intersects(br,o) for o in others for br in (full,cut)):break
        else:
            raise ValueError("No clear straight passage found. Slide the passage or clear the gap.")
        if drift:
            if abs(drift)!=end-start-64 or drift%grid or offset!=0:
                raise ValueError('Diagonal needs two 32 unit leads and a grid-aligned 45 degree run.')
            from dmd.core.geometry import create_convex_prism_brush
            def prism(x0,x1,d0,d1,l,r,bottom,ceiling):
                ring=[(x0,l+d0),(x1,l+d1),(x1,r+d1),(x0,r+d0)]
                if axis:ring=[(v,u) for u,v in reversed(ring)]
                return create_convex_prism_brush(ring,bottom,ceiling,'textures/common/caulk')
            sections=[]
            for x0,x1,d0,d1 in ((start,start+32,0,0),(start+32,end-32,0,drift),(end-32,end,drift,drift)):
                envelope=prism(x0,x1,d0,d1,y-t,y+width+t,z-t,z+height+t)
                void=prism(x0,x1,d0,d1,y,y+width,z,z+height)
                pieces=geo.subtract(envelope,void)
                if len(pieces)!=4 or any(geo.intersects(piece,void) for piece in pieces):
                    raise ValueError('Diagonal lining cannot be verified.')
                sections.extend(pieces)
        for obj,index in ((a,W[axis,1]),(b,V[axis,0])):
            if drift:
                ymin=y+(drift if obj is b else 0)
                cut=box(*( (I[axis][1],start) if obj is a else (end,J[axis][0]) ),
                        ymin,ymin+width,z,z+height)
            parts=geo.subtract(obj.brushes[index],cut)
            if len(parts)!=(2 if geo.bounds(obj.brushes[index]).max_z==z+height else 3):
                raise ValueError("Cannot safely open this wall.")
            self.originals.append(obj.brushes[index])
            self.proposed.extend(parts)
            props=edit.mark_modified(obj,'CONNECT')
            old_id=props['brush_ids'][index]
            props['brush_ids'][index:index+1]=[new_id('brush') for _ in parts]
            self.mapping[old_id]=props['brush_ids'][index:index+len(parts)]
            if props.get('room_pair_edit'):
                props['previous_room_edits']=[*props.get('previous_room_edits',()),props['room_pair_edit']]
            props['room_pair_edit']={'action':'Connect Rooms','source':old_id,'pieces':self.mapping[old_id]}
            if props.get('brush_roles'):
                roles=list(props['brush_roles'])
                roles[index:index+1]=[roles[index]]*len(parts)
                props['brush_roles']=roles
            obj.properties=props
            obj.brushes=(*obj.brushes[:index],*parts,*obj.brushes[index+1:])
            if any(geo.intersects(br,cut) for br in obj.brushes):
                raise ValueError("The passage is obstructed.")
        bounds=geo.bounds(full)
        corridor=create_manual_block('Corridor',(bounds.min_x,bounds.min_y,bounds.min_z,
                                                 bounds.max_x,bounds.max_y,bounds.max_z))
        corridor.brushes=tuple(sections) if drift else geo.subtract(full,cut)
        if len(corridor.brushes)!=(12 if drift else 4):
            raise ValueError("Cannot certify a straight corridor.")
        corridor.properties['brush_ids']=[new_id('brush') for _ in corridor.brushes]
        if any(geo.intersects(br,cut) for br in corridor.brushes):
            raise ValueError("The corridor is not clear.")
        self.proposed.extend(corridor.brushes)
        corridor.properties['room_pair_edit']={'action':'Connect Rooms','rooms':list(self.group_ids),
                                               'cuts':self.mapping,'clearance':[width,height]}
        if drift:
            corridor.properties['room_pair_edit']['diagonal']=[axis,drift]
        from .network import record
        record(corridor,self.before,selected)
        self.after=[*selected,corridor]
        self.description=f"Passage centre on {'XY'[u]} {y+width/2:g}. Open both walls and bridge {end-start:g} units along {'XY'[axis]}. Keep both rooms in place. Clear passage {width:g} x {height:g}."

    def frame(self):
        from dmd.project.generative_preview import PreviewFrame,PreviewWireframe
        def wire(i,brush):
            m=PlaneSolidService().analyze(brush).metrics
            return PreviewWireframe(str(i),m.vertices,m.edges)
        return PreviewFrame('room-pair',tuple(wire(i,b) for i,b in enumerate(self.proposed)),
                            tuple(wire(i,b) for i,b in enumerate(self.originals)))

    def redo(self):
        objects=self.project.physical_world.objects
        changed={o.id:deepcopy(o) for o in self.after[:2]}
        objects[:]=[changed.get(o.id,o) for o in objects]
        if len(self.after)>2:objects.append(deepcopy(self.after[2]))
        self.project.physical_world.openings[:]=deepcopy(self.new_openings)
        self.changed()

    def undo(self):
        objects=self.project.physical_world.objects
        changed={o.id:deepcopy(o) for o in self.before}
        added=self.after[2].id if len(self.after)>2 else None
        objects[:]=[changed.get(o.id,o) for o in objects if o.id!=added]
        self.project.physical_world.openings[:]=deepcopy(self.old_openings)
        self.changed()
