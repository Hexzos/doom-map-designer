"""Projection and selection of recorded passages for Modular ACCESS only."""
from dataclasses import dataclass
from math import isfinite
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen
from dmd.core.generative.contracts import FrozenJSON


@dataclass(frozen=True)
class Passage:
    owner: str
    index: int
    center: tuple
    label: str
    record: str


def passages(project, decks=None):
    visible = {g.semantic_object_id for g in project.physical_world.objects
               if not g.properties.get('physical_hidden')}
    names = {d.id: d.name for d in project.decks}
    records = sorted(project.physical_world.openings, key=lambda o: FrozenJSON.capture(o).text)
    for room in project.semantic_world.objects:
        if room.kind != 'ROOM' or room.id not in visible or room.deck_id not in names:
            continue
        if decks is not None and room.deck_id not in decks:
            continue
        owned = [o for o in records if room.id in (o.get('source_semantic_id'), o.get('target_semantic_id'))]
        for index, o in enumerate(owned):
            b = o.get('bounds')
            if not isinstance(b,(list,tuple)) or len(b)!=6 or not all(
                    type(x) in (int,float) and isfinite(x) for x in b):
                continue
            size = [b[i+3]-b[i] for i in range(3)]
            if min(size)<=0 or o.get('contact_axis') not in ('x','y'):
                continue
            w = size[1 if o['contact_axis']=='x' else 0]
            center = tuple((b[i]+b[i+3])/2 for i in range(3))
            label = f"{room.name} / {names[room.deck_id]} / Z {b[2]:g} / {w:g} × {size[2]:g}"
            yield Passage(room.id,index,center,label,FrozenJSON.capture(o).text)


def projected(view):
    for i, passage in enumerate(getattr(view,'passages',())):
        point = view._project(passage.center)
        if point is not None and view.rect().contains(point.toPoint()):
            yield i, QRectF(point.x()-17,point.y()-13,34,26)


def draw(view, painter):
    if not getattr(view,'passages',()):
        return
    painter.save()
    for i, rect in projected(view):
        chosen = i == view.passage_index
        painter.setBrush(QColor('#112333'))
        painter.setPen(QPen(QColor('#ffbf42' if chosen else '#75e2d0'), 3 if chosen else 1))
        painter.drawRoundedRect(rect,5,5)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"{'*' if chosen else ''}{i+1}")
    painter.restore()


def draw_axes(view, painter, origin):
    """Projected world basis at the current layout floor, independent of object transforms."""
    p = view._project(origin)
    if p is None:
        return
    painter.save()
    base = QPointF(68,148)
    for i, (axis, color) in enumerate(zip('XYZ',('#ff8780','#97e683','#8bcaff'))):
        q = view._project(tuple(v+(16 if j==i else 0) for j,v in enumerate(origin)))
        if q is None:
            continue
        delta = q-p
        length = (delta.x()**2+delta.y()**2)**.5
        painter.setPen(QPen(QColor(color),2))
        if length < 1e-6:
            painter.drawText(base+QPointF(-9,5),axis)
        else:
            unit = delta/length
            painter.drawLine(base,base+unit*30)
            painter.drawText(base+unit*43+QPointF(-5,5),axis)
    painter.restore()
