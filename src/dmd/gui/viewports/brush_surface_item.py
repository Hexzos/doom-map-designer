"""Face-local brushDef3 UVs projected into the existing Qt brush viewport."""
from math import atan2, cos, sin, sqrt
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QPolygonF, QTransform
from PySide6.QtWidgets import QGraphicsPolygonItem


def texture_axes(plane):
    # brushDef3 axis convention (idMapBrushSide::GetTextureVectors).
    x,y,z=(0.0 if abs(v)<1e-6 else v for v in (plane.a,plane.b,plane.c))
    azimuth=atan2(y,x);elevation=atan2(z,sqrt(x*x+y*y))
    return (-sin(azimuth),cos(azimuth),0.0),(sin(elevation)*cos(azimuth),sin(elevation)*sin(azimuth),-cos(elevation))


def face_uv(point,plane,surface):
    s,t=texture_axes(plane);a=sum(point[i]*s[i] for i in range(3));b=sum(point[i]*t[i] for i in range(3))
    return tuple(row[0]*a+row[1]*b+row[2] for row in surface.texture_matrix())


def clip_depth(vertices,camera):
    result=list(vertices)
    for limit,sign in ((camera.near_clip+1e-5,1),(camera.far_clip,-1)):
        source=result;result=[]
        if not source:break
        def distance(p):return sign*(sum((p[i]-camera.position[i])*camera.look_forward[i] for i in range(3))-limit)
        previous=source[-1];da=distance(previous)
        for current in source:
            db=distance(current)
            if (da>=0)!=(db>=0):
                f=da/(da-db);result.append(tuple(previous[i]+f*(current[i]-previous[i]) for i in range(3)))
            if db>=0:result.append(current)
            previous=current;da=db
    return result


def projected_faces(brush,vertices,project,camera=None):
    faces=[]
    for index,plane in enumerate(brush.planes):
        points=[p for p in vertices if abs(plane.a*p[0]+plane.b*p[1]+plane.c*p[2]+plane.d)<1e-5]
        if len(points)<3:continue
        center=tuple(sum(p[i] for p in points)/len(points) for i in range(3));s,t=texture_axes(plane)
        points.sort(key=lambda p:atan2(sum((p[i]-center[i])*t[i] for i in range(3)),sum((p[i]-center[i])*s[i] for i in range(3))))
        if camera:
            points=clip_depth(points,camera)
            if len(points)<3:continue
        screen=[project(p) for p in points]
        if any(p is None for p in screen):continue
        # A fourth coplanar point allows Qt to represent perspective exactly,
        # including triangular faces, without screen-space texture tiling.
        a=points[0];b=points[1];c=points[2]
        d=tuple(b[i]+c[i]-a[i] for i in range(3))
        controls=(a,b,d,c);target=[project(p,True) for p in controls]
        if any(p is None for p in target):continue
        surface=brush.surfaces[index]
        uv=[face_uv(p,plane,surface) for p in controls]
        depth=sum(sum((p[i]-camera.position[i])*camera.look_forward[i] for i in range(3)) for p in points)/len(points) if camera else 0
        faces.append((depth,index,QPolygonF([QPointF(*p) for p in screen]),uv,target))
    return sorted(faces,key=lambda f:-f[0])


class BrushSurfaceItem(QGraphicsPolygonItem):
    def __init__(self,polygon,brush,faces,texture,fallback):
        super().__init__(polygon);self.source_brush=brush;self.faces=faces;self.texture=texture;self.fallback=fallback
    def paint(self,painter,option,widget=None):
        if not self.faces or self.brush().style()==Qt.BrushStyle.NoBrush:
            super().paint(painter,option,widget);return
        painter.save()
        for _depth,index,polygon,uv,target in self.faces:
            pixmap=self.texture(self.source_brush.surfaces[index].material)
            fallback=QColor(self.fallback);fallback.setAlpha(48);fill=QBrush(fallback)
            if pixmap is not None and not pixmap.isNull():
                source=QPolygonF([QPointF(u*pixmap.width(),v*pixmap.height()) for u,v in uv]);dest=QPolygonF([QPointF(*p) for p in target]);transform=QTransform()
                if QTransform.quadToQuad(source,dest,transform):fill=QBrush(pixmap);fill.setTransform(transform)
            painter.setBrush(fill);painter.setPen(self.pen());painter.drawPolygon(polygon)
        painter.restore()
