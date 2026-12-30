from enum import Enum
from math import atan2,cos,isfinite,radians,sin

from PySide6.QtCore import QPointF,QRectF,Qt,QTimer,Signal
from PySide6.QtGui import QBrush,QColor,QPainter,QPainterPath,QPainterPathStroker,QPen,QPolygonF,QTransform
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QMenu,QToolTip

from dmd.project import AssemblyPreviewService,CommitScope,PhysicalCommitService,PlaneSolidService
from dmd.gui.viewports.spatial_navigation import CAMERA_TICK_MS,CameraState,ORTHOGRAPHIC_VIEWS,SpatialNavigationService,SpatialView
from dmd.gui.viewports.first_person_noclip import project_point,projection_focal
from dmd.gui.selection import ComponentRef
from dmd.project import PhysicalEditingService
from dmd.gui.viewports.brush_surface_item import face_uv


class LabelMode(str,Enum):OFF="OFF";SELECTED_ONLY="SELECTED_ONLY";ALL="ALL"


class OpenGLViewport(QOpenGLWidget):
    """Spatial preview whose polygons come from authoritative brush planes."""
    selection_requested=Signal(str,bool)
    delete_requested=Signal()
    duplicate_requested=Signal()
    pair_requested=Signal(str)
    face_mode_requested=Signal()
    visibility_requested=Signal(str)
    transform_requested=Signal(str,tuple,tuple,str)
    transform_preview_changed=Signal(str,tuple,tuple)
    def __init__(self,selection_service,parent=None,assembly=False,grid=None):
        super().__init__(parent);self.selection_service=selection_service;self.navigation=SpatialNavigationService();self.project=None;self.highlighted=();self.assembly=assembly;self.preview_service=AssemblyPreviewService();self.preview_scene=None;self.brush_proposal=None;self.proposal_mode=False;self.visible_decks=None;self.selection_mode="SOURCE" if assembly else "OBJECT";self.label_mode=LabelMode.SELECTED_ONLY;self.show_uuids=False;self._drag=None;self._pick_signature=None;self._pick_index=0;self.navigation_timer=QTimer(self);self.navigation_timer.setInterval(CAMERA_TICK_MS);self.navigation_timer.timeout.connect(self._navigation_tick);self.setFocusPolicy(Qt.FocusPolicy.StrongFocus);self.setMouseTracking(True);self.setMinimumSize(320,240);selection_service.changed.connect(self._selection_changed)
        self.grid=grid;self.grid_snap_enabled=True;self.free_zoom=1.0;self.visualization="SOLID";self.transform_orientation="WORLD";self._modal_transform=None;self._gesture_serial=0;self._geometry_hits=[];self._screen_items=[];self.material_registry=None;self._material_pixmaps={};self._mesh_vertex_cache={};self._perspective_framed=False
    @property
    def camera(self):return self.navigation.state
    @property
    def view_mode(self):return self.navigation.mode
    def set_project(self,project,regenerate_proposal=True):
        changed=self.project is not project;self.project=project
        if changed:self._orbital_framed=False
        if changed:self._mesh_vertex_cache.clear();self._perspective_framed=False;self._restore_camera_state()
        if changed:self.navigation.free.framed=False
        self.regenerate_preview(regenerate_proposal);self._ensure_free_framed();self.update()
    def regenerate_preview(self,regenerate_proposal=True):
        self.preview_scene=self.preview_service.build(self.project,self.visible_decks) if self.assembly and self.project is not None else None
        if self.assembly and self.project is not None and regenerate_proposal:
            try:self.brush_proposal=PhysicalCommitService().propose(self.project,[o.id for o in self.project.semantic_world.objects],CommitScope.ALL)
            except (ValueError,RuntimeError):self.brush_proposal=None
        elif self.assembly:self.brush_proposal=None
    def isolate_deck(self,deck_id=None):self.visible_decks=None if deck_id is None else {deck_id};self.regenerate_preview();self.update()
    def set_deck_visible(self,deck_id,visible):
        if self.project is None:return
        if self.visible_decks is None:self.visible_decks={deck.id for deck in self.project.decks}
        self.visible_decks.add(deck_id) if visible else self.visible_decks.discard(deck_id);self.regenerate_preview();self.update()
    def set_label_mode(self,mode):self.label_mode=LabelMode(mode);self.update()
    def set_selection_mode(self,mode):self.selection_mode=str(mode).upper();self._pick_signature=None;self.update()
    def set_visualization(self,mode):self.visualization=str(mode).upper().replace(" ","_");self.update()
    def set_material_registry(self,registry):self.material_registry=registry;self._material_pixmaps.clear();self.update()
    def _texture_pixmap(self,material):
        if self.material_registry is None or not material or material=="_emptyname":return None
        if material not in self._material_pixmaps:
            from dmd.materials.texture_preview import decode_texture_pixmap
            try:entry=self.material_registry.resolve(material);self._material_pixmaps[material]=decode_texture_pixmap(self.material_registry.preview_bytes(material),entry.preview_image if entry else "")
            except (OSError,ValueError,TypeError):self._material_pixmaps[material]=None
        return self._material_pixmaps[material]
    @staticmethod
    def _draw_face_texture(painter,polygon,pixmap,outline):
        """Draw one face without a device-space texture brush.

        The previous QBrush transform was rebuilt from screen-space bounds and
        caused the pattern origin to swim while the camera moved.  A clipped
        face-local composition keeps one image attached to the projected face
        for the whole frame.  Authoritative idTech4 surface parameters remain
        untouched; this is preview rendering only.
        """
        bounds=polygon.boundingRect()
        if bounds.width()<=.5 or bounds.height()<=.5:return
        painter.save();path=QPainterPath();path.addPolygon(polygon);painter.setClipPath(path)
        painter.drawPixmap(bounds,pixmap,QRectF(pixmap.rect()));painter.restore();painter.setBrush(Qt.BrushStyle.NoBrush);painter.setPen(outline);painter.drawPolygon(polygon)
    def set_transform_orientation(self,value):self.transform_orientation=str(value).upper()
    def set_grid_snap_enabled(self,enabled):self.grid_snap_enabled=bool(enabled)
    def begin_transform(self,operation):
        operation=str(operation).upper()
        if operation not in {"MOVE","ROTATE","SCALE","EXTRUDE"} or not self.selection_service.selected_ids:return False
        if operation=="EXTRUDE" and (self.selection_service.selected_component is None or self.selection_service.selected_component.component_type!="FACE"):return False
        if not self.transform_supported(operation):self.setToolTip("This selection does not support " + operation.title());return False
        self._gesture_serial+=1;self._modal_transform={"operation":operation,"axis":"NORMAL" if operation=="EXTRUDE" else None,"start":None,"values":(1,1,1) if operation=="SCALE" else (0,0,0),"gesture_id":f"3d-gesture:{self._gesture_serial}"};self.setFocus();self.update();return True
    def transform_supported(self,operation):
        entities=[item for item in (self.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()) if self.project else ()) if item.get("id") in self.selection_service.selected_ids]
        if not entities:return True
        if len(entities)!=1 or len(self.selection_service.selected_ids)!=1:return False
        entity=entities[0]
        return operation=="MOVE" or (operation=="ROTATE" and (entity.get("kind")=="PLAYER_SPAWN" or entity.get("light_type")=="PROJECTED"))

    def _clip_face(self,vertices):
        if self.view_mode not in {SpatialView.FREE,SpatialView.PERSPECTIVE}:return tuple(vertices)
        camera=self.camera;forward=camera.look_forward
        depth=lambda p:sum((p[i]-camera.position[i])*forward[i] for i in range(3))
        result=list(vertices)
        for boundary,sign in ((camera.near_clip+1e-6,1),(camera.far_clip,-1)):
            source=result;result=[]
            if not source:break
            previous=source[-1];pd=sign*(depth(previous)-boundary)
            for point in source:
                cd=sign*(depth(point)-boundary)
                if (pd>=0)!=(cd>=0):
                    t=pd/(pd-cd);result.append(tuple(previous[i]+t*(point[i]-previous[i]) for i in range(3)))
                if cd>=0:result.append(point)
                previous,pd=point,cd
        return tuple(result)

    @staticmethod
    def _ordered_face(vertices,plane):
        center=OpenGLViewport._center(vertices);normal=(plane.a,plane.b,plane.c)
        helper=(1,0,0) if abs(normal[0])<.9 else (0,1,0)
        cross=lambda a,b:(a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
        u=cross(normal,helper);v=cross(normal,u)
        return tuple(sorted(vertices,key=lambda p:atan2(sum((p[i]-center[i])*v[i] for i in range(3)),sum((p[i]-center[i])*u[i] for i in range(3)))))
    cutaway=True
    _ghosts=None
    _orbital_framed=False

    def set_cutaway(self,on):
        self.cutaway=on
        self.update()

    def _orbit(self,dx,dy):
        c=self.camera
        c.yaw=(c.yaw+dx)%360
        c.pitch=max(-85,min(-10,c.pitch+dy))
        self.update()

    def _frame_orbit(self,bounds):
        if not bounds:return
        c=self.camera
        c.target=tuple((bounds[i]+bounds[i+3])/2 for i in range(3))
        c.pan_x=c.pan_y=0
        diameter=sum((bounds[i+3]-bounds[i])**2 for i in range(3))**.5
        c.distance=max(32,500*diameter/max(1,min(self.width(),self.height())))
        self._orbital_framed=True
        self.update()

    def frame_space(self):
        ids=set(self.highlighted)
        for _,obj in self._objects():
            if obj.semantic_object_id and ids.intersection((obj.id,obj.semantic_object_id,*PhysicalEditingService().brush_ids(obj))):
                verts=[v for vs in self._vertices(obj) for v in vs]
                if verts:self._frame_orbit(tuple(fn(v[i] for v in verts) for fn in (min,max) for i in range(3)))
                return

    def set_view(self,value):
        self.navigation.set_mode(value)
        if self.view_mode is SpatialView.ORBITAL and not self._orbital_framed:
            self.camera.yaw,self.camera.pitch=45,-35.26439
            self._frame_orbit(self._scene_bounds())
        self._ensure_free_framed();self._ensure_perspective_framed();self._store_camera_state();self.update()
    def set_free_fov(self,value):
        value=max(20.0,min(120.0,float(value)));self.navigation.free.state.fov_y=value;self.navigation.states[SpatialView.PERSPECTIVE].fov_y=value;self.update()
    def initializeGL(self):pass
    def resizeGL(self,width,height):self.viewport_size=(width,height)
    def orbital_support_hits(self,hits,owner,required):
        # Only the selected shell may be passed through. Preserve actual obstacles.
        return [h for h in hits if not (self.cutaway and (ghost:=self._ghosts.get((h[1][2],getattr(h[1][3],"brush_id",None)))) and ghost[0]==owner.id and ghost[1]!=required)]

    @staticmethod
    def _near_wall(outline,vertices,forward):
        # Match a complete outer edge to a footprint segment, including split walls.
        edges=list(zip(outline,outline[1:]+outline[:1]))
        area=sum(a[0]*b[1]-a[1]*b[0] for a,b in edges)
        if not area:return False
        matches=[]
        for (x,y),(X,Y) in edges:
            dx,dy=X-x,Y-y
            if bool(dx)==bool(dy):continue
            axis=0 if dx else 1
            span=[v[axis] for v in vertices]
            if max(span)-min(span)<=1e-6:continue
            if min(span)<(min(x,X) if dx else min(y,Y))-1e-5:continue
            if max(span)>(max(x,X) if dx else max(y,Y))+1e-5:continue
            sides=[(dx*(v[1]-y)-dy*(v[0]-x))*(1 if area>0 else -1) for v in vertices]
            if abs(min(sides))<1e-5 and max(sides)<(max(span)-min(span))*abs(dx or dy):
                matches.append((dx*forward[1]-dy*forward[0])*area>1e-5)
        return matches==[True]

    def _shells(self):
        if not self.project or not self.cutaway or self.view_mode is not SpatialView.ORBITAL:return {}
        from dmd.project import DeckAuthoringService
        objects=self.project.semantic_world.objects
        decks={o.deck_id for o in objects}
        deck=DeckAuthoringService().active_id(self.project) or (next(iter(decks)) if len(decks)==1 else None)
        return {o.id:o for o in objects if deck and o.deck_id==deck and o.kind in ("ROOM","CORRIDOR") and o.construction=="HOLLOW"}

    def _objects(self):
        if self.project is None:return ()
        if self.assembly and self.brush_proposal:return tuple((u.semantic_object_id,u.physical_object) for u in self.brush_proposal.units if u.physical_object and (self.visible_decks is None or u.deck_id in self.visible_decks))
        return tuple((o.id,o) for o in self.project.physical_world.objects if not o.properties.get("physical_hidden"))
    @staticmethod
    def _vertices(physical):
        result=[]
        for brush in physical.brushes:
            report=PlaneSolidService().analyze(brush)
            if report.metrics:result.append(tuple(report.metrics.vertices))
        return result
    def _scene_bounds(self,selection_only=False):
        selected=set(self.highlighted)
        vertices=[]
        for object_id,physical in self._objects():
            if not selection_only or object_id in selected:
                vertices.extend(point for points in self._vertices(physical) for point in points)
            else:
                for bid,brush in zip(PhysicalEditingService().brush_ids(physical),physical.brushes):
                    if bid in selected:
                        metrics=PlaneSolidService().analyze(brush).metrics
                        if metrics:vertices.extend(metrics.vertices)
        if self.project:
            vertices.extend(point for mesh in self.project.imported_meshes if mesh.visible and (not selection_only or mesh.id in selected) for point in self._mesh_world_vertices(mesh))
            vertices.extend(tuple(entity.get("origin",(0,0,0))) for entity in self.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()) if not entity.get("hidden") and (not selection_only or entity.get("id") in selected))
        if not vertices:return None
        return tuple(min(point[index] for point in vertices) for index in range(3))+tuple(max(point[index] for point in vertices) for index in range(3))
    def _ensure_free_framed(self):
        if self.view_mode is SpatialView.FREE and not self.navigation.free.framed:self.navigation.free.frame_bounds(self._scene_bounds())
    def _ensure_perspective_framed(self):
        if self.view_mode is SpatialView.PERSPECTIVE and not self._perspective_framed:self._frame_perspective(self._scene_bounds())
    def _store_camera_state(self):
        if self.assembly or self.project is None or self.view_mode is SpatialView.ORBITAL:return
        free=self.navigation.free.state;perspective=self.navigation.states[SpatialView.PERSPECTIVE];self.project.editor_state["spatial_camera_3d_v1"]={"mode":self.view_mode.value,"free":{"position":list(free.position),"yaw":free.yaw,"pitch":free.pitch,"fov_y":free.fov_y},"perspective":{"position":list(perspective.position),"target":list(perspective.target),"distance":perspective.distance,"yaw":perspective.yaw,"pitch":perspective.pitch,"fov_y":perspective.fov_y},"free_framed":self.navigation.free.framed,"perspective_framed":self._perspective_framed}
    def _restore_camera_state(self):
        if self.assembly or self.project is None:return
        data=self.project.editor_state.get("spatial_camera_3d_v1")
        if not isinstance(data,dict):return
        try:
            free=data["free"];perspective=data["perspective"];values=tuple(free["position"])+(free["yaw"],free["pitch"],free["fov_y"])+tuple(perspective["position"])+tuple(perspective["target"])+(perspective["distance"],perspective["yaw"],perspective["pitch"],perspective["fov_y"])
            if not all(isfinite(float(value)) for value in values) or not 20<=float(free["fov_y"])<=120 or not 20<=float(perspective["fov_y"])<=120 or float(perspective["distance"])<1:return
            self.navigation.free.state.position=tuple(free["position"]);self.navigation.free.state.yaw=float(free["yaw"]);self.navigation.free.state.pitch=float(free["pitch"]);self.navigation.free.state.fov_y=float(free["fov_y"]);self.navigation.free.framed=bool(data.get("free_framed"));state=self.navigation.states[SpatialView.PERSPECTIVE];state.position=tuple(perspective["position"]);state.target=tuple(perspective["target"]);state.distance=float(perspective["distance"]);state.yaw=float(perspective["yaw"]);state.pitch=float(perspective["pitch"]);state.fov_y=float(perspective["fov_y"]);self._perspective_framed=bool(data.get("perspective_framed"));self.navigation.set_mode(data.get("mode","Perspective"))
        except (KeyError,TypeError,ValueError):return
    def _frame_perspective(self,bounds):
        if not bounds:return False
        state=self.navigation.states[SpatialView.PERSPECTIVE];state.target=tuple((bounds[i]+bounds[i+3])/2 for i in range(3));extent=max(bounds[3]-bounds[0],bounds[4]-bounds[1],bounds[5]-bounds[2],32);state.distance=max(96,extent*1.65);forward=state.look_forward;state.position=tuple(state.target[i]-forward[i]*state.distance for i in range(3));self._perspective_framed=True;return True
    def _orbit_axes(self):
        c=self.camera
        r=c.horizontal_right
        f=c.look_forward
        return r,(r[1]*f[2],-r[0]*f[2],cos(radians(c.pitch)))

    def _project(self,p):
        if self.view_mode is SpatialView.ORBITAL:
            c=self.camera
            x,y=(sum((p[i]-c.target[i])*a[i] for i in range(3))*self._ortho_scale() for a in self._orbit_axes())
            return QPointF(self.width()/2+c.pan_x+x,self.height()/2+c.pan_y-y)
        x,y,z=p;view=self.view_mode
        if view in {SpatialView.FREE,SpatialView.PERSPECTIVE}:
            projected=project_point(p,self.camera,self.width(),self.height());return QPointF(projected[0],projected[1]) if projected else None
        if view is SpatialView.TOP:a,b=x,-y
        elif view is SpatialView.BOTTOM:a,b=x,y
        elif view is SpatialView.FRONT:a,b=x,-z
        elif view is SpatialView.BACK:a,b=-x,-z
        elif view is SpatialView.LEFT:a,b=y,-z
        elif view is SpatialView.RIGHT:a,b=-y,-z
        else:yaw=radians(self.camera.yaw);pitch=radians(self.camera.pitch);a=x*cos(yaw)-y*sin(yaw);depth=x*sin(yaw)+y*cos(yaw);b=-(z*cos(pitch)-depth*sin(pitch))
        scale=self._ortho_scale();return QPointF(self.width()/2+self.camera.pan_x+(a-self.camera.target[0])*scale,self.height()/2+self.camera.pan_y+(b-self.camera.target[1])*scale)
    @property
    def _top_pick_z(self):
        return max(65536.,getattr(self,"_highest_face",0.)+1.)

    def _physical_preview_brushes(self):
        state=self._modal_transform
        if not state or state["operation"] not in {"MOVE","ROTATE","SCALE"} or self.project is None:return {}
        ids=tuple(self.selection_service.selected_ids);owners={obj.id for obj in self.project.physical_world.objects};brush_ids={value for obj in self.project.physical_world.objects for value in PhysicalEditingService().brush_ids(obj)}
        entity=next((item for item in self.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()) if len(ids)==1 and item.get("id")==ids[0] and item.get("kind")=="VISPORTAL"),None)
        if entity and state["operation"]=="MOVE":
            from dmd.gui.commands import MoveVisportalTechnicalCommand
            values=state.get("values",(0,0,0));target=tuple(entity["origin"][i]+values[i] for i in range(3))
            try:
                command=MoveVisportalTechnicalCommand(self.project,entity["id"],target)
                state.pop("physical_preview_error",None)
                return {key:brush for obj in command.new_objects for key,brush in zip(PhysicalEditingService().brush_ids(obj),obj.brushes)}
            except ValueError as error:state["physical_preview_error"]=str(error);return {}
        if not ids or not set(ids)<=(owners|brush_ids):return {}
        values=state.get("values",(1,1,1) if state["operation"]=="SCALE" else (0,0,0))
        signature=(ids,state["operation"],tuple(values),tuple((obj.id,tuple(tuple(brush.planes) for brush in obj.brushes)) for obj in self.project.physical_world.objects))
        if state.get("physical_preview_signature")==signature:return state["physical_preview_brushes"]
        from dmd.gui.commands.brush_commands import spatial_brush_transform_command
        result={}
        try:
            command=spatial_brush_transform_command(self.project,ids,state["operation"],values,gesture_id=state.get("gesture_id"))
            for key,candidate in command.new.items():
                if key in owners:
                    obj=next(obj for obj in self.project.physical_world.objects if obj.id==key);result.update(zip(PhysicalEditingService().brush_ids(obj),candidate))
                else:result[key]=candidate
            state.pop("physical_preview_error",None)
        except ValueError as error:state["physical_preview_error"]=str(error)
        state["physical_preview_signature"]=signature;state["physical_preview_brushes"]=result
        return result
    def paintGL(self):
        painter=QPainter(self);painter.fillRect(self.rect(),QColor("#141b23"));painter.setRenderHint(QPainter.RenderHint.Antialiasing);self._draw_world_grid(painter);items=self._objects();self._screen_items=[];self._geometry_hits=[]
        physical_preview=self._physical_preview_brushes()
        if self._modal_transform and self._modal_transform["operation"]=="EXTRUDE":
            component=self.selection_service.selected_component;amount=max(self._modal_transform.get("values",(0,0,0)),key=abs)
            if component and abs(amount)>1e-9:
                from dmd.gui.commands import ExtrudeFaceCommand
                try:
                    preview=ExtrudeFaceCommand(self.project,component.brush_id,component.topology_index,amount).created
                    items=(*items,(preview.id,preview));self._modal_transform.pop("physical_preview_error",None)
                except ValueError as error:self._modal_transform["physical_preview_error"]=str(error)
        if self.view_mode in {SpatialView.FRONT,SpatialView.BACK,SpatialView.LEFT,SpatialView.RIGHT}:
            origin=self._project((0,0,0))
            if origin is not None:painter.setPen(QPen(QColor("#546e7a"),1,Qt.PenStyle.DashLine));painter.drawLine(0,int(origin.y()),self.width(),int(origin.y()));painter.drawText(6,int(origin.y())-3,"Z = 0")
        painter.setPen(QColor("#90a4ae"));painter.drawText(16,self.height()-14,f"{self.view_mode.value} · {'Extrusion Preview' if self.assembly else 'Brushes'} · {sum(len(p.brushes) for _,p in items)} brushes")
        self._highest_face=0.
        self._ghosts={}
        shells=self._shells()
        for object_id,physical in items:
            shell=shells.get(physical.semantic_object_id)
            if shell and (physical.id not in shell.generated_object_ids or physical.properties.get("deck_id")!=shell.deck_id):shell=None
            construction=physical.properties.get("construction");points=[]
            brush_ids=PhysicalEditingService().brush_ids(physical)
            for brush_index,source_brush in enumerate(physical.brushes):
                selected=object_id in self.highlighted or brush_ids[brush_index] in self.highlighted
                roles=physical.properties.get("brush_roles",())
                role=roles[brush_index] if brush_index<len(roles) else ""
                roof=role=="CEILING"
                color=QColor("#ffc56e" if selected else "#50a79d" if roof else "#7898aa")
                fill=QColor("#b48344" if selected else "#234c50" if roof else "#456578" if role=="FLOOR" else "#304455")
                fill.setAlpha(28 if roof else 64 if selected else 105)
                brush=physical_preview.get(brush_ids[brush_index],source_brush);report=PlaneSolidService().analyze(brush)
                if report.metrics is None:continue
                vertices=report.metrics.vertices
                ghost=shell and (roof or (role.startswith("WALL") and self._near_wall(shell.footprint,vertices,self.camera.look_forward)))
                if ghost:
                    self._ghosts[physical.id,brush_ids[brush_index]]=(shell.id,role)
                    color.setAlpha(90 if selected else 28)
                    fill.setAlpha(4)
                self._highest_face=max(self._highest_face,max(v[2] for v in vertices))
                screen_vertices={v:self._project(v) for v in vertices}
                points.extend(value for value in screen_vertices.values() if value is not None)
                for face_index,plane in enumerate(brush.planes):
                    face=[v for v in vertices if abs(plane.a*v[0]+plane.b*v[1]+plane.c*v[2]+plane.d)<1e-4]
                    face=self._clip_face(self._ordered_face(face,plane));projected_face=[screen_vertices[v] if v in screen_vertices else self._project(v) for v in face];points.extend(pt for pt in projected_face if pt is not None)
                    if len(face)>=3 and all(value is not None for value in projected_face):
                        polygon=QPolygonF(projected_face);world_face=tuple(face);depth=sum(project_point(v,self.camera,self.width(),self.height())[2] for v in face)/len(face) if self.view_mode in {SpatialView.FREE,SpatialView.PERSPECTIVE} else 0;component=ComponentRef(physical.id,brush_ids[brush_index],"FACE",f"{brush_ids[brush_index]}:face:{face_index}",face_index);self._geometry_hits.append((depth,polygon,physical.id,component,world_face))
                        if not ghost and self.visualization.startswith("TEXTURED"):
                            surface=brush.surfaces[face_index] if face_index<len(brush.surfaces) else None;pixmap=self._texture_pixmap(surface.material if surface else brush.material)
                            if pixmap and surface:
                                painted=False
                                for index in range(1,len(world_face)-1):
                                    triangle=(world_face[0],world_face[index],world_face[index+1]);screen=QPolygonF((projected_face[0],projected_face[index],projected_face[index+1]));uvs=[face_uv(point,plane,surface) for point in triangle];painted=self._draw_uv_triangle(painter,screen,pixmap,uvs,QPen(color if self.visualization.endswith("OVERLAY") else QColor(0,0,0,32),1),flip_v=False) or painted
                                if not painted:self._draw_face_texture(painter,polygon,pixmap,QPen(color,1))
                            else:painter.setBrush(QBrush(fill));painter.setPen(QPen(color,2 if selected else 1));painter.drawPolygon(polygon)
                        else:painter.setBrush(Qt.BrushStyle.NoBrush if self.visualization=="WIREFRAME" else QBrush(fill));painter.setPen(QPen(color,2 if selected else 1));painter.drawPolygon(polygon)
            if points:
                left,right=min(p.x() for p in points),max(p.x() for p in points);top,bottom=min(p.y() for p in points),max(p.y() for p in points);semantic=next((o for o in self.project.semantic_world.objects if o.id==object_id),None)
                if semantic:
                    zs=[vertex[2] for vertices in self._vertices(physical) for vertex in vertices];physical_range=f"{min(zs):g}..{max(zs):g}" if zs else "—";metadata=f"{physical.name}\n{semantic.kind} · {semantic.deck_id}\nBase Z {semantic.base_z:g} · Offset {semantic.properties.get('z_offset',0):g} · Top Z {semantic.base_z+semantic.height:g}\nPhysical Z {physical_range}"
                else:metadata=physical.name
                self._screen_items.append((QRectF(left,top,right-left,bottom-top),object_id,metadata))
                if self.label_mode is not LabelMode.OFF and (self.label_mode is LabelMode.ALL or selected):painter.drawText(left,top-4,physical.name+(f" · {object_id}" if self.show_uuids else ""))
        if self.project:
            for mesh in self.project.imported_meshes:
                if not mesh.visible:continue
                source_vertices=self._mesh_world_vertices(mesh);vertices=self._preview_vertices(mesh.id,source_vertices,self._center(source_vertices));selected=mesh.id in self.highlighted;color=QColor("#ffc56e" if selected else "#80cbc4");painter.setPen(QPen(color,2 if selected else 1));painter.setBrush(Qt.BrushStyle.NoBrush if self.visualization=="WIREFRAME" else QBrush(QColor(64,120,120,45)))
                for face in mesh.mesh.faces:
                    for corners in self._triangulate(face.corners):
                        world=[vertices[corner[0]] for corner in corners];projected=[self._project(value) for value in world]
                        if any(value is None for value in projected):continue
                        polygon=QPolygonF(projected);painted=False
                        if self.visualization.startswith("TEXTURED") and mesh.material_override:
                            pixmap=self._texture_pixmap(mesh.material_override);uvs=[mesh.mesh.uvs[corner[1]] for corner in corners if corner[1] is not None and 0<=corner[1]<len(mesh.mesh.uvs)]
                            if pixmap and len(uvs)==3:painted=self._draw_uv_triangle(painter,polygon,pixmap,uvs,QPen(color if self.visualization.endswith("OVERLAY") else QColor(0,0,0,32),1))
                        if not painted:painter.drawPolygon(polygon)
                        depth=sum(project_point(v,self.camera,self.width(),self.height())[2] for v in world)/3 if self.view_mode in {SpatialView.FREE,SpatialView.PERSPECTIVE} else 0;self._geometry_hits.append((depth,polygon,mesh.id,None,tuple(world)))
            for entity in self.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()):
                if entity.get("hidden"):continue
                origin=tuple(entity.get("origin",(0,0,0)));point=self._project(self._preview_vertices(entity.get("id"),(origin,),origin)[0])
                if point is None:continue
                selected=entity.get("id") in self.highlighted;painter.setPen(QPen(QColor("#ffc56e" if selected else "#ce93d8"),2));painter.setBrush(Qt.BrushStyle.NoBrush);painter.drawEllipse(point,8,8);angle=radians(float(entity.get("angle",0)));painter.drawLine(point,QPointF(point.x()+cos(angle)*18,point.y()-sin(angle)*18));self._screen_items.append((QRectF(point.x()-10,point.y()-10,20,20),entity.get("id"),entity.get("name",entity.get("classname","Technical"))))
            if not getattr(self,"face_tool",None) and not getattr(self,"_generation_preview",None):self._draw_gizmo(painter)
            else:self._gizmo_handles=[]
        if self._modal_transform:
            axis=self._modal_transform.get("axis") or "FREE";values=self._modal_transform.get("values",(0,0,0));painter.setPen(QColor("#ffc56e"));lines=[f"{self._modal_transform['operation']} · {axis} · {max(values,key=abs):+.3g}"]
            selected=next((mesh for mesh in (self.project.imported_meshes if self.project else ()) if mesh.id in self.selection_service.selected_ids),None)
            if selected:
                preview=self._preview_mesh_transform(selected,values);lines.extend((f"Position  X {preview[0]:.3f}  Y {preview[1]:.3f}  Z {preview[2]:.3f}",f"Rotation  X {preview[3]:.3f}°  Y {preview[4]:.3f}°  Z {preview[5]:.3f}°",f"Scale     X {preview[6]:.4f}  Y {preview[7]:.4f}  Z {preview[8]:.4f}"))
            if self._modal_transform.get("physical_preview_error"):lines.append("Blocked: "+self._modal_transform["physical_preview_error"])
            for index,line in enumerate(reversed(lines)):painter.drawText(16,self.height()-18-index*18,line)
        if self.selection_mode=="FACE" and self.selection_service.selected_components:
            painter.save()
            painter.setPen(QPen(QColor("#ffbf42"),3))
            painter.setBrush(QColor(255,174,40,90))
            for hit in self._geometry_hits:
                if hit[3] in self.selection_service.selected_components:
                    painter.drawPolygon(hit[1])
            painter.restore()
        self._draw_generation_preview(painter)
        if getattr(self,'attach_tool',None):
            self.attach_tool.paint(painter)
        from ..opening_markers import draw, draw_axes
        draw(self,painter)
        if getattr(self,'layout_origin',None) is not None:
            draw_axes(self,painter,self.layout_origin)
        if getattr(self,'face_tool',None):
            self.face_tool.paint(painter)
        hover=getattr(self,'wall_hover',None)
        if hover:
            key,label=hover
            painter.save()
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor('#fbbf24'),2,Qt.PenStyle.DotLine))
            for hit in self._geometry_hits:
                if hit[3] and (hit[2],hit[3].brush_id)==key:
                    painter.drawPolygon(hit[1])
            painter.drawText(16,68,label)
            painter.restore()
        if getattr(self,'connection_editor',None):
            self.connection_editor.paint_spatial(painter)
        painter.end()
    def set_generation_preview(self,frame):
        """Presentation-only geometry: excluded from objects, picking and export."""
        self._generation_preview=frame;self.update()
    def _draw_generation_preview(self,painter):
        frame=getattr(self,"_generation_preview",None)
        if frame is None:return
        painter.save();painter.setPen(QPen(QColor("#f5a5ff"),2,Qt.PenStyle.DashLine));painter.setBrush(Qt.BrushStyle.NoBrush)
        if getattr(frame,'pivot',None) is not None and not getattr(self,'face_tool',None):
            point=self._project(frame.pivot)
            if point is not None:
                painter.drawEllipse(point,5,5)
                painter.drawText(point,'  Pivot')
        for wireframe in frame.wireframes:
            # Only shade the silhouette of an individual projected convex brush.
            # In particular, never bridge gaps between separate proposal pieces.
            if self.visualization=="SOLID" and len(frame.wireframes)<=32:
                from .physical2d import _hull
                points=[self._project(v) for v in wireframe.vertices]
                if points and all(pt is not None for pt in points):
                    outline=_hull((pt.x(),pt.y()) for pt in points)
                    painter.save()
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor(176,100,174,136))
                    painter.drawPolygon(QPolygonF([QPointF(*xy) for xy in outline]))
                    painter.restore()
            for first,second in wireframe.edges:
                a=self._project(wireframe.vertices[first]);b=self._project(wireframe.vertices[second])
                if a is not None and b is not None:painter.drawLine(a,b)
        painter.drawText(16,78,"Placement only - click to validate" if getattr(frame,"proposal_id",None)=="layout-hover" else "Generation Preview · not committed");painter.restore()
        painter.save();painter.setPen(QPen(QColor("#fbbf24"),2,Qt.PenStyle.DotLine))
        for wireframe in frame.replaced_wireframes:
            for first,second in wireframe.edges:
                a=self._project(wireframe.vertices[first]);b=self._project(wireframe.vertices[second])
                if a is not None and b is not None:painter.drawLine(a,b)
        painter.restore()
    @staticmethod
    def _draw_uv_triangle(painter,polygon,pixmap,uvs,outline,flip_v=True):
        if pixmap.isNull() or len(polygon)!=3:return False
        source=[QPointF(float(uv[0])*pixmap.width(),((1.0-float(uv[1])) if flip_v else float(uv[1]))*pixmap.height()) for uv in uvs];s0,s1,s2=source;d0,d1,d2=polygon;ax=s1.x()-s0.x();ay=s1.y()-s0.y();bx=s2.x()-s0.x();by=s2.y()-s0.y();det=ax*by-ay*bx
        if abs(det)<1e-9:return False
        ia,ib,ic,id_=by/det,-ay/det,-bx/det,ax/det;dx1=d1.x()-d0.x();dy1=d1.y()-d0.y();dx2=d2.x()-d0.x();dy2=d2.y()-d0.y();m11=dx1*ia+dx2*ib;m21=dx1*ic+dx2*id_;m12=dy1*ia+dy2*ib;m22=dy1*ic+dy2*id_;tx=d0.x()-m11*s0.x()-m21*s0.y();ty=d0.y()-m12*s0.x()-m22*s0.y();path=QPainterPath();path.addPolygon(polygon)
        transform=QTransform(m11,m12,m21,m22,tx,ty);brush=QBrush(pixmap);brush.setTransform(transform);painter.save();painter.setClipPath(path);painter.setBrush(brush);painter.setPen(Qt.PenStyle.NoPen);painter.drawPolygon(polygon);painter.restore();painter.setBrush(Qt.BrushStyle.NoBrush);painter.setPen(outline);painter.drawPolygon(polygon);return True
    def _preview_mesh_transform(self,mesh,values):
        from dmd.gui.commands.mesh_commands import TransformImportedMeshesCommand
        try:
            result=TransformImportedMeshesCommand.transformed(mesh.transform,self._modal_transform["operation"],values,self.transform_orientation)
            self._modal_transform.pop("physical_preview_error",None);return result.values()
        except ValueError as error:
            self._modal_transform["physical_preview_error"]=str(error);return mesh.transform.values()
    @staticmethod
    def _triangulate(corners):return tuple((corners[0],corners[index],corners[index+1]) for index in range(1,len(corners)-1))
    def _mesh_world_vertices(self,mesh):
        signature=(mesh.transform,mesh.scale_factor,id(mesh.mesh));cached=self._mesh_vertex_cache.get(mesh.id)
        if cached and cached[0]==signature:return cached[1]
        rx,ry,rz=(radians(v) for v in mesh.transform.rotation);sx,sy,sz=mesh.transform.scale;tx,ty,tz=mesh.transform.position;output=[]
        for x,y,z in mesh.mesh.vertices:
            x,y,z=x*sx,y*sy,z*sz;y,z=y*cos(rx)-z*sin(rx),y*sin(rx)+z*cos(rx);x,z=x*cos(ry)+z*sin(ry),-x*sin(ry)+z*cos(ry);x,y=x*cos(rz)-y*sin(rz),x*sin(rz)+y*cos(rz);output.append((x+tx,y+ty,z+tz))
        result=tuple(output);self._mesh_vertex_cache[mesh.id]=(signature,result);return result
    @staticmethod
    def _center(vertices):return tuple(sum(value[index] for value in vertices)/len(vertices) for index in range(3)) if vertices else (0,0,0)
    def _preview_vertices(self,object_id,vertices,center):
        selected=object_id in self.highlighted
        if not selected and self.project:
            physical=next((value for value in self.project.physical_world.objects if value.id==object_id),None);selected=bool(physical and set(PhysicalEditingService().brush_ids(physical))&set(self.highlighted))
        if not self._modal_transform or not selected:return tuple(vertices)
        operation=self._modal_transform["operation"];values=self._modal_transform.get("values",(0,0,0));cx,cy,cz=center;output=[]
        if self.project:
            mesh=next((value for value in self.project.imported_meshes if value.id==object_id),None)
            if mesh:
                from copy import copy
                from dmd.project.model import Transform3D
                transformed=self._preview_mesh_transform(mesh,values);preview=copy(mesh);preview.transform=Transform3D(transformed[:3],transformed[3:6],transformed[6:]);return self._mesh_world_vertices(preview)
        if operation=="EXTRUDE":return tuple(vertices)
        for px,py,pz in vertices:
            x,y,z=px-cx,py-cy,pz-cz
            if operation=="MOVE":x,y,z=x+values[0],y+values[1],z+values[2]
            elif operation=="SCALE":x,y,z=x*values[0],y*values[1],z*values[2]
            else:
                rx,ry,rz=(radians(v) for v in values);y,z=y*cos(rx)-z*sin(rx),y*sin(rx)+z*cos(rx);x,z=x*cos(ry)+z*sin(ry),-x*sin(ry)+z*cos(ry);x,y=x*cos(rz)-y*sin(rz),x*sin(rz)+y*cos(rz)
            output.append((x+cx,y+cy,z+cz))
        return tuple(output)
    def _gizmo_vector(self,vector):
        if self.transform_orientation=="LOCAL" and self.project:
            meshes=[mesh for mesh in self.project.imported_meshes if mesh.id in self.highlighted]
            if len(meshes)==1:
                from dmd.gui.commands.mesh_commands import TransformImportedMeshesCommand
                return TransformImportedMeshesCommand._local_vector(vector,meshes[0].transform.rotation)
        return vector
    def _draw_gizmo(self,painter):
        self._gizmo_handles=[]
        if not self.highlighted:return
        bounds=self._scene_bounds(True)
        if not bounds:return
        center=tuple((bounds[i]+bounds[i+3])/2 for i in range(3));origin=self._project(center)
        if origin is None:return
        operation=self._modal_transform["operation"] if self._modal_transform else "MOVE"
        if operation=="EXTRUDE" or not self.transform_supported(operation):return
        if operation=="SCALE" and self.transform_orientation=="WORLD" and any(mesh.id in self.highlighted and any(abs(v)>1e-9 for v in mesh.transform.rotation) for mesh in self.project.imported_meshes):
            polygon=QPolygonF(QRectF(origin.x()-7,origin.y()-7,14,14));painter.setPen(QPen(QColor("#ffc56e"),2));painter.drawPolygon(polygon);self._gizmo_handles.append(("UNIFORM",polygon));return
        from dmd.gui.responsive import handle_pixels
        projected=[]
        for axis in range(3):
            point=list(center)
            point[axis]+=1
            screen=self._project(tuple(point))
            if screen is not None:
                projected.append(((screen.x()-origin.x())**2+(screen.y()-origin.y())**2)**.5)
        scale=max(projected,default=0)
        if scale<=1e-9:return
        length=handle_pixels(self)/scale
        colors=(QColor("#ef5350"),QColor("#66bb6a"),QColor("#42a5f5"))
        technical=any(item.get("id") in self.highlighted for item in self.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()))
        for index,label in enumerate("XYZ"):
            if technical and operation=="ROTATE" and label!="Z":continue
            color=colors[index];painter.setPen(QPen(color,3));path=QPainterPath()
            if operation=="ROTATE":
                other=[i for i in range(3) if i!=index];screen=[]
                for step in range(65):
                    angle=step*2*3.141592653589793/64;vector=[0.,0.,0.];vector[other[0]]=length*cos(angle);vector[other[1]]=length*sin(angle);vector=self._gizmo_vector(vector);screen.append(self._project(tuple(center[i]+vector[i] for i in range(3))))
                if any(point is None for point in screen):continue
                path.moveTo(screen[0])
                for point in screen[1:]:path.lineTo(point)
                painter.drawPath(path)
            else:
                delta=self._gizmo_vector(tuple(length if i==index else 0 for i in range(3)));end=self._project(tuple(center[i]+delta[i] for i in range(3)))
                if end is None:continue
                path.moveTo(origin);path.lineTo(end);painter.drawPath(path);painter.drawText(end,label)
                if operation=="SCALE":painter.fillRect(QRectF(end.x()-5,end.y()-5,10,10),color)
                else:painter.drawEllipse(end,4,4)
            stroker=QPainterPathStroker();stroker.setWidth(20);self._gizmo_handles.append((label,stroker.createStroke(path).toFillPolygon()))
        if operation!="MOVE":return
        quarter=length*.18;vectors={label:self._gizmo_vector(tuple(quarter if i==index else 0 for i in range(3))) for index,label in enumerate("XYZ")}
        for plane,first,second,color in (("XY","X","Y",QColor(255,235,59,80)),("XZ","X","Z",QColor(255,82,82,80)),("YZ","Y","Z",QColor(102,187,106,80))):
            a=vectors[first];b=vectors[second];base=tuple(center[i]+2*(a[i]+b[i]) for i in range(3));world=(base,tuple(base[i]+a[i] for i in range(3)),tuple(base[i]+a[i]+b[i] for i in range(3)),tuple(base[i]+b[i] for i in range(3)));screen=[self._project(point) for point in world]
            if all(point is not None for point in screen):
                polygon=QPolygonF(screen);painter.setBrush(QBrush(color));painter.setPen(QPen(QColor(color.red(),color.green(),color.blue()),1));painter.drawPolygon(polygon);self._gizmo_handles.append((plane,polygon))
    def _ortho_scale(self):
        return max(.03,min(4,420/self.camera.distance))

    def _exact_hit(self,point,*,unique=False):
        if self.view_mode not in {SpatialView.FREE,SpatialView.PERSPECTIVE,SpatialView.TOP,SpatialView.ORBITAL}:
            hits = (v for v in self._geometry_hits if v[1].containsPoint(point,Qt.FillRule.OddEvenFill))
            return min(hits,key=lambda value:value[0],default=None)
        hits = self._ordered_hits(point,self._camera_ray(point))
        if self.view_mode is SpatialView.ORBITAL and self.cutaway and self.selection_mode!="FACE":
            hits=[h for h in hits if (h[1][2],getattr(h[1][3],"brush_id",None)) not in (self._ghosts or {})]
        if unique and len(hits)>1 and abs(hits[0][0]-hits[1][0])<1e-6:
            return None
        return hits[0][1] if hits else None

    def _ordered_hits(self,point,ray,*,placement=False):
        """Keep component identity and depth for the entire pick, including occluders."""
        origin,direction=ray
        hits=[]
        broad=[v for v in self._geometry_hits if v[1].boundingRect().adjusted(-.001,-.001,.001,.001).contains(point)]
        if placement:
            # Hidden physical groups are still obstacles. A hidden face is never a support.
            for group in self.project.physical_world.objects:
                if not group.properties.get("physical_hidden"):continue
                ids = PhysicalEditingService().brush_ids(group)
                for index,brush in enumerate(group.brushes):
                    metrics = PlaneSolidService().analyze(brush).metrics
                    if not metrics:raise ValueError("Hidden geometry cannot be verified.")
                    for i,p in enumerate(brush.planes):
                        face = [v for v in metrics.vertices if abs(p.a*v[0]+p.b*v[1]+p.c*v[2]+p.d)<1e-4]
                        if len(face)<3:continue
                        ref=ComponentRef(group.id,ids[index],"FACE",f"{ids[index]}:face:{i}",i)
                        broad.append((0,None,group.id,ref,self._ordered_face(face,p)))
        for value in broad:
            if len(value)<5:
                if value[1].containsPoint(point,Qt.FillRule.OddEvenFill):hits.append((value[0],value))
                continue
            world=value[4];distances=[distance for index in range(1,len(world)-1) if (distance:=self._ray_triangle(origin,direction,world[0],world[index],world[index+1])) is not None]
            if distances:hits.append((min(distances),value))
        return sorted(hits,key=lambda pair:pair[0])

    def _camera_ray(self,point):
        if self.view_mode is SpatialView.ORBITAL:
            c=self.camera
            r,u=self._orbit_axes()
            x=(point.x()-self.width()/2-c.pan_x)/self._ortho_scale()
            y=(self.height()/2+c.pan_y-point.y())/self._ortho_scale()
            f=c.look_forward
            return tuple(c.target[i]+x*r[i]+y*u[i]-262144*f[i] for i in range(3)),f
        if self.view_mode is SpatialView.TOP:
            c = self.camera
            x = c.target[0]+(point.x()-self.width()/2-c.pan_x)/self._ortho_scale()
            y = -c.target[1]-(point.y()-self.height()/2-c.pan_y)/self._ortho_scale()
            return (x,y,self._top_pick_z),(0.,0.,-1.)
        camera=self.camera;forward=camera.look_forward;right=camera.horizontal_right;up=(right[1]*forward[2]-right[2]*forward[1],right[2]*forward[0]-right[0]*forward[2],right[0]*forward[1]-right[1]*forward[0]);focal=projection_focal(self.height(),camera.fov_y);dx=(point.x()-self.width()/2)/focal;dy=(self.height()/2-point.y())/focal;direction=tuple(forward[i]+right[i]*dx+up[i]*dy for i in range(3));length=sum(value*value for value in direction)**.5;return camera.position,tuple(value/length for value in direction)
    @staticmethod
    def _ray_triangle(origin,direction,a,b,c):
        edge1=tuple(b[i]-a[i] for i in range(3));edge2=tuple(c[i]-a[i] for i in range(3));cross=lambda u,v:(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]);dot=lambda u,v:sum(u[i]*v[i] for i in range(3));p=cross(direction,edge2);det=dot(edge1,p)
        if abs(det)<1e-9:return None
        inv=1/det;t=tuple(origin[i]-a[i] for i in range(3));u=dot(t,p)*inv
        if u<0 or u>1:return None
        q=cross(t,edge1);v=dot(direction,q)*inv
        if v<0 or u+v>1:return None
        distance=dot(edge2,q)*inv;return distance if distance>1e-6 else None
    def _draw_world_grid(self,painter):
        if self.grid is None or not self.grid.visible:return
        step=float(self.grid.value)
        if self.view_mode not in {SpatialView.FREE,SpatialView.PERSPECTIVE,SpatialView.ORBITAL}:
            scale=max(.03,min(4,420/self.camera.distance));pixel_step=step*scale
            if pixel_step<=0:return
            origin=self._project((0,0,0));lines=[]
            x=origin.x()%pixel_step
            while x<=self.width():lines.append((QPointF(x,0),QPointF(x,self.height())));x+=pixel_step
            y=origin.y()%pixel_step
            while y<=self.height():lines.append((QPointF(0,y),QPointF(self.width(),y)));y+=pixel_step
            painter.setPen(QPen(QColor("#202b35"),1));
            for start,end in lines:painter.drawLine(start,end)
            return
        if self.view_mode is SpatialView.FREE:
            distance=768.0;forward=self.camera.look_forward;tx,ty,tz=tuple(self.camera.position[index]+forward[index]*distance for index in range(3))
        else:distance=self.camera.distance;tx,ty,tz=self.camera.target
        cx,cy,cz=round(tx/step),round(ty/step),round(tz/step);scale=max(.03,min(4,420/distance));radius=max(32,int(max(self.width(),self.height())/(max(scale*step,1e-9)))+4);segments=[]
        for offset in range(-radius,radius+1,max(1,radius//180) if self.view_mode is SpatialView.ORBITAL else 1):
            if self.view_mode in {SpatialView.FRONT,SpatialView.BACK}:segments.extend(((((cx-radius)*step,0,(cz+offset)*step),((cx+radius)*step,0,(cz+offset)*step)),(((cx+offset)*step,0,(cz-radius)*step),((cx+offset)*step,0,(cz+radius)*step))))
            elif self.view_mode in {SpatialView.LEFT,SpatialView.RIGHT}:segments.extend((((0,(cy-radius)*step,(cz+offset)*step),(0,(cy+radius)*step,(cz+offset)*step)),((0,(cy+offset)*step,(cz-radius)*step),(0,(cy+offset)*step,(cz+radius)*step))))
            else:segments.extend(((((cx-radius)*step,(cy+offset)*step,0),((cx+radius)*step,(cy+offset)*step,0)),(((cx+offset)*step,(cy-radius)*step,0),((cx+offset)*step,(cy+radius)*step,0))))
        painter.setPen(QPen(QColor("#202b35"),1))
        for start,end in segments:
            a,b=self._project(start),self._project(end)
            if a is not None and b is not None:painter.drawLine(a,b)
    def mousePressEvent(self,event):
        if getattr(self,'face_tool',None) and event.button()==Qt.MouseButton.LeftButton:
            self.face_tool.pick(event.position(),True)
            event.accept()
            return
        self.setFocus()
        if event.button()==Qt.MouseButton.LeftButton:
            handle=next((name for name,polygon in reversed(getattr(self,"_gizmo_handles",())) if polygon.containsPoint(event.position(),Qt.FillRule.OddEvenFill)),None)
            if self._modal_transform:
                if handle:self._modal_transform["axis"]=None if handle=="UNIFORM" else handle
                self._modal_transform["start"]=event.position();event.accept();return
            if handle and self.selection_mode!="FACE" and self.begin_transform("MOVE"):self._modal_transform["axis"]=handle;self._modal_transform["start"]=event.position();event.accept();return
            hit=self._exact_hit(event.position());technical_ids={item.get("id") for item in self.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",())} if self.project else set();candidates=([hit[2]] if hit else [])+[object_id for rect,object_id,_text in reversed(getattr(self,"_screen_items",())) if object_id in technical_ids and rect.contains(event.position())];shift=bool(event.modifiers()&Qt.KeyboardModifier.ShiftModifier)
            if hit and self.selection_mode=="FACE" and hit[3] is not None:self.selection_service.select_component(hit[3],toggle=shift);self.update()
            elif hit and self.selection_mode=="BRUSH" and hit[3] is not None:
                self.selection_service.select(hit[3].brush_id,toggle=shift)
            elif candidates:self.selection_service.select(candidates[0],toggle=shift)
            elif not shift:self.selection_service.clear()
            mesh_ids={mesh.id for mesh in self.project.imported_meshes} if self.project else set()
            if hit and hit[2] in mesh_ids and not shift and self.selection_mode=="OBJECT":self.begin_transform("MOVE");self._modal_transform["start"]=event.position()
            event.accept();return
        self._drag=(event.position(),event.button(),event.modifiers());super().mousePressEvent(event)
    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.selection_mode in ("BRUSH","FACE"):
            event.accept()
            return
        if event.button()==Qt.MouseButton.LeftButton:
            hit=self._exact_hit(event.position());technical_ids={item.get("id") for item in self.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",())} if self.project else set();candidates=tuple(([hit[2]] if hit else [])+[object_id for rect,object_id,_text in reversed(getattr(self,"_screen_items",())) if object_id in technical_ids and rect.contains(event.position())]);signature=(round(event.position().x()/4),round(event.position().y()/4),candidates)
            if candidates:self._pick_index=(self._pick_index+1)%len(candidates) if signature==self._pick_signature else min(1,len(candidates)-1);self._pick_signature=signature;self.selection_service.select(candidates[self._pick_index],toggle=bool(event.modifiers()&Qt.KeyboardModifier.ShiftModifier));event.accept();return
        super().mouseDoubleClickEvent(event)
    def mouseMoveEvent(self,event):
        if getattr(self,'face_tool',None) and not event.buttons():
            self.face_tool.pick(event.position(),False)
        if self._modal_transform and self._modal_transform.get("start") is not None:
            start=self._modal_transform["start"];delta=event.position()-start;axis=self._modal_transform.get("axis");operation=self._modal_transform["operation"]
            distance=768.0 if self.view_mode is SpatialView.FREE else self.camera.distance;world_per_pixel=max(.01,distance/max(self.height(),1));amount=(delta.x()-delta.y())*world_per_pixel;values=[0.0,0.0,0.0]
            if operation=="MOVE" and axis is None and self.view_mode in {SpatialView.FREE,SpatialView.PERSPECTIVE}:
                forward=self.camera.look_forward;right=self.camera.horizontal_right;up=(right[1]*forward[2]-right[2]*forward[1],right[2]*forward[0]-right[0]*forward[2],right[0]*forward[1]-right[1]*forward[0]);values=[right[i]*delta.x()*world_per_pixel-up[i]*delta.y()*world_per_pixel for i in range(3)]
            elif operation=="MOVE" and axis in {"XY","XZ","YZ"}:
                forward=self.camera.look_forward;right=self.camera.horizontal_right;up=(right[1]*forward[2]-right[2]*forward[1],right[2]*forward[0]-right[0]*forward[2],right[0]*forward[1]-right[1]*forward[0]);free=[right[i]*delta.x()*world_per_pixel-up[i]*delta.y()*world_per_pixel for i in range(3)];values=free
            elif operation=="MOVE" and axis in {"X","Y","Z"}:
                bounds=self._scene_bounds(True);center=tuple((bounds[i]+bounds[i+3])/2 for i in range(3));index="XYZ".index(axis);vector=self._gizmo_vector(tuple(64 if i==index else 0 for i in range(3)));a=self._project(center);b=self._project(tuple(center[i]+vector[i] for i in range(3)))
                if a is not None and b is not None:
                    dx,dy=b.x()-a.x(),b.y()-a.y();denominator=dx*dx+dy*dy
                    values[index]=(delta.x()*dx+delta.y()*dy)*64/denominator if denominator>1e-6 else 0
            elif operation=="SCALE":
                factor=max(.01,1+(delta.x()-delta.y())/200);values=[factor,factor,factor] if axis is None else [factor if i=={"X":0,"Y":1,"Z":2}[axis] else 1 for i in range(3)]
            elif operation=="ROTATE":values[{"X":0,"Y":1,"Z":2}.get(axis,2)]=(delta.x()-delta.y())*.5
            else:values[{"X":0,"Y":1,"Z":2}.get(axis,0)]=amount
            if operation=="MOVE" and (axis is None or axis in {"XY","XZ","YZ"}):
                values=[sum(values[j]*self._gizmo_vector(tuple(1 if k==i else 0 for k in range(3)))[j] for j in range(3)) for i in range(3)]
                if axis:values=[values[i] if "XYZ"[i] in axis else 0 for i in range(3)]
            if operation in {"MOVE","EXTRUDE"} and self.grid_snap_enabled and self.grid:values=[self.grid.quantize(value) for value in values]
            self._modal_transform["values"]=tuple(values);self.transform_preview_changed.emit(operation,tuple(self.selection_service.selected_ids),tuple(values));self.update();event.accept();return
        if self._drag:
            old,button,modifiers=self._drag;delta=event.position()-old;self._drag=(event.position(),button,modifiers)
            if button==Qt.MouseButton.MiddleButton and self.view_mode is SpatialView.FREE:self.navigation.look(delta.x()*.35,-delta.y()*.35)
            elif button==Qt.MouseButton.MiddleButton and self.view_mode is SpatialView.ORBITAL and not modifiers&Qt.KeyboardModifier.ShiftModifier:self._orbit(delta.x()*.35,-delta.y()*.35)
            elif button==Qt.MouseButton.MiddleButton and self.view_mode is SpatialView.PERSPECTIVE and modifiers&Qt.KeyboardModifier.ShiftModifier:self.navigation.pan_perspective(-delta.x()*.8,delta.y()*.8)
            elif button==Qt.MouseButton.MiddleButton and self.view_mode is SpatialView.PERSPECTIVE:self.navigation.orbit_perspective(delta.x()*.35,-delta.y()*.35)
            elif button==Qt.MouseButton.MiddleButton and self.view_mode is not SpatialView.FREE:self.camera.pan_x+=delta.x();self.camera.pan_y+=delta.y()
            self._store_camera_state();self.update()
        elif hasattr(self,"_screen_items"):
            text=next((text for rect,_object_id,text in reversed(self._screen_items) if rect.contains(event.position())),"")
            if text:QToolTip.showText(event.globalPosition().toPoint(),text,self)
            else:QToolTip.hideText()
        super().mouseMoveEvent(event)
    def cancel_transform(self):
        self._modal_transform=None
        self.transform_preview_changed.emit("",(),())
        self.update()

    def _commit_modal_transform(self):
        state=self._modal_transform
        if not state:return
        values=state.get("values",(1,1,1) if state["operation"]=="SCALE" else (0,0,0));ids=tuple(self.selection_service.selected_ids)
        self._modal_transform=None
        self.transform_requested.emit(state["operation"],ids,values,state["gesture_id"])
        self.transform_preview_changed.emit("",(),());self.update()
    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self._modal_transform and self._modal_transform.get("start") is not None:
            self._commit_modal_transform();event.accept();return
        self._drag=None;super().mouseReleaseEvent(event)
    def contextMenuEvent(self,event):
        menu=QMenu(self);duplicate=menu.addAction("Duplicate");frame=menu.addAction("Frame Selection");menu.addSeparator();hide=menu.addAction("Hide Selected");isolate=menu.addAction("Isolate Selection");menu.addSeparator();delete=menu.addAction("Delete Selection")
        if self.view_mode is SpatialView.ORBITAL:
            menu.addAction("Frame Space",self.frame_space)
            menu.addAction("Frame Project",self.frame_project)
        if not self.assembly and self.selection_mode!="FACE":
            menu.addAction("Select Faces",self.face_mode_requested.emit)
        if hasattr(self,'edit_connection_action') and self.selection_service.selected_ids:
            menu.addAction(self.edit_connection_action)
        pair_actions={}
        if not self.assembly and len(self.selection_service.selected_ids)>=2:
            menu.addSeparator()
            pair_actions={menu.addAction("Align Rooms"):"Joint",menu.addAction("Connect Rooms"):"Connect"}
        action=menu.exec(event.globalPos())
        if action in pair_actions:
            self.pair_requested.emit(pair_actions[action])
            return
        if action is duplicate:self.duplicate_requested.emit()
        elif action is frame:self.frame_selection()
        elif action is hide:self.visibility_requested.emit("HIDE")
        elif action is isolate:self.visibility_requested.emit("ISOLATE")
        elif action is delete:self.delete_requested.emit()
    def wheelEvent(self,event):
        if self.view_mode is SpatialView.FREE:self.navigation.move("forward" if event.angleDelta().y()>0 else "backward",.12);self.update()
        elif self.view_mode is SpatialView.PERSPECTIVE:self.navigation.dolly_perspective(.88 if event.angleDelta().y()>0 else 1.14)
        else:self.camera.distance=max(32,self.camera.distance*(.88 if event.angleDelta().y()>0 else 1.14))
        self._store_camera_state();self.update();event.accept()
    def keyPressEvent(self,event):
        if event.isAutoRepeat():event.accept();return
        if self.view_mode is SpatialView.ORBITAL and event.modifiers()&Qt.KeyboardModifier.AltModifier and event.key() in {Qt.Key.Key_Left,Qt.Key.Key_Right}:
            self._orbit(90 if event.key()==Qt.Key.Key_Right else -90,0)
            event.accept()
            return
        if self.view_mode is SpatialView.PERSPECTIVE and event.modifiers()&Qt.KeyboardModifier.AltModifier and event.key() in {Qt.Key.Key_Left,Qt.Key.Key_Right}:
            self.navigation.rotate_perspective_quarter(1 if event.key()==Qt.Key.Key_Right else -1);self._store_camera_state();self.update();event.accept();return
        if event.key() in {Qt.Key.Key_Delete,Qt.Key.Key_Backspace}:self.delete_requested.emit();event.accept();return
        if event.key() in {Qt.Key.Key_G,Qt.Key.Key_R,Qt.Key.Key_S,Qt.Key.Key_E} and self.selection_service.selected_ids:
            operation={Qt.Key.Key_G:"MOVE",Qt.Key.Key_R:"ROTATE",Qt.Key.Key_S:"SCALE",Qt.Key.Key_E:"EXTRUDE"}[event.key()]
            if self.begin_transform(operation):event.accept();return
            event.ignore();return
        if self._modal_transform and event.key() in {Qt.Key.Key_X,Qt.Key.Key_Y,Qt.Key.Key_Z}:self._modal_transform["axis"]={Qt.Key.Key_X:"X",Qt.Key.Key_Y:"Y",Qt.Key.Key_Z:"Z"}[event.key()];event.accept();return
        if self._modal_transform and event.key() in {Qt.Key.Key_Return,Qt.Key.Key_Enter}:self._commit_modal_transform();event.accept();return
        if self._modal_transform and event.key()==Qt.Key.Key_Escape:self.cancel_transform();event.accept();return
        direction=SpatialNavigationService.direction_for_key(event.key(),event.modifiers())
        if direction and self.navigation.press(direction,SpatialNavigationService.speed_multiplier(event.modifiers())):self.navigation_timer.start();self.update();event.accept();return
        super().keyPressEvent(event)
    def keyReleaseEvent(self,event):
        if event.isAutoRepeat():event.accept();return
        direction=SpatialNavigationService.direction_for_key(event.key(),event.modifiers())
        if direction:self.navigation.release(direction);event.accept();return
        super().keyReleaseEvent(event)
    def focusOutEvent(self,event):self.navigation.clear_input();self.navigation_timer.stop();super().focusOutEvent(event)
    def _navigation_tick(self):
        if self.navigation.tick():self._store_camera_state();self.update()
        if not self.navigation.held:self.navigation_timer.stop()
    def pick(self,object_id,additive=False):self.selection_requested.emit(object_id,additive)
    def set_brush_proposal(self,proposal):self.brush_proposal=proposal;self.update()
    def _selection_changed(self,ids):self.highlighted=tuple(ids);self.update()
    def navigate(self,*,yaw_delta=0,pitch_delta=0,distance_delta=0):
        if self.view_mode is SpatialView.FREE:self.navigation.look(yaw_delta,pitch_delta)
        else:self.camera.yaw+=yaw_delta;self.camera.pitch+=pitch_delta;self.camera.distance=max(1,self.camera.distance+distance_delta)
        self._store_camera_state();self.update()
    def reset_camera(self):self.navigation.reset_current();self.frame_project()
    def reset_all_views(self):self.navigation.reset_all();self.frame_project()
    def frame_project(self):
        if self.view_mode is SpatialView.ORBITAL:return self._frame_orbit(self._scene_bounds())
        if self.view_mode is SpatialView.FREE:self.navigation.free.frame_bounds(self._scene_bounds())
        elif self.view_mode is SpatialView.PERSPECTIVE:self._frame_perspective(self._scene_bounds())
        else:self.camera.target=(0,0,64);self.camera.pan_x=0;self.camera.pan_y=0;self.camera.distance=768
        self._store_camera_state();self.update()
    def frame_selection(self):
        if self.view_mode is SpatialView.ORBITAL:return self._frame_orbit(self._scene_bounds(True))
        if self.view_mode is SpatialView.FREE:self.navigation.free.frame_bounds(self._scene_bounds(True))
        elif self.view_mode is SpatialView.PERSPECTIVE:self._frame_perspective(self._scene_bounds(True))
        self._store_camera_state();self.update()
