"""Small world-grid assemblies. Every component participates in M17 validation."""
from dmd.core.generative.registry import GeneratorDefinition
from dmd.core.generative.parameters import ParameterSpec as Spec
from dmd.core.generative.contracts import GeneratedCandidate, GeneratorDiagnostic, SemanticScope
from dmd.core.generative.spatial import SpatialQueries, ConstraintState, QueryState
from dmd.core.geometry import create_box_brush, create_convex_prism_brush
from dmd.core.straight_staircase import StraightStaircase
from dmd.core.vertical_connector import ConnectorAnchor, ConnectorStop, VerticalConnector, VerticalConnectorType
from dmd.project.structural_elements import StructuralElements, component_boxes, require_support
from dmd.project.generative_spatial import ProjectSpatialGeometry

KINDS = ('PILLARS','BEAMS','FRAMES','STAIRS','L_STAIRS','PLATFORM','WALKWAY',
         'ELEVATED','INDUSTRIAL','TECHNICAL','ACCESS','OCTAGON','OCTAGON_X','OCTAGON_Y')


def assembly(context, p):
    kind = p['pattern']
    x,y,z = p['x'],p['y'],p['z']
    w,d,h,t = p['width'],p['depth'],p['height'],p['thickness']
    axis = p['axis']
    anchor = p['anchor']
    count, pitch = p['count'],p['pitch']
    material = p['material']
    parts, supports, spaces = [], [], []

    def box(a,b,c,l,v,k,contact=None,space=False):
        if min(l,v,k)<=0:
            raise ValueError('Insufficient span, height or support spacing.')
        if axis=='Y':
            a,b,l,v = b,a,v,l
        brush = create_box_brush(x+a,y+b,z+c,x+a+l,y+b+v,z+c+k,material)
        if space:
            spaces.append(brush)
        else:
            parts.append(brush)
            if contact:
                supports.append((brush,contact))

    if kind in ('INDUSTRIAL','TECHNICAL'):
        if 7*count-4>16:
            raise ValueError('Maximum two detailed bays per assembly.')
    if kind in ('PILLARS','BEAMS','FRAMES','INDUSTRIAL','TECHNICAL'):
        if kind in ('FRAMES','INDUSTRIAL','TECHNICAL') and (w<=2*t or h-t<p['headroom'] or w-2*t<p['passage']):
            raise ValueError('Frame does not preserve the requested clear width and height.')
        if kind=='INDUSTRIAL' and context.semantic_objects.read()[0]['kind'].upper()!='CORRIDOR':
            raise ValueError('Industrial corridor requires a Corridor.')
        if kind=='TECHNICAL' and context.semantic_objects.read()[0]['kind'].upper()!='ROOM':
            raise ValueError('Technical room requires a Room.')
        if kind in ('FRAMES','INDUSTRIAL','TECHNICAL'):
            if count>4 or pitch<=d:
                raise ValueError('Use at most four frames with pitch greater than depth.')
            for i in range(count):
                b=i*pitch
                group=component_boxes(dict(element='FRAME',axis=axis,x=x+(b if axis=='Y' else 0),
                    y=y+(b if axis=='X' else 0),z=z,width=w,depth=d,height=h,thickness=t,anchor='FLOOR',material=material))
                parts.extend(group)
                supports.extend((post,'FLOOR') for post in group[:2])
                if i and kind in ('INDUSTRIAL','TECHNICAL'):
                    for a in (0,w-t):
                        box(a,b-pitch+d,h-t,t,pitch-d,t)
                        box(a,b-pitch+d,0,t,pitch-d,t,'FLOOR')
            box(t,0,0,w-2*t,(count-1)*pitch+d,h-t,space=True)
        else:
            for i in range(count):
                a,b=(pitch*i,0) if p['repeat']=='ALONG' else (0,pitch*i)
                box(a,b,0,w,d,h,anchor)
    elif kind=='ACCESS':
        openings=[o for o in context.query_data.read()['openings'] if context.sources[0].semantic_id
                  in (o.get('source_semantic_id'),o.get('target_semantic_id'))]
        if context.semantic_objects.read()[0]['kind'].upper()!='ROOM' or p['opening']>=len(openings):
            raise ValueError('Choose an existing physical Opening index for this owner.')
        a,b,c,e,f,g=openings[p['opening']]['bounds']
        if (e-a)==(f-b):
            raise ValueError('Opening orientation ambiguous.')
        axis='X' if e-a>f-b else 'Y'
        region=SpatialQueries(context,ProjectSpatialGeometry()).region_bounds(context.sources[0].semantic_id).value
        side=(region.min_y+region.max_y>b+f) if axis=='X' else (region.min_x+region.max_x>a+e)
        x,y,z=(a,f if side else b-d,c) if axis=='X' else (e if side else a-d,b,c)
        span=e-a if axis=='X' else f-b
        for u in (-t,span):
            box(u,0,0,t,d,g-c,'FLOOR')
        box(-t,0,g-c,span+2*t,d,t)
    elif kind in ('OCTAGON','OCTAGON_X','OCTAGON_Y'):
        order={'OCTAGON':(0,1,2),'OCTAGON_X':(1,2,0),'OCTAGON_Y':(2,0,1)}[kind]
        x,y,z=((x,y,z)[i] for i in order)
        r=w/2
        if r<=t or t<=0:
            raise ValueError('Corner cut must be smaller than half the span.')
        points=[(x+a,y+b) for a,b in ((t,0),(w-t,0),(w,t),(w,w-t),(w-t,w),(t,w),(0,w-t),(0,t))]
        prism=create_convex_prism_brush(points,z,z+h,material)
        if kind!='OCTAGON':
            from dmd.core.geometry import Plane
            def rotate(plane):
                components=(plane.a,plane.b,plane.c)
                return Plane(*(components[order.index(i)] for i in range(3)),plane.d)
            prism.planes=[rotate(face) for face in prism.planes]
        parts.append(prism)
        if anchor!='FREE':
            raise ValueError('Grid octagon requires Independent placement.')
    else:
        start=0
        if kind in ('STAIRS','L_STAIRS','ELEVATED'):
            rise,run=p['rise'],p['run']
            n=round(h/rise)
            if not 1<=n<=10 or abs(n*rise-h)>1e-7 or (kind=='L_STAIRS' and n<2):
                raise ValueError('Height must divide exactly into 1–10 rises (at least two for L).')
            split=n//2 if kind=='L_STAIRS' else n
            sign=-1 if p['reverse'] else 1
            def flight(a,b,dx,dy,steps,base):
                stops=tuple(ConnectorStop(str(i),ConnectorAnchor(a+dx*run*i,b+dy*run*i,base+i*rise,context.deck.read()['id'])) for i in (0,steps))
                stairs=StraightStaircase(VerticalConnector('flight','Flight',VerticalConnectorType.STAIRCASE,stops),w,rise,run,material,rise)
                for tread in stairs.generate_brushes():
                    bb=ProjectSpatialGeometry().bounds(tread)
                    l,v=bb.max_x-bb.min_x,bb.max_y-bb.min_y
                    box(bb.min_x,bb.min_y,0,l,v,bb.max_z,'FLOOR')
                    box(bb.min_x,bb.min_y,bb.max_z,l,v,p['headroom'],space=True)
            flight(0,w/2,sign,0,split,0)
            start=split*run
            if kind=='L_STAIRS':
                corner=start if sign==1 else -start-w
                box(corner,0,0,w,w,split*rise,'FLOOR')
                box(corner,0,split*rise,w,w,p['headroom'],space=True)
                flight(corner+w/2,w,0,1,n-split,split*rise)
            if kind=='ELEVATED' and sign<0:
                start=-start-p['span']
        if kind in ('WALKWAY','PLATFORM','ELEVATED'):
            span=p['span']
            pairs=2 if kind=='PLATFORM' else count
            if pairs<2 or w<=2*t or span<=pairs*t or h<=t:
                raise ValueError('Check deck thickness, width, height and support count.')
            box(start,0,h-t,span,w,t)
            for i in range(pairs):
                for b in (0,w-t):
                    box(start+i*(span-t)/(pairs-1),b,0,t,t,h-t,'FLOOR')
            box(start,0,h,span,w,p['headroom'],space=True)
    if len(parts)>16:
        raise ValueError('Maximum 16 brushes per assembly.')
    return tuple(parts),supports,spaces


class Modular(StructuralElements):
    definition=GeneratorDefinition('dmd.modular','1.0.0',(
        Spec('pattern',str,'PILLARS',choices=KINDS),
        *(Spec(k,float,float(v),-65536 if k in ('x','y','z') else 1,65536) for k,v in
          dict(x=32,y=32,z=0,width=64,depth=16,height=64,thickness=16,pitch=96,
               headroom=48,passage=32,rise=16,run=32,span=144).items()),
        Spec('count',int,2,1,8),Spec('opening',int,0,0,255),
        Spec('axis',str,'X',choices=('X','Y')),Spec('repeat',str,'ALONG',choices=('ALONG','ACROSS')),
        Spec('reverse',int,0,choices=(0,1)),
        *StructuralElements.definition.parameters[-2:]),(SemanticScope.SELECTED,))

    def plan(self,context,parameters):
        return assembly(context,parameters.values.read())[0]

    def validate_candidates(self,context,parameters,candidates):
        try:
            parts,supports,spaces=assembly(context,parameters.values.read())
            if parts!=tuple(c.to_brush() for c in candidates):
                raise ValueError('Incomplete or altered assembly.')
            geo=ProjectSpatialGeometry()
            q=SpatialQueries(context,geo)
            inventory=q.physical_brushes()
            if inventory.state is not QueryState.RESOLVED:
                raise ValueError('Physical inventory incomplete.')
            for brush,contact in supports:
                require_support(brush,contact,inventory.value,geo)
            reserved=context.query_data.read()['connector_reservations'] is not None
            if reserved and any(q.respects_reservations(c).state is not ConstraintState.SATISFIED for c in candidates):
                raise ValueError('Reserved connector volume unavailable or occupied.')
            for brush in spaces:
                probe=GeneratedCandidate.from_brush('clear',context.sources,brush)
                if q.evaluate(probe,require_reservations=reserved).state is not ConstraintState.SATISFIED or any(geo.intersects(brush,part) for part in parts):
                    raise ValueError('Required passage or headroom is blocked or outside grid/scope.')
            for brush in parts:
                for surface in brush.surfaces:
                    surface.validate()
            return ()
        except (ValueError,TypeError,KeyError) as exc:
            return (GeneratorDiagnostic('MODULAR_INVALID',str(exc)),)
