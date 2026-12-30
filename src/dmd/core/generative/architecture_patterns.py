"""Topology, embedding and dimension rules for the first certified design vocabulary."""
from dataclasses import dataclass
from random import Random


@dataclass(frozen=True)
class Navigation:
    roles: tuple[str,...]
    links: tuple[tuple[int,int],...]


PATTERNS = {
    'Linear': Navigation(('entry','hall','destination'),((0,1),(1,2))),
    'Branched': Navigation(('entry','hub','destination','service'),((0,1),(1,2),(1,3))),
    'Hub': Navigation(('hub','entry','destination','service','service'),((0,1),(0,2),(0,3),(0,4))),
    'Perimeter path': Navigation(('entry','hall','destination','service'),((0,1),(1,2),(2,3))),
    'Loop': Navigation(('entry','hall','destination','service'),((0,1),(1,2),(2,3),(3,0))),
}

SLOTS = {
    'Axis': ((0,0),(1,0),(2,0)),
    'Elbow': ((0,0),(1,0),(1,1)),
    'Spine': ((0,0),(1,0),(2,0),(1,1)),
    'Radial': ((0,0),(1,0),(-1,0),(0,1),(0,-1)),
    'Perimeter': ((0,0),(1,0),(1,1),(0,1)),
}


@dataclass(frozen=True)
class Grammar:
    spacing: int
    aspect: tuple[int,int]
    service_width: int
    hall_bonus: int
    linear: str


STYLES = {
    'Classic': Grammar(224,(0,0),0,2,'Axis'),
    'Functional': Grammar(320,(2,-1),32,1,'Elbow'),
    'Mixed': Grammar(288,(-1,1),32,3,'Axis'),
}


@dataclass(frozen=True)
class RoomProfile:
    role: str
    center: tuple[int,int]
    half_size: tuple[int,int]
    profile: str = 'Rectangle'


@dataclass(frozen=True)
class Composition:
    name: str
    rooms: tuple[RoomProfile,...]
    passages: tuple[tuple[int,int,int],...]


def compose(pattern, style, size, width, seed):
    intent = PATTERNS[pattern]
    rule = STYLES[style]
    name = {'Linear':rule.linear,'Branched':'Spine','Hub':'Radial'}.get(pattern,'Perimeter')
    slots = SLOTS[name]
    rng = Random(seed)
    stride = size + rule.spacing
    rooms = []
    for role,(col,row) in zip(intent.roles,slots,strict=True):
        # Only bounded variation within a role. The hub always dominates a service room.
        bonus = {'entry':0,'service':-1,'destination':1,'hall':rule.hall_bonus,'hub':3}[role]
        base = size//2 + 16*(bonus+rng.randrange(2))
        dx,dy = rule.aspect if role!='hub' else (0,0)
        if role=='service':
            dx,dy = 0,-1
        rooms.append(RoomProfile(role,(col*stride,row*stride),(base+16*dx,base+16*dy)))
    passages = []
    for a,b in intent.links:
        x,y = slots[a]
        u,v = slots[b]
        if abs(x-u)+abs(y-v)!=1:
            raise ValueError('The selected link requires an unsupported route.')
        if x>u or y>v:
            a,b = b,a
        technical = 'service' in (rooms[a].role,rooms[b].role)
        passages.append((a,b,width-rule.service_width if technical else width))
    return Composition(name,tuple(rooms),tuple(passages))
