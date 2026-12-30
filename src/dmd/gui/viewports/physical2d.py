"""Orthographic physical-brush viewport with shared selection state."""

from math import atan2,cos,degrees,hypot,radians,sin
from PySide6.QtCore import QLineF,QPointF,QRectF,Qt,QTimer,Signal
from PySide6.QtGui import QColor,QBrush,QPainter,QPainterPath,QPen,QPixmap,QPolygonF,QTransform
from PySide6.QtWidgets import QGraphicsEllipseItem,QGraphicsItem,QGraphicsLineItem,QGraphicsPathItem,QGraphicsPolygonItem,QGraphicsRectItem,QGraphicsScene,QGraphicsSimpleTextItem,QGraphicsView,QMenu
import shiboken6

from dmd.project import BrushAuthoringService,BrushEditMode,BrushViewMode,PhysicalCSGService,PhysicalEditingService,PlaneSolidService
from dmd.gui.provisional_draw import DrawPhase,ProvisionalDrawController
from dmd.gui.commands import ClipPlaneBrushCommand,CreateAuthoredPathBrushCommand,CreateBrushAuthoredPathCommand,CreatePhysicalProposalCommand,ExtrudeFaceCommand,ExtrudeSemanticProfileCommand,MovePhysicalEdgeCommand,MovePhysicalFaceCommand,MovePhysicalVertexCommand,MoveVectorObjectCommand,MoveVisportalTechnicalCommand,RadiusPhysicalEdgeCommand,SplitClipPlaneCommand,TransformPhysicalBrushesCommand,TransformPhysicalGroupsCommand,TransformTechnicalEntityCommand
from dmd.gui.modal_geometry import ClipOperation,ModalToolState
from dmd.gui.commands.vector_commands import ReplaceFootprintCommand
from dmd.gui.selection import ComponentRef
from dmd.gui.transforms import TransformService
from dmd.gui.snapping import SnapMode
from dmd.gui.viewports.spatial_navigation import CAMERA_TICK_MS,SpatialNavigationService,SpatialView
from dmd.gui.viewports.first_person_noclip import project_point
from dmd.gui.viewports.brush_surface_item import BrushSurfaceItem,projected_faces
from dmd.gui.drop_router import CallbackDropHandler,DmdDropRouter,MIME_SVG_CANDIDATE,MIME_TECHNICAL


class Physical2DViewport(QGraphicsView):
    _context_menu=None
    interaction_status=Signal(str)
    delete_requested=Signal()
    duplicate_requested=Signal()
    copy_requested=Signal()
    cut_requested=Signal()
    paste_requested=Signal()
    candidate_accept_requested=Signal()
    candidate_cancel_requested=Signal()
    candidate_moved=Signal(float,float)
    draw_candidate_changed=Signal(bool)
    authored_path_changed=Signal(bool,bool)
    technical_place_requested=Signal(str,object)
    def __init__(self,grid,selection,visibility,parent=None,snap=None):
        self.last_move_observation={}
        self.creation_construction="SOLID";self.creation_thickness=16;self.draw_state=ProvisionalDrawController("BRUSH")
        self.scene_model=QGraphicsScene();super().__init__(self.scene_model,parent);self.grid=grid;self.snap=snap;self.selection=selection;self.visibility=visibility;self.project=None;self.document=None;self.view_mode=SpatialView.FREE;self.navigation=SpatialNavigationService();self.edit_mode=BrushEditMode.OBJECT;self.items_by_id={};self.labels_by_id={};self.label_mode="OFF";self.selected_component=None;self._component_items=[];self.wireframe=False;self._pan=None;self._look=None;self._pick_signature=();self._pick_index=-1;self.navigation_timer=QTimer(self);self.navigation_timer.setInterval(CAMERA_TICK_MS);self.navigation_timer.timeout.connect(self._navigation_tick);self.setFocusPolicy(Qt.FocusPolicy.StrongFocus);self.setMouseTracking(True);self.setAcceptDrops(True);self.setRenderHint(QPainter.RenderHint.Antialiasing);self.setDragMode(QGraphicsView.DragMode.RubberBandDrag);self.scene_model.selectionChanged.connect(self._scene_selection);selection.changed.connect(self._selection_changed);selection.component_changed.connect(self._component_selection_changed)
        self.free_zoom=1.0;self.material_registry=None;self._material_pixmaps={};self.show_semantic_overlay=True;self._object_drag=None;self._gesture_sequence=0;self._active_gesture_id=None;self._authored_path=None;self._authored_path_item=None;self._transform_items=[];self._handle_drag=None;self._keyboard_transform=None;self.authoring_tool="SELECT";self.creation_base_z=0;self.creation_height=128;self._create_drag=None;self._ghost_items=[];self._draw_proposal=None;self._draw_items=[];self._technical_drop_ghost=None;self._svg_candidate=None;self._candidate_items=[];self._candidate_drag=None;self._candidate_external_drag_origin=None;self._clip_operation=None;self._clip_items=[];self.show_dimensions=True;self.show_semantic_profiles=False;self._profile_extrude=None;self._radius_operation=None;self._radius_items=[];self.drop_router=DmdDropRouter(self);self.drop_router.register(CallbackDropHandler(MIME_SVG_CANDIDATE,accept=self._accept_candidate_drop,enter=self._enter_candidate_drop,move=self._move_candidate_drop,leave=self._leave_candidate_drop,drop=self._drop_candidate));self.drop_router.register(CallbackDropHandler(MIME_TECHNICAL,accept=self._accept_technical_drop,move=self._move_technical_drop,leave=lambda p,c:self._clear_technical_drop_ghost(),drop=self._drop_technical))
        self.texture_display_mode="FULL"
        self._refreshing_texture_selection=False
        self._create_grid_step=None;self._create_grid_snap=False
    def set_document(self,document):self.document=document
    def set_view_mode(self,mode):
        if self.view_mode != SpatialView(str(mode).title()):self.cancel_authored_path()
        self.view_mode=SpatialView(str(mode).title());self.navigation.set_mode(self.view_mode)
        if self.authoring_tool=="BRUSH" and self.view_mode is not SpatialView.TOP:
            self.authoring_tool="SELECT";self.setDragMode(QGraphicsView.DragMode.RubberBandDrag);self.interaction_status.emit("Draw Brush V1 uses the Top / XY working plane · tool disabled in this view")
        if self.view_mode is SpatialView.PERSPECTIVE:self._frame_perspective_camera()
        self.regenerate()

    def _frame_perspective_camera(self):
        bounds=self._scene_bounds()
        if not bounds:return False
        state=self.navigation.states[SpatialView.PERSPECTIVE];state.target=tuple((bounds[i]+bounds[i+3])/2 for i in range(3));extent=max(bounds[3]-bounds[0],bounds[4]-bounds[1],bounds[5]-bounds[2],32);state.distance=max(96,extent*1.65);forward=state.look_forward;state.position=tuple(state.target[i]-forward[i]*state.distance for i in range(3));return True
    def set_edit_mode(self,mode):
        value="OBJECT" if mode=="GROUP / OBJECT" else mode;self.edit_mode=BrushEditMode(value);self.selection.set_mode(value);self.selection.clear();self.selected_component=None;self.interaction_status.emit("Group selection" if value=="OBJECT" else "Individual brush selection · double-click cycles overlapping components" if value=="BRUSH" else f"{value.title()} component selection");self.viewport().update()
    def set_project(self,project):
        changed=self.project is not project;self.project=project
        if changed:self.cancel_authored_path()
        if changed:self.navigation.free.framed=False
        self.regenerate()
    def set_free_fov(self,value):
        value=max(20.0,min(120.0,float(value)));self.navigation.free.state.fov_y=value;self.navigation.states[SpatialView.PERSPECTIVE].fov_y=value;self.viewport().update()
    def set_authoring_tool(self,value,base_z=None,height=None,construction=None,thickness=None):
        requested=str(value).upper()
        if requested=="BRUSH" and self.view_mode is not SpatialView.TOP:
            self.authoring_tool="SELECT";self.setDragMode(QGraphicsView.DragMode.RubberBandDrag);self.interaction_status.emit("Draw Brush V1 requires Top view (XY working plane)");return False
        if requested=="BRUSH" and (self._draw_proposal is not None or self.draw_state.phase is not DrawPhase.IDLE):
            self.interaction_status.emit("Finish or cancel the current provisional Draw operation first");return False
        self.authoring_tool=requested
        if base_z is not None:self.creation_base_z=float(base_z)
        if height is not None:self.creation_height=float(height)
        if construction is not None:self.creation_construction=str(construction).upper()
        if thickness is not None:self.creation_thickness=float(thickness)
        self.setDragMode(QGraphicsView.DragMode.NoDrag if self.authoring_tool=="BRUSH" else QGraphicsView.DragMode.RubberBandDrag);self.interaction_status.emit(f"Brush authoring tool · {self.authoring_tool}")
        return True
    def begin_authored_path(self,closed=None):
        if self.view_mode in {SpatialView.FREE,SpatialView.PERSPECTIVE}:
            self.interaction_status.emit("Polygon drawing requires a working plane.");return False
        if self._authored_path is not None or self._draw_proposal is not None:
            self.interaction_status.emit("Finish or cancel the current provisional Draw operation first");return False
        plane={SpatialView.TOP:"XY",SpatialView.BOTTOM:"XY",SpatialView.FRONT:"XZ",SpatialView.BACK:"XZ",SpatialView.LEFT:"YZ",SpatialView.RIGHT:"YZ"}[self.view_mode];self._authored_path={"closed":bool(closed) if closed is not None else False,"close_locked":closed is not None,"plane":plane,"points":[],"provisional":False,"grid_size":float(self.grid.value),"grid_snap":self._grid_snap_active()};self.authoring_tool="AUTHORED_PATH";self.setDragMode(QGraphicsView.DragMode.NoDrag);self.authored_path_changed.emit(False,False);self.interaction_status.emit(f"DRAW POLYGON / POLYLINE · {plane} · click the first node to close · Enter keeps path open · Esc cancels");return True
    def finish_authored_path(self):
        state=self._authored_path
        if state is None:return False
        minimum=3 if state["closed"] else 2
        if len(state["points"])<minimum:self.interaction_status.emit(f"{'Polygon' if state['closed'] else 'Polyline'} requires at least {minimum} nodes");return False
        if state["provisional"]:return True
        state["provisional"]=True
        self.authored_path_changed.emit(True,bool(state["closed"]))
        self.interaction_status.emit("Closed · choose Extrude or Keep outline in the Inspector · Esc cancels" if state["closed"] else "Open · close to extrude or press Enter to keep path")
        return True

    def close_authored_path(self):
        state = self._authored_path
        if not state or len(state["points"]) < 3:
            self.interaction_status.emit("Add at least three corners to close.")
            return False
        state["closed"] = True
        state["provisional"] = False
        return self.finish_authored_path()

    def accept_authored_path(self):
        state=self._authored_path
        if state is None or not state["provisional"]:return False
        command=CreateBrushAuthoredPathCommand(self.project,state["points"],state["closed"],state["plane"],state["grid_size"],state["grid_snap"],self.document.notify_content_changed);self.document.push(command);identifier=command.record["id"];self._clear_authored_path();self.selection.select(identifier);self.interaction_status.emit("Brush-authored geometry accepted · one Undo step · no physical Brush created");return True
    def generate_authored_path_brush(self):
        state=self._authored_path
        if state is None or not state["provisional"] or not state["closed"]:self.interaction_status.emit("Only a closed authored shape can generate a Brush");return False
        try:command=self._path_extrusion()
        except ValueError as error:self.interaction_status.emit(f"Brush generation blocked · {error}");return False
        self.document.push(command);identifier=command.created.id;self._clear_authored_path();self.selection.select(identifier);self.interaction_status.emit(f"Closed shape + {len(command.created.brushes)} Brush(es) committed · one Undo step");return True
    def _path_extrusion(self):
        state = self._authored_path
        points = state["points"]
        if state["plane"] == "XY" and "base" in state:
            points = [(x,y,state["base"]) for x,y,_ in points]
        source = CreateBrushAuthoredPathCommand(self.project,points,True,state["plane"],state["grid_size"],state["grid_snap"])
        return CreateAuthoredPathBrushCommand(self.project,source.record,state.get("height",self.creation_height),
            "_emptyname",self.document.notify_content_changed,hollow_thickness=state.get("thickness"))

    def preview_path_extrusion(self,base,height,thickness):
        state = self._authored_path
        state.update(base=base,height=height,thickness=thickness,preview=())
        try:
            state["preview"] = tuple(self._path_extrusion().created.brushes)
            return len(state["preview"])
        finally:
            self._render_authored_path()

    def cancel_authored_path(self):
        if self._authored_path is None:return False
        self._clear_authored_path();self.interaction_status.emit("Authored geometry cancelled · Project unchanged");return True
    def _clear_authored_path(self):
        if self._authored_path_item is not None and shiboken6.isValid(self._authored_path_item):self.scene_model.removeItem(self._authored_path_item)
        self._authored_path=None;self._authored_path_item=None;self.authoring_tool="SELECT";self.setDragMode(QGraphicsView.DragMode.RubberBandDrag);self.authored_path_changed.emit(False,False)
    def _authored_world_point(self,point):
        world=self._technical_world_point(point);state=self._authored_path
        if state and state["grid_snap"]:world=tuple(self.grid.quantize(value,state["grid_size"]) for value in world)
        return world
    def _render_authored_path(self,hover=None):
        state=self._authored_path
        if state is None:return
        values=list(state["points"]);values.extend([hover] if hover is not None and not state["provisional"] else []);projected=_project(tuple(values),self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom);path=QPainterPath()
        if projected:path.moveTo(*projected[0])
        for point in projected[1:]:path.lineTo(*point)
        if state["closed"] and state["provisional"] and len(projected)>=3:path.closeSubpath()
        if projected and not state["provisional"]:
            path.addEllipse(QPointF(*projected[0]),6,6)
        for brush in state.get("preview",()):
            hull = _hull(_project(PlaneSolidService().analyze(brush).metrics.vertices,self.view_mode,
                                  self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom))
            path.moveTo(*hull[0])
            for vertex in hull[1:]:path.lineTo(*vertex)
            path.closeSubpath()
        if self._authored_path_item is None or not shiboken6.isValid(self._authored_path_item):self._authored_path_item=QGraphicsPathItem();self._authored_path_item.setPen(QPen(QColor("#ffca28"),3,Qt.PenStyle.DashLine));self._authored_path_item.setZValue(2050);self.scene_model.addItem(self._authored_path_item)
        self._authored_path_item.setPath(path)
    def set_show_semantic_profiles(self,value):self.show_semantic_profiles=bool(value);self.regenerate()
    def set_svg_candidate(self,candidate):self._svg_candidate=candidate;self.regenerate()
    def set_visportal_proposal(self,proposal):self._visportal_proposal=proposal;self.regenerate()
    def set_semantic_overlay(self,value):self.show_semantic_overlay=bool(value);self.regenerate()
    def set_material_registry(self,registry):self.material_registry=registry;self._material_pixmaps.clear();self.regenerate()
    def set_texture_display_mode(self,mode):
        value=str(mode).upper().replace(" ","_")
        value={"FULL_TEXTURES":"FULL","NO_TEXTURES":"NONE","SELECTED_TEXTURES":"SELECTED","VISIBLE_TEXTURES":"VISIBLE"}.get(value,value)
        if value not in {"FULL","NONE","SELECTED","VISIBLE"}:raise ValueError("INVALID_TEXTURE_DISPLAY_MODE")
        if value!=self.texture_display_mode:self.texture_display_mode=value;self.regenerate()
    def drawBackground(self,painter,rect):
        painter.fillRect(rect,QColor("#202428"))
        if not self.grid.visible or self.view_mode in {SpatialView.FREE,SpatialView.PERSPECTIVE}:return
        spacing=float(self.grid.value);first_x=int(rect.left()//spacing);last_x=int(-(-rect.right()//spacing));first_y=int(rect.top()//spacing);last_y=int(-(-rect.bottom()//spacing));lines=[]
        for index in range(first_x,last_x+1):lines.append(QLineF(index*spacing,rect.top(),index*spacing,rect.bottom()))
        for index in range(first_y,last_y+1):lines.append(QLineF(rect.left(),index*spacing,rect.right(),index*spacing))
        painter.setPen(QPen(QColor("#343a40"),0));painter.drawLines(lines)
    def _texture_pixmap(self,material):
        if self.material_registry is None or not material or material=="_emptyname":return None
        if material not in self._material_pixmaps:
            from dmd.materials.texture_preview import decode_texture_pixmap
            entry=self.material_registry.resolve(material);data=self.material_registry.preview_bytes(material)
            pixmap=decode_texture_pixmap(data,entry.preview_image if entry else "")
            self._material_pixmaps[material]=pixmap if not pixmap.isNull() else None
        return self._material_pixmaps[material]
    def _material_brush(self,brush,fallback,show_textures=True):
        if not show_textures:return QBrush(fallback)
        pixmap=next((p for surface in brush.surfaces if (p:=self._texture_pixmap(surface.material)) is not None),None)
        return QBrush(pixmap) if pixmap is not None else QBrush(fallback)
    def _show_textures_for(self,ref,obj,hull):
        if self.texture_display_mode=="NONE":return False
        if self.texture_display_mode=="FULL":return True
        if self.texture_display_mode=="SELECTED":return ref.id in self.selection.selected_ids or obj.id in self.selection.selected_ids
        rect=QPolygonF([QPointF(*point) for point in hull]).boundingRect();visible=self.mapToScene(self.viewport().rect()).boundingRect()
        return rect.intersects(visible)
    def _project_brush_faces(self,brush,vertices,show_textures=True):
        if self.wireframe or not show_textures or not any(self._texture_pixmap(surface.material) is not None for surface in brush.surfaces):return []
        camera=self.navigation.state if self.view_mode in {SpatialView.FREE,SpatialView.PERSPECTIVE} else None
        def project(point,unclipped=False):
            if camera:
                if unclipped:
                    from copy import copy
                    c=copy(camera);c.near_clip=-1e30;c.far_clip=1e30
                    depth=sum((point[i]-c.position[i])*c.look_forward[i] for i in range(3))
                    if abs(depth)<1e-8:return None
                    result=project_point(point,c,self.viewport().width(),self.viewport().height())
                else:result=project_point(point,camera,self.viewport().width(),self.viewport().height())
                return result[:2] if result is not None else None
            return _project((point,),self.view_mode,self.navigation.state)[0]
        faces=projected_faces(brush,vertices,project,camera)
        eye={"Top":(0,0,1),"Bottom":(0,0,-1),"Front":(0,-1,0),"Back":(0,1,0),"Left":(-1,0,0),"Right":(1,0,0),"Perspective":(1,1,1)}.get(self.view_mode.value)
        if eye:faces=[face for face in faces if sum(v*n for v,n in zip(eye,(brush.planes[face[1]].a,brush.planes[face[1]].b,brush.planes[face[1]].c)))>1e-8]
        return faces
    def _physical_color(self,obj,ref):
        semantic=self.project.semantic_world.get(obj.semantic_object_id) if self.project and obj.semantic_object_id else None;kind=semantic.kind if semantic else obj.properties.get("semantic_kind")
        colors={"ROOM":"#4caf50","CORRIDOR":"#2196f3","VERTICAL_CONNECTOR":"#fdd835","SOLID":"#9e9e9e","VOID":"#ef5350","NEGATIVE":"#ef5350","REFERENCE":"#78909c"}
        if self.show_semantic_overlay and kind in colors:return QColor(colors[kind])
        return QColor("#ef5350" if ref.provenance.value=="GENERATED_MODIFIED" else "#42a5f5" if ref.provenance.value=="GENERATED_PHYSICAL" else "#66bb6a")
    def accept_draw_candidate(self):
        if self._draw_proposal is None or not self._draw_proposal.can_commit:raise ValueError("DRAW_BRUSH_CANDIDATE_NOT_READY")
        if self.document is None:raise ValueError("BRUSH_DOCUMENT_REQUIRED")
        index=1+sum(obj.name.startswith("Drawn Brush ") for obj in self.project.physical_world.objects);command=CreatePhysicalProposalCommand(self.project,self._draw_proposal,f"Drawn Brush {index}",self.document.notify_content_changed,provenance="MANUAL_PHYSICAL");self.document.push(command);self._draw_proposal=None;self.draw_state.clear();self.draw_candidate_changed.emit(False);self.selection.select(command.created.id);self.regenerate();self.interaction_status.emit("Draw Brush accepted · one Undo step");return command
    def cancel_draw_candidate(self):
        if self._draw_proposal is None:return
        self._draw_proposal=None;self.draw_state.clear();self.draw_candidate_changed.emit(False);self.regenerate();self.interaction_status.emit("Draw Brush cancelled · Physical World unchanged")
    def dragEnterEvent(self,event):
        if not self.drop_router.drag_enter(event):super().dragEnterEvent(event)
    def dragMoveEvent(self,event):
        if not self.drop_router.drag_move(event):super().dragMoveEvent(event)
    def dragLeaveEvent(self,event):
        self.drop_router.drag_leave(event);super().dragLeaveEvent(event)
    def dropEvent(self,event):
        if self.drop_router.recognizes(event.mimeData()):self.drop_router.drop(event);return
        super().dropEvent(event)
    def _accept_candidate_drop(self,payload,context):return self._svg_candidate is not None and payload.source_id==self._svg_candidate.candidate_id and self.view_mode is SpatialView.TOP
    def _enter_candidate_drop(self,payload,context):self._candidate_external_drag_origin=self._svg_candidate.offset;return True
    def _move_candidate_drop(self,payload,context):
        point=self._technical_world_point(self.mapToScene(context.event.position().toPoint()));points=[value for footprint in self._svg_candidate.transformed() for value in footprint];cx=(min(x for x,_ in points)+max(x for x,_ in points))/2;cy=(min(y for _,y in points)+max(y for _,y in points))/2;self._svg_candidate.offset=(self._svg_candidate.offset[0]+point[0]-cx,self._svg_candidate.offset[1]+point[1]-cy);self.candidate_moved.emit(*self._svg_candidate.offset);self.regenerate();self.interaction_status.emit("SVG Candidate placement ghost · release keeps provisional position");return True
    def _leave_candidate_drop(self,payload,context):
        if self._candidate_external_drag_origin is not None and self._svg_candidate is not None:self._svg_candidate.offset=self._candidate_external_drag_origin;self.candidate_moved.emit(*self._svg_candidate.offset);self._candidate_external_drag_origin=None;self.regenerate()
    def _drop_candidate(self,payload,context):self._candidate_external_drag_origin=None;self.candidate_moved.emit(*self._svg_candidate.offset);self.interaction_status.emit("SVG Candidate placed provisionally · Brushes unchanged · Enter accepts · Esc cancels");return True
    def _accept_technical_drop(self,payload,context):return payload.kind in {"PLAYER_SPAWN","POINT_LIGHT","PROJECTED_LIGHT","VISPORTAL"} and self.view_mode is not SpatialView.FREE and (payload.kind!="VISPORTAL" or self.view_mode is SpatialView.TOP)
    def _move_technical_drop(self,payload,context):
        point=self.mapToScene(context.event.position().toPoint())
        if self._technical_drop_ghost is None:self._technical_drop_ghost=QGraphicsRectItem(-16,-16,32,32);self._technical_drop_ghost.setPen(QPen(QColor("#80cbc4"),3,Qt.PenStyle.DashLine));self._technical_drop_ghost.setBrush(QBrush(QColor(38,166,154,45)));self._technical_drop_ghost.setZValue(2100);self.scene_model.addItem(self._technical_drop_ghost)
        self._technical_drop_ghost.setPos(point);self._technical_drop_ghost.setToolTip(payload.kind.replace("_"," ").title()+" · release to create");return True
    def _drop_technical(self,payload,context):
        point=self.mapToScene(context.event.position().toPoint());self._clear_technical_drop_ghost();world=self._technical_world_point(point);step=self.grid.value if self._grid_snap_active() else None
        if step:world=tuple(round(value/step)*step for value in world)
        self.technical_place_requested.emit(payload.kind,world);return True
    def _clear_technical_drop_ghost(self):
        if self._technical_drop_ghost is not None and shiboken6.isValid(self._technical_drop_ghost):self.scene_model.removeItem(self._technical_drop_ghost)
        self._technical_drop_ghost=None
    def regenerate(self):
        selected=self.selection.selected_ids;self.scene_model.blockSignals(True);self.scene_model.clear();self.items_by_id={};self.labels_by_id={};self._transform_items=[];self._handle_drag=None;self._clip_items=[];self._candidate_items=[];self._draw_items=[]
        if self.project:
            service=PhysicalEditingService();solid=PlaneSolidService()
            owners={obj.id:obj for obj in self.project.physical_world.objects}
            for ref in service.refs(self.project):
                obj,index=owners[ref.physical_object_id],ref.brush_index
                if obj.properties.get("physical_hidden") or obj.properties.get("technical_owner_id") or not self.visibility.state(ref.id).visible:continue
                report=solid.analyze(obj.brushes[index])
                if not report.metrics:continue
                points=_project(report.metrics.vertices,self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom);hull=_hull(points)
                if not hull:continue
                show_textures=self._show_textures_for(ref,obj,hull);item=BrushSurfaceItem(QPolygonF([QPointF(*p) for p in hull]),obj.brushes[index],self._project_brush_faces(obj.brushes[index],report.metrics.vertices,show_textures),self._texture_pixmap,self._physical_color(obj,ref));item.setData(0,ref.id);item.setData(1,obj.id);item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable);role=service.role(obj,ref.id);material=next((surface.material for surface in obj.brushes[index].surfaces if surface.material),obj.brushes[index].material);item.setToolTip(f"{ref.name}\n{role} · {ref.provenance.value}\n{report.metrics.plane_count} planes\n{material}");color=self._physical_color(obj,ref);color.setAlpha(28 if self.wireframe else 48);item.setData(31,color.lighter().name());is_selected=ref.id in selected or obj.id in selected;item.setBrush(QBrush(Qt.BrushStyle.NoBrush) if self.wireframe else self._material_brush(obj.brushes[index],color,show_textures));item.setPen(QPen(QColor("#ffca28") if is_selected else color.lighter(),3 if is_selected else 1));self.scene_model.addItem(item);self.items_by_id[ref.id]=item
                label=QGraphicsSimpleTextItem(ref.name);label.setData(0,ref.id);label.setAcceptedMouseButtons(Qt.MouseButton.NoButton);label.setBrush(QBrush(QColor("#eceff1")));label.setPos(item.boundingRect().topLeft());label.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations);label.setVisible(self.label_mode=="ALL" or ref.id in selected);self.scene_model.addItem(label);self.labels_by_id[ref.id]=label
            if self.show_semantic_profiles:
                for semantic in self.project.semantic_world.objects:
                    if len(semantic.footprint)<3:continue
                    points=_project(tuple((x,y,semantic.base_z) for x,y in semantic.footprint),self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom)
                    if len(points)<3:continue
                    item=QGraphicsPolygonItem(QPolygonF([QPointF(*point) for point in points]));item.setData(0,semantic.id);item.setData(1,semantic.id);item.setData(30,"SEMANTIC_PROFILE");item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable);item.setBrush(QBrush(QColor(171,71,188,24)));item.setPen(QPen(QColor("#ce93d8"),2,Qt.PenStyle.DashLine));item.setToolTip(f"Semantic Profile · {semantic.name}\nE: Extrude");item.setZValue(500);self.scene_model.addItem(item);self.items_by_id[semantic.id]=item;label=QGraphicsSimpleTextItem("PROFILE · "+semantic.name);label.setPos(item.boundingRect().topLeft());label.setBrush(QBrush(QColor("#e1bee7")));label.setVisible(self.label_mode=="ALL" or semantic.id in selected);label.setZValue(501);self.scene_model.addItem(label);self.labels_by_id[semantic.id]=label
            for authored in self.project.extensions.get(CreateBrushAuthoredPathCommand.EXTENSION,{}).get("items",()):
                projected=_project(tuple(tuple(point) for point in authored.get("points",())),self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom)
                if len(projected)<2:continue
                path=QPainterPath();path.moveTo(*projected[0])
                for point in projected[1:]:path.lineTo(*point)
                if authored.get("closed"):path.closeSubpath()
                item=QGraphicsPathItem(path);item.setData(0,authored["id"]);item.setData(1,authored["id"]);item.setData(30,"BRUSH_AUTHORED_PATH");item.setData(31,"#ffd54f");item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable);item.setPen(QPen(QColor("#ffca28") if authored["id"] in selected else QColor("#ffd54f"),3 if authored["id"] in selected else 2));item.setToolTip(f"{authored['name']}\n{authored['working_plane']} · authored source · no physical Brush");item.setZValue(550);self.scene_model.addItem(item);self.items_by_id[authored["id"]]=item;label=QGraphicsSimpleTextItem(authored["name"]);label.setPos(item.boundingRect().topLeft());label.setBrush(QBrush(QColor("#ffe082")));label.setVisible(self.label_mode=="ALL" or authored["id"] in selected);self.scene_model.addItem(label);self.labels_by_id[authored["id"]]=label
            for entity in self.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()):
                projected=_project((tuple(entity["origin"]),),self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom)
                if not projected:continue
                x,y=projected[0];kind=entity.get("kind");active=entity["id"] in selected
                if kind=="PLAYER_SPAWN":
                    ox,oy,oz=entity["origin"];bounds=entity.get("reference_bounds",(-16,-16,0,16,16,74));vertices=tuple((ox+x,oy+y,oz+z) for x in (bounds[0],bounds[3]) for y in (bounds[1],bounds[4]) for z in (bounds[2],bounds[5]));helper=_hull(_project(vertices,self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom));item=QGraphicsPolygonItem(QPolygonF([QPointF(*point) for point in helper]));item.setBrush(QBrush(QColor(128,203,196,35)));yaw=radians(float(entity.get("angle",0)));forward=(ox+cos(yaw)*28,oy+sin(yaw)*28,oz+36);fx,fy=_project((forward,),self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom)[0];arrow=QGraphicsLineItem(x,y,fx,fy);arrow.setData(42,entity['id']);arrow.setPen(QPen(QColor("#80cbc4"),3));arrow.setAcceptedMouseButtons(Qt.MouseButton.NoButton);arrow.setZValue(701);self.scene_model.addItem(arrow)
                elif kind=="VISPORTAL":
                    bounds=entity.get("bounds",());vertices=((bounds[0],bounds[1],bounds[2]),(bounds[3],bounds[1],bounds[2]),(bounds[3],bounds[4],bounds[5]),(bounds[0],bounds[4],bounds[5])) if len(bounds)==6 else ();points=_project(vertices,self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom);item=QGraphicsPolygonItem(QPolygonF([QPointF(*point) for point in _hull(points)]));item.setBrush(QBrush(QColor(0,188,212,45)))
                elif entity.get("light_type")=="PROJECTED":
                    target=tuple(entity["origin"][i]+entity.get("light_target",(0,0,-256))[i] for i in range(3));tx,ty=_project((target,),self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom)[0];item=QGraphicsPolygonItem(QPolygonF([QPointF(x-8,y-8),QPointF(x+8,y+8),QPointF(tx,ty)]));item.setBrush(QBrush(QColor(255,167,38,35)))
                else:
                    radius=entity.get("light_radius",(32,32,32))[0] if self.view_mode is SpatialView.TOP else 24;item=QGraphicsEllipseItem(x-radius,y-radius,radius*2,radius*2);item.setBrush(QBrush(QColor(255,238,88,24)))
                item.setData(0,entity["id"]);item.setData(1,entity["id"]);item.setData(30,"TECHNICAL");item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable);item.setPen(QPen(QColor("#ffca28") if active else QColor("#80cbc4"),3 if active else 2));item.setToolTip(f"{entity['name']} · {kind}");item.setZValue(700);self.scene_model.addItem(item);self.items_by_id[entity["id"]]=item;label=QGraphicsSimpleTextItem(entity["name"]);label.setPos(x,y);label.setBrush(QBrush(QColor("#b2dfdb")));label.setVisible(active or self.label_mode=="ALL");label.setZValue(702);self.scene_model.addItem(label);self.labels_by_id[entity["id"]]=label
        if self._svg_candidate is not None:
            for footprint in self._svg_candidate.transformed():
                projected=_project(tuple((x,y,self._svg_candidate.base_z) for x,y in footprint),self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom)
                if len(projected)>=3:
                    item=QGraphicsPolygonItem(QPolygonF([QPointF(*point) for point in projected]));item.setBrush(QBrush(QColor(0,188,212,45)));pen=QPen(QColor("#26c6da"),3,Qt.PenStyle.DashLine);pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin);pen.setCapStyle(Qt.PenCapStyle.FlatCap);pen.setMiterLimit(4);item.setPen(pen);item.setAcceptedMouseButtons(Qt.MouseButton.NoButton);item.setZValue(1900);item.setToolTip("Transient SVG Brush Candidate · Enter accepts · Esc cancels");self.scene_model.addItem(item);self._candidate_items.append(item)
        portal_proposal=getattr(self,"_visportal_proposal",None)
        if portal_proposal is not None:
            for brush in portal_proposal.brushes:
                report=PlaneSolidService().analyze(brush)
                if not report.metrics:continue
                hull=_hull(_project(report.metrics.vertices,self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom))
                if len(hull)>=3:
                    item=QGraphicsPolygonItem(QPolygonF([QPointF(*point) for point in hull]));item.setBrush(QBrush(QColor(171,71,188,70)));item.setPen(QPen(QColor("#ce93d8"),3,Qt.PenStyle.DashLine));item.setAcceptedMouseButtons(Qt.MouseButton.NoButton);item.setZValue(1960);item.setToolTip("Provisional sealed Visportal · Accept or Cancel");self.scene_model.addItem(item)
        if self._draw_proposal is not None:
            for brush in self._draw_proposal.brushes:
                report=PlaneSolidService().analyze(brush)
                if not report.metrics:continue
                hull=_hull(_project(report.metrics.vertices,self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom))
                if len(hull)>=3:
                    item=QGraphicsPolygonItem(QPolygonF([QPointF(*point) for point in hull]));item.setBrush(QBrush(QColor(38,166,154,55)));item.setPen(QPen(QColor("#80cbc4"),3,Qt.PenStyle.DashLine));item.setAcceptedMouseButtons(Qt.MouseButton.NoButton);item.setZValue(1950);item.setToolTip("Provisional Draw Brush · Enter accepts · Esc cancels");self.scene_model.addItem(item);self._draw_items.append(item)
        self._render_authored_path()
        self.scene_model.blockSignals(False);self._selection_changed(selected)
        if self.view_mode is SpatialView.FREE:self._ensure_free_framed()
        else:self.frame_project()
    def _scene_selection(self):
        if not shiboken6.isValid(self.scene_model):return
        key=1 if self.edit_mode is BrushEditMode.OBJECT else 0;self.selection.set_selection(tuple(sorted(set(item.data(key) for item in self.scene_model.selectedItems() if item.data(key)))))
    def _selection_changed(self,ids):
        if not shiboken6.isValid(self.scene_model):return
        if self.texture_display_mode=="SELECTED" and not self._refreshing_texture_selection:
            self._refreshing_texture_selection=True
            try:self.regenerate()
            finally:self._refreshing_texture_selection=False
            return
        self.scene_model.blockSignals(True)
        for value,item in self.items_by_id.items():active=value in ids or item.data(1) in ids;item.setSelected(active);pen=item.pen();pen.setColor(QColor("#ffca28") if active else QColor(item.data(31) or "#90caf9"));pen.setWidth(3 if active else 1);item.setPen(pen);self.labels_by_id[value].setVisible(self.label_mode=="ALL" or (self.label_mode=="SELECTED_ONLY" and active))
        self._refresh_transform_handles();self.scene_model.blockSignals(False);self.viewport().update()
    def _component_selection_changed(self,component):
        self.selected_component=None if component is None else (component.brush_id,component.topology_index)
        for item in self._component_items:
            if shiboken6.isValid(item):self.scene_model.removeItem(item)
        self._component_items=[]
        components=self.selection.selected_components
        if not components or self.project is None:return
        for value in components:self._add_component_highlight(value)
        self.viewport().update()
    def _add_component_highlight(self,component):
        try:
            obj,brush_index=PhysicalEditingService().find(self.project,component.brush_id);metrics=PlaneSolidService().analyze(obj.brushes[brush_index]).metrics
        except ValueError:return
        if not metrics:return
        points=_project(metrics.vertices,self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom);kind=component.component_type;index=component.topology_index
        if kind=="VERTEX" and 0<=index<len(points):
            item=QGraphicsEllipseItem(-6,-6,12,12);item.setPos(QPointF(*points[index]));item.setBrush(QBrush(QColor("#ff5252")));item.setPen(QPen(QColor("#ffffff"),2))
        elif kind=="EDGE" and 0<=index<len(metrics.edges):
            a,b=metrics.edges[index];item=QGraphicsLineItem(points[a][0],points[a][1],points[b][0],points[b][1]);item.setPen(QPen(QColor("#ff5252"),5))
        elif kind=="FACE" and 0<=index<len(obj.brushes[brush_index].planes):
            plane=obj.brushes[brush_index].planes[index];indices=[i for i,point in enumerate(metrics.vertices) if abs(plane.a*point[0]+plane.b*point[1]+plane.c*point[2]+plane.d)<=1e-5];hull=_hull([points[i] for i in indices]);item=QGraphicsPolygonItem(QPolygonF([QPointF(*point) for point in hull]));item.setBrush(QBrush(QColor(255,82,82,90)));item.setPen(QPen(QColor("#ff8a80"),3))
        else:return
        item.setAcceptedMouseButtons(Qt.MouseButton.NoButton);item.setZValue(1500);self.scene_model.addItem(item);self._component_items.append(item)
    def _component_ref(self,obj,brush_id,kind,index):
        brush_index=PhysicalEditingService().brush_ids(obj).index(brush_id);brush=obj.brushes[brush_index];metrics=PlaneSolidService().analyze(brush).metrics
        if not metrics:raise ValueError("INVALID_COMPONENT_REFERENCE")
        if kind=="FACE":
            if not 0<=index<len(brush.planes):raise ValueError("INVALID_COMPONENT_REFERENCE")
            plane=brush.planes[index];identity="face:"+":".join(f"{value:.6g}" for value in (plane.a,plane.b,plane.c,plane.d))
        elif kind=="EDGE":
            if not 0<=index<len(metrics.edges):raise ValueError("INVALID_COMPONENT_REFERENCE")
            identity="edge:"+"|".join(sorted(_vertex_id(metrics.vertices[value]) for value in metrics.edges[index]))
        elif kind=="VERTEX":
            if not 0<=index<len(metrics.vertices):raise ValueError("INVALID_COMPONENT_REFERENCE")
            identity="vertex:"+_vertex_id(metrics.vertices[index])
        else:raise ValueError("INVALID_COMPONENT_REFERENCE")
        return ComponentRef(obj.id,brush_id,kind,identity,index)
    def _pick_component(self,viewport_point):
        if self.edit_mode not in {BrushEditMode.FACE,BrushEditMode.EDGE,BrushEditMode.VERTEX}:return None
        scene=self.mapToScene(viewport_point);service=PhysicalEditingService();solid=PlaneSolidService();tolerance=10/max(abs(self.transform().m11()),1e-9);hits=[]
        brush_ids=tuple(dict.fromkeys(item.data(0) for item in self.items(viewport_point) if item.data(0) and str(item.data(0)).startswith("brush:"))) or tuple(self.items_by_id)
        for brush_id in brush_ids:
            if not str(brush_id).startswith("brush:"):continue
            try:obj,brush_index=service.find(self.project,brush_id)
            except ValueError:continue
            brush=obj.brushes[brush_index];metrics=solid.analyze(brush).metrics
            if not metrics:continue
            projected=_project(metrics.vertices,self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom)
            if self.edit_mode is BrushEditMode.VERTEX:
                for index,point in enumerate(projected):
                    distance=hypot(point[0]-scene.x(),point[1]-scene.y())
                    if distance<=tolerance:hits.append((distance,index,obj,brush_id))
            elif self.edit_mode is BrushEditMode.EDGE:
                for index,(a,b) in enumerate(metrics.edges):
                    distance=_point_segment_distance((scene.x(),scene.y()),projected[a],projected[b])
                    if distance<=tolerance:hits.append((distance,index,obj,brush_id))
            else:
                for index,plane in enumerate(brush.planes):
                    indices=[i for i,point in enumerate(metrics.vertices) if abs(plane.a*point[0]+plane.b*point[1]+plane.c*point[2]+plane.d)<=1e-5];hull=_hull([projected[i] for i in indices])
                    if len(hull)>=3 and QPolygonF([QPointF(*point) for point in hull]).containsPoint(scene,Qt.FillRule.OddEvenFill):
                        depth=max(_view_depth(self.view_mode,metrics.vertices[i]) for i in indices);hits.append((-depth,index,obj,brush_id))
        if not hits:return None
        _score,index,obj,brush_id=min(hits,key=lambda value:(value[0],value[1],value[3]));return self._component_ref(obj,brush_id,self.edit_mode.value,index)
    def _refresh_transform_handles(self,preview_rect=None):
        for item in self._transform_items:
            if shiboken6.isValid(item):self.scene_model.removeItem(item)
        self._transform_items=[]
        if self.view_mode is SpatialView.FREE or not self.selection.selected_ids:return
        selected=[item for item in self.items_by_id.values() if item.data(30)!="BRUSH_AUTHORED_PATH" and (item.data(0) in self.selection.selected_ids or item.data(1) in self.selection.selected_ids)]
        if not selected:return
        rect=preview_rect or selected[0].sceneBoundingRect()
        for item in selected[1:]:rect=rect.united(item.sceneBoundingRect())
        outline=QGraphicsRectItem(rect);pen=QPen(QColor("#ffca28"),1,Qt.PenStyle.DashLine);outline.setPen(pen);outline.setBrush(QBrush(Qt.BrushStyle.NoBrush));outline.setAcceptedMouseButtons(Qt.MouseButton.NoButton);outline.setZValue(1000);self.scene_model.addItem(outline);self._transform_items.append(outline)
        if self.show_dimensions:
            label=QGraphicsSimpleTextItem(f"{rect.width():g}u × {rect.height():g}u · {self.view_mode.value}");label.setPos(rect.center().x(),rect.bottom());label.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations);label.setBrush(QBrush(QColor("#fff176")));label.setZValue(1002);self.scene_model.addItem(label);self._transform_items.append(label)
        points={"nw":rect.topLeft(),"n":QPointF(rect.center().x(),rect.top()),"ne":rect.topRight(),"e":QPointF(rect.right(),rect.center().y()),"se":rect.bottomRight(),"s":QPointF(rect.center().x(),rect.bottom()),"sw":rect.bottomLeft(),"w":QPointF(rect.left(),rect.center().y())}
        technical_ids={entity.get("id") for entity in self.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",())}
        if any(value in technical_ids for value in self.selection.selected_ids):points={}
        for key,point in points.items():
            handle=QGraphicsRectItem(-5,-5,10,10);handle.setPos(point);handle.setData(20,key);nearest=min(selected,key=lambda candidate:(candidate.sceneBoundingRect().center()-point).manhattanLength());handle.setData(21,nearest.data(1 if self.edit_mode is BrushEditMode.OBJECT else 0));handle.setBrush(QBrush(QColor("#ffca28")));handle.setPen(QPen(QColor("#263238")));handle.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations);handle.setZValue(1001);self.scene_model.addItem(handle);self._transform_items.append(handle)
        rotate=QGraphicsEllipseItem(-6,-6,12,12);rotate.setPos(rect.center().x(),rect.top()-24/max(abs(self.transform().m11()),1e-9));rotate.setData(20,"rotate");rotate.setBrush(QBrush(QColor("#29b6f6")));rotate.setPen(QPen(QColor("#e1f5fe")));rotate.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations);rotate.setZValue(1001);self.scene_model.addItem(rotate);self._transform_items.append(rotate)
        self._handle_rect=QRectF(rect)
    def select_component(self,index):
        if self.selection.primary_id is None:raise ValueError("PHYSICAL_SELECTION_EMPTY")
        brush_id=self.selection.primary_id;obj,_=PhysicalEditingService().find(self.project,brush_id);self.selection.select_component(self._component_ref(obj,brush_id,self.edit_mode.value,int(index)));return self.selected_component
    def set_wireframe(self,value):self.wireframe=bool(value);self.regenerate()
    def set_label_mode(self,mode):self.label_mode=getattr(mode,"value",str(mode));self._selection_changed(self.selection.selected_ids)
    def set_show_dimensions(self,value):self.show_dimensions=bool(value);self._refresh_transform_handles()
    def select_all(self):self.selection.set_selection(tuple(dict.fromkeys(item.data(1) for item in self.items_by_id.values())) if self.edit_mode is BrushEditMode.OBJECT else tuple(self.items_by_id))
    def mousePressEvent(self,event):
        if self._authored_path is not None:
            if event.button()==Qt.MouseButton.RightButton:self.cancel_authored_path();event.accept();return
            if event.button()==Qt.MouseButton.LeftButton:
                if self._authored_path["provisional"]:
                    self.interaction_status.emit("Choose an action in the Inspector or Esc to cancel")
                else:
                    world=self._authored_world_point(self.mapToScene(event.position().toPoint()))
                    points=self._authored_path["points"]
                    close_tolerance=8/max(abs(self.transform().m11()),1e-9)
                    if len(points)>=3 and not self._authored_path.get("close_locked") and sum((world[i]-points[0][i])**2 for i in range(3))**.5<=close_tolerance:self._authored_path["closed"]=True;self.finish_authored_path();self._render_authored_path()
                    elif not points or tuple(world)!=tuple(points[-1]):points.append(tuple(world));self._render_authored_path();self.authored_path_changed.emit(False,False)
                event.accept();return
        if self._radius_operation is not None:
            if event.button()==Qt.MouseButton.RightButton:self.cancel_corner_radius();event.accept();return
            if event.button()==Qt.MouseButton.LeftButton:self.confirm_corner_radius();event.accept();return
        if self._clip_operation is not None:
            if event.button()==Qt.MouseButton.RightButton:self.cancel_clip();event.accept();return
            if event.button()==Qt.MouseButton.LeftButton and self._clip_operation.state in {ModalToolState.WAITING_POINT_A,ModalToolState.WAITING_POINT_B}:
                point=self.mapToScene(event.position().toPoint())
                try:self._clip_operation.add_point((point.x(),point.y()),self.project);self._render_clip_preview();self.interaction_status.emit(f"{'SPLIT' if self._clip_operation.split else 'CLIP'} · {self._clip_operation.state.value}"+(f" · {self._clip_operation.keep.replace('_',' ')}" if self._clip_operation.state is ModalToolState.PREVIEW else ""))
                except ValueError as error:self.interaction_status.emit(str(error));self.cancel_clip()
                event.accept();return
        if event.button()==Qt.MouseButton.RightButton and (self._profile_extrude is not None or self._keyboard_transform is not None or self._handle_drag is not None or self._object_drag is not None):self._cancel_modal_transform();event.accept();return
        if event.button()==Qt.MouseButton.LeftButton and self._profile_extrude is not None:
            try:self.confirm_profile_extrude()
            except ValueError as error:self.interaction_status.emit(f"Extrusion blocked · {error}")
            event.accept();return
        if event.button()==Qt.MouseButton.LeftButton and isinstance(self._keyboard_transform,dict) and self._keyboard_transform["operation"]!="MOVE":
            state=self._keyboard_transform;self._keyboard_transform=None;self._preview_selected_transform(QTransform())
            try:self._commit_visual_transform(state["operation"],state["values"]);self.interaction_status.emit(f"{state['operation']} · {state['axis'] or 'UNIFORM'} · committed · one Undo step")
            except ValueError as error:self.interaction_status.emit(f"Physical transform blocked · {error}")
            self._refresh_transform_handles();event.accept();return
        if self._context_menu is not None and event.button()==Qt.MouseButton.RightButton:self._context_menu.close();self._context_menu=None;event.accept();return
        if self._context_menu is not None and event.button()==Qt.MouseButton.LeftButton and not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):self._context_menu.close();self._context_menu=None
        self.setFocus();item=self.itemAt(event.position().toPoint());handle=item.data(20) if item else None;shift=bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if event.button()==Qt.MouseButton.LeftButton and self._svg_candidate is not None and self.view_mode is SpatialView.TOP and item in self._candidate_items:
            self._candidate_drag=(self._technical_world_point(self.mapToScene(event.position().toPoint())),self._svg_candidate.offset);self.interaction_status.emit("SVG Candidate placement ghost · release keeps provisional position · Enter accepts · Esc cancels");event.accept();return
        if event.button()==Qt.MouseButton.LeftButton and self.edit_mode in {BrushEditMode.FACE,BrushEditMode.EDGE,BrushEditMode.VERTEX}:
            component=self._pick_component(event.position().toPoint())
            if component:
                self.selection.select_component(component,toggle=shift and self.edit_mode is BrushEditMode.FACE)
                if isinstance(self._keyboard_transform,dict) and self._keyboard_transform["operation"]=="MOVE":self._active_gesture_id=self._new_gesture_id("brush-component-drag");self._object_drag=(event.position(),component.brush_id)
                event.accept();return
            if self.view_mode is not SpatialView.FREE:self.selection.clear()
            self.interaction_status.emit("COMPONENT_PICK_FAILED · selection preserved in Free View" if self.view_mode is SpatialView.FREE else "COMPONENT_PICK_FAILED");event.accept();return
        if event.button()==Qt.MouseButton.LeftButton and self.authoring_tool=="BRUSH" and self.view_mode is SpatialView.TOP:
            point=self.mapToScene(event.position().toPoint());world=self._technical_world_point(point);self._create_grid_step=float(self.grid.value);self._create_grid_snap=self._grid_snap_active();coords=tuple(self.grid.quantize(value,self._create_grid_step) for value in world[:2]) if self._create_grid_snap else world[:2];scene_coords=_project(((coords[0],coords[1],0.0),),self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom)[0];self.draw_state.begin(coords,"XY");self._create_drag=QPointF(*scene_coords);ghost=QGraphicsRectItem();ghost.setPen(QPen(QColor("#80cbc4"),2,Qt.PenStyle.DashLine));ghost.setBrush(QBrush(QColor(38,166,154,50)));ghost.setZValue(2000);label=QGraphicsSimpleTextItem();label.setBrush(QBrush(QColor("#e0f2f1")));label.setZValue(2001);self.scene_model.addItem(ghost);self.scene_model.addItem(label);self._ghost_items=[ghost,label];event.accept();return
        if event.button()==Qt.MouseButton.LeftButton and self.authoring_tool.startswith("TECHNICAL:"):
            point=self.mapToScene(event.position().toPoint());world=self._technical_world_point(point);step=self.grid.value if self._grid_snap_active() else None
            if step:world=tuple(round(value/step)*step for value in world)
            self.technical_place_requested.emit(self.authoring_tool.split(":",1)[1],world);self.authoring_tool="SELECT";self.setDragMode(QGraphicsView.DragMode.RubberBandDrag);event.accept();return
        if event.button()==Qt.MouseButton.LeftButton and handle and shift:
            target=item.data(21)
            if target:self.selection.select(target,toggle=True)
            event.accept();return
        if event.button()==Qt.MouseButton.LeftButton and handle and not shift:
            self._handle_drag={"kind":handle,"start":self.mapToScene(event.position().toPoint()),"rect":QRectF(self._handle_rect)};event.accept();return
        key=1 if self.edit_mode is BrushEditMode.OBJECT else 0
        if handle or shift or not (item and item.data(key)):
            scene_point=self.mapToScene(event.position().toPoint());candidates=[candidate for candidate in self.items(event.position().toPoint()) if candidate.data(0)];item=min(candidates,key=lambda candidate:(candidate.sceneBoundingRect().center()-scene_point).manhattanLength()) if candidates else item
        object_id=item.data(key) if item and item.data(key) else None
        if event.button()==Qt.MouseButton.LeftButton and object_id:
            self.selection.select(object_id,toggle=shift)
            if item.data(30)=="BRUSH_AUTHORED_PATH":self.interaction_status.emit("Authored path selected · physical Brush commands are not applied to source geometry")
            elif not shift and self.view_mode is not SpatialView.FREE:self._active_gesture_id=self._new_gesture_id("brush-object-drag");self._object_drag=(event.position(),object_id)
            event.accept();return
        if event.button()==Qt.MouseButton.LeftButton and not object_id and not shift and self.view_mode is not SpatialView.FREE:self.selection.clear()
        if event.button()==Qt.MouseButton.MiddleButton and self.view_mode is SpatialView.PERSPECTIVE:self._look=(event.position(),event.modifiers());event.accept();return
        if event.button()==Qt.MouseButton.MiddleButton and self.view_mode is not SpatialView.FREE:self._pan=event.position();self.setCursor(Qt.CursorShape.ClosedHandCursor);event.accept();return
        if event.button()==Qt.MouseButton.MiddleButton and self.view_mode is SpatialView.FREE:self._look=(event.position(),event.modifiers());event.accept();return
        super().mousePressEvent(event)
    def mouseDoubleClickEvent(self,event):
        if self._authored_path is not None and event.button()==Qt.MouseButton.LeftButton:self.finish_authored_path();event.accept();return
        if event.button()==Qt.MouseButton.LeftButton:
            key=1 if self.edit_mode is BrushEditMode.OBJECT else 0;candidates=tuple(dict.fromkeys(item.data(key) for item in self.items(event.position().toPoint()) if item.data(key)))
            if candidates:
                self._pick_index=(self._pick_index+1)%len(candidates) if candidates==self._pick_signature else 0;self._pick_signature=candidates;self.selection.select(candidates[self._pick_index],toggle=bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier));event.accept();return
        super().mouseDoubleClickEvent(event)
    def mouseMoveEvent(self,event):
        if self._keyboard_transform is not None and self._keyboard_transform["operation"]=="TECHNICAL_ROTATE":
            state=self._keyboard_transform;amount=event.position().x()-state["start_x"]
            amount=TransformService.constrained_rotation(amount,bool(event.modifiers()&Qt.KeyboardModifier.ShiftModifier))
            state["amount"]=amount;state["values"]=(amount,"Z");self._preview_technical_rotation(amount)
            self.interaction_status.emit(f"ROTATE · Z · {amount:+g}° · Enter/LMB confirms · Esc/RMB cancels");event.accept();return
        if self._authored_path is not None:
            hover=None if self._authored_path["provisional"] else self._authored_world_point(self.mapToScene(event.position().toPoint()))
            if not self._authored_path["provisional"]:self._render_authored_path(hover)
            event.accept();return
        if self._candidate_drag is not None:
            start,origin=self._candidate_drag;current=self._technical_world_point(self.mapToScene(event.position().toPoint()));self._svg_candidate.offset=(origin[0]+current[0]-start[0],origin[1]+current[1]-start[1]);self.candidate_moved.emit(*self._svg_candidate.offset);self.regenerate();self.interaction_status.emit(f"SVG Candidate · X {self._svg_candidate.offset[0]:+g}u · Y {self._svg_candidate.offset[1]:+g}u · provisional");event.accept();return
        if self._radius_operation is not None:
            state=self._radius_operation;self._update_corner_radius(max(.01,state["initial"]+(event.position().x()-state["start_x"])/max(self.free_zoom,.01)));event.accept();return
        if self._profile_extrude is not None:
            state=self._profile_extrude;delta=event.position().y()-state["start_screen"].y();step=self.grid.value if self._grid_snap_active() else 1.0;amount=round((-delta/max(abs(self.transform().m11()),1e-9))/step)*step
            if event.modifiers()&Qt.KeyboardModifier.ShiftModifier:amount=round(amount/step)*step
            if amount:state["amount"]=float(amount)
            self.interaction_status.emit(f"EXTRUDE · {state['axis']} · {state['amount']:+g}u"+(" · STRAIGHT" if event.modifiers()&Qt.KeyboardModifier.ShiftModifier else ""));event.accept();return
        if self._create_drag is not None:
            current=self.mapToScene(event.position().toPoint());world=self._technical_world_point(current);coords=tuple(self.grid.quantize(value,self._create_grid_step) for value in world[:2]) if self._create_grid_snap else world[:2];self.draw_state.update(coords);scene_coords=_project(((coords[0],coords[1],0.0),),self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom)[0];g=self._create_grid_step or self.grid.value;rect=QRectF(self._create_drag,QPointF(*scene_coords)).normalized();self._ghost_items[0].setRect(rect);self._ghost_items[1].setPos(rect.topLeft());self._ghost_items[1].setText(f"{abs(coords[0]-self.draw_state.start[0]):g} × {abs(coords[1]-self.draw_state.start[1]):g} u · Z {self.creation_base_z:g} → {self.creation_base_z+self.creation_height:g} · Grid {g:g}");self.interaction_status.emit("Ghost Brush preview · XY working plane");event.accept();return
        if self._pan is not None:
            old=self._pan;self._pan=event.position();old_scene=self.mapToScene(old.toPoint());new_scene=self.mapToScene(event.position().toPoint());center=self.mapToScene(self.viewport().rect().center());self.centerOn(center+(old_scene-new_scene));event.accept();return
        if self._look is not None:
            old,modifiers=self._look;delta=event.position()-old;self._look=(event.position(),modifiers)
            if self.view_mode is SpatialView.PERSPECTIVE and modifiers&Qt.KeyboardModifier.ShiftModifier:self.navigation.pan_perspective(-delta.x()*.8,delta.y()*.8)
            elif self.view_mode is SpatialView.PERSPECTIVE:self.navigation.orbit_perspective(delta.x()*.35,-delta.y()*.35)
            else:self.navigation.look(delta.x()*.35,-delta.y()*.35)
            self.regenerate();event.accept();return
        if self._handle_drag is not None:
            current=self.mapToScene(event.position().toPoint());kind=self._handle_drag["kind"];rect=QRectF(self._handle_drag["rect"])
            if kind=="rotate":
                center=rect.center();a=degrees(atan2(self._handle_drag["start"].y()-center.y(),self._handle_drag["start"].x()-center.x()));b=degrees(atan2(current.y()-center.y(),current.x()-center.x()));raw=b-a;angle=TransformService.constrained_rotation(raw,bool(event.modifiers()&Qt.KeyboardModifier.ShiftModifier));self._handle_drag["angle"]=angle;self._preview_selected_transform(QTransform().translate(center.x(),center.y()).rotate(angle).translate(-center.x(),-center.y()))
            else:
                normalized,pivot=_resize_rect(self._handle_drag["rect"],kind,current,event.modifiers());sx=normalized.width()/self._handle_drag["rect"].width() if self._handle_drag["rect"].width() else 1;sy=normalized.height()/self._handle_drag["rect"].height() if self._handle_drag["rect"].height() else 1;self._handle_drag["preview"]=(normalized,pivot,sx,sy);self._preview_selected_transform(QTransform().translate(pivot.x(),pivot.y()).scale(sx,sy).translate(-pivot.x(),-pivot.y()));self._refresh_transform_handles(normalized)
            self.interaction_status.emit("Physical transform preview · Shift proportional · Alt from center · Esc cancels");event.accept();return
        if self._object_drag is not None:
            start,_object_id=self._object_drag;start_scene=self.mapToScene(start.toPoint());current_scene=self.mapToScene(event.position().toPoint());delta=current_scene-start_scene;axis=self._keyboard_transform.get("axis") if isinstance(self._keyboard_transform,dict) else None
            if not axis and event.modifiers()&Qt.KeyboardModifier.ShiftModifier:axis=_dominant_axis(_world_delta(self.view_mode,delta.x(),delta.y()))
            if axis:
                world=_constrained_world_delta(self.view_mode,delta.x(),delta.y(),axis);delta=QPointF(*_screen_delta(self.view_mode,world))
            for item in self.scene_model.selectedItems():item.setPos(delta)
            raw_screen=event.position()-start;raw_world=_world_delta(self.view_mode,current_scene.x()-start_scene.x(),current_scene.y()-start_scene.y());preview_world=_world_delta(self.view_mode,delta.x(),delta.y());self.last_move_observation={"phase":"PREVIEW","mouse_screen":(event.position().x(),event.position().y()),"mouse_world":(current_scene.x(),current_scene.y()),"mouse_local":(current_scene.x()-start_scene.x(),current_scene.y()-start_scene.y()),"drag_start_mouse_screen":(start.x(),start.y()),"drag_start_mouse_world":(start_scene.x(),start_scene.y()),"drag_grab_offset":None,"authored_vertices_edges":self._movement_features(),"raw_screen_translation":(raw_screen.x(),raw_screen.y()),"raw_translation":raw_world,"generated_snap_candidates":(),"winning_candidate":None,"grid_candidate_source":None,"applied_translation":preview_world,"preview_geometry":self._movement_snapshot(preview_world),"final_committed_geometry":None,"post_snap_correction":(preview_world[0]-raw_world[0],preview_world[1]-raw_world[1],preview_world[2]-raw_world[2]),"viewport_size":(self.viewport().width(),self.viewport().height())}
            self.interaction_status.emit(f"MOVE · {axis or 'FREE'} · {preview_world[0]:+g}, {preview_world[1]:+g}, {preview_world[2]:+g}u");event.accept();return
        super().mouseMoveEvent(event)
    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self._candidate_drag is not None:self._candidate_drag=None;self.interaction_status.emit("SVG Candidate placed provisionally · Physical World unchanged · Enter accepts · Esc cancels");event.accept();return
        if event.button()==Qt.MouseButton.LeftButton and self._create_drag is not None:
            start=tuple(self.draw_state.start);end=tuple(self.draw_state.current);self._create_drag=None
            for item in self._ghost_items:
                if shiboken6.isValid(item):self.scene_model.removeItem(item)
            self._ghost_items=[]
            try:
                spacing=self._create_grid_step or self.grid.value;proposal=BrushAuthoringService().create(start,end,self.creation_base_z,self.creation_height,spacing,snap=False)
                if not proposal.can_commit:raise ValueError(proposal.diagnostics[0].code if proposal.diagnostics else "DRAW_BRUSH_INVALID")
                if self.creation_construction=="HOLLOW":proposal=PhysicalCSGService().shell(proposal.brushes[0],self.creation_thickness)
                if not proposal.can_commit:raise ValueError(proposal.diagnostics[0].code if proposal.diagnostics else "DRAW_BRUSH_INVALID")
                self.draw_state.make_provisional(end);self._draw_proposal=proposal;self.authoring_tool="SELECT";self.setDragMode(QGraphicsView.DragMode.RubberBandDrag);self.draw_candidate_changed.emit(True);self.regenerate();self.interaction_status.emit(f"Draw Brush provisional · {self.creation_construction.title()} · Enter accepts · Esc cancels")
            except ValueError as error:self.draw_state.clear();self.interaction_status.emit(f"Brush creation cancelled · {error}")
            event.accept();return
        if event.button()==Qt.MouseButton.MiddleButton and self._pan is not None:self._pan=None;self.unsetCursor();event.accept();return
        if event.button()==Qt.MouseButton.MiddleButton and self._look is not None:self._look=None;event.accept();return
        if event.button()==Qt.MouseButton.LeftButton and self._handle_drag is not None:
            drag=self._handle_drag;self._handle_drag=None;current=self.mapToScene(event.position().toPoint());old=drag["rect"];self._preview_selected_transform(QTransform())
            try:
                if drag["kind"]=="rotate":
                    center=old.center();a=degrees(atan2(drag["start"].y()-center.y(),drag["start"].x()-center.x()));b=degrees(atan2(current.y()-center.y(),current.x()-center.x()));angle=drag.get("angle",b-a)
                    if angle:self._commit_visual_transform("ROTATE",(angle,))
                else:
                    new,pivot,sx,sy=drag.get("preview",(*_resize_rect(old,drag["kind"],current,event.modifiers()),None,None));sx=new.width()/old.width() if sx is None and old.width() else sx or 1;sy=new.height()/old.height() if sy is None and old.height() else sy or 1;world_pivot=self._world_scale_pivot(pivot);self._commit_visual_transform("SCALE",(*_world_scale(self.view_mode,sx,sy),world_pivot))
                self.interaction_status.emit("Physical transform committed · one Undo step")
            except ValueError as error:self.interaction_status.emit(f"Physical transform blocked · {error}")
            self._refresh_transform_handles();event.accept();return
        if event.button()==Qt.MouseButton.LeftButton and self._object_drag is not None:
            start,_object_id=self._object_drag;screen=event.position()-start;start_scene=self.mapToScene(start.toPoint());current_scene=self.mapToScene(event.position().toPoint());raw_planar=(current_scene.x()-start_scene.x(),current_scene.y()-start_scene.y());active=self._grid_snap_active();step=self.grid.value;dx=self.grid.quantize(raw_planar[0],step) if active else raw_planar[0];dy=self.grid.quantize(raw_planar[1],step) if active else raw_planar[1];axis=self._keyboard_transform.get("axis") if isinstance(self._keyboard_transform,dict) else None;raw_delta=_world_delta(self.view_mode,dx,dy);axis=axis or (_dominant_axis(raw_delta) if event.modifiers()&Qt.KeyboardModifier.ShiftModifier else None);delta=_constrained_world_delta(self.view_mode,dx,dy,axis) if axis else raw_delta;self._object_drag=None
            for item in self.items_by_id.values():item.setPos(0,0)
            if delta!=(0,0,0) and self.document is not None:
                try:
                    ids=tuple(self.selection.selected_ids);groups={obj.id for obj in self.project.physical_world.objects};technical={item.get("id"):item for item in self.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",())}
                    semantic_ids={obj.id for obj in self.project.semantic_world.objects}
                    component=self.selection.selected_component
                    if component is not None and len(ids)==1 and ids[0]==component.brush_id:
                        if component.component_type=="FACE":
                            obj,index=PhysicalEditingService().find(self.project,component.brush_id);plane=obj.brushes[index].planes[component.topology_index];length=(plane.a*plane.a+plane.b*plane.b+plane.c*plane.c)**.5;distance=(plane.a*delta[0]+plane.b*delta[1]+plane.c*delta[2])/length;command=MovePhysicalFaceCommand(self.project,component.brush_id,component.topology_index,distance,self.document.notify_content_changed)
                        elif component.component_type=="EDGE":command=MovePhysicalEdgeCommand(self.project,component.brush_id,component.topology_index,delta,self.document.notify_content_changed)
                        else:command=MovePhysicalVertexCommand(self.project,component.brush_id,component.topology_index,delta,self.document.notify_content_changed)
                        self.document.push(command);self.selection.clear_component();self.interaction_status.emit(f"{component.component_type.title()} move committed · one Undo step")
                    elif ids and all(value in semantic_ids for value in ids):
                        self.document.begin_macro(f"Move {len(ids)} Profiles") if len(ids)>1 else None
                        try:
                            for object_id in ids:self.document.push(MoveVectorObjectCommand(self.project,object_id,delta[0],delta[1],self.document.notify_content_changed,self._active_gesture_id))
                        finally:
                            if len(ids)>1:self.document.end_macro()
                        self.interaction_status.emit("Semantic profile move committed")
                    elif len(ids)==1 and ids[0] in technical:
                        entity=technical[ids[0]];origin=entity["origin"];target=tuple(origin[i]+delta[i] for i in range(3));command=MoveVisportalTechnicalCommand(self.project,ids[0],target,self.document.notify_content_changed) if entity.get("kind")=="VISPORTAL" else TransformTechnicalEntityCommand(self.project,ids[0],target,self.document.notify_content_changed)
                        self.document.push(command);self.interaction_status.emit("Physical move committed")
                    else:
                        command=TransformPhysicalGroupsCommand(self.project,ids,"MOVE",delta,self.document.notify_content_changed) if ids and all(value in groups for value in ids) else TransformPhysicalBrushesCommand(self.project,ids,"MOVE",delta,self.document.notify_content_changed);self.document.push(command);self.interaction_status.emit("Physical move committed")
                except ValueError as error:self.interaction_status.emit(f"Physical move blocked · {error}")
            raw_unquantized=_world_delta(self.view_mode,*raw_planar);self.last_move_observation={**self.last_move_observation,"phase":"COMMITTED","raw_translation":raw_unquantized,"grid_candidate_source":{"spacing":step,"screen_translation":(screen.x(),screen.y()),"raw_planar":raw_planar,"quantized_planar":(dx,dy)} if self._grid_snap_active() else None,"applied_translation":delta,"final_committed_geometry":self._movement_snapshot(),"post_snap_correction":(delta[0]-raw_unquantized[0],delta[1]-raw_unquantized[1],delta[2]-raw_unquantized[2])}
            self._keyboard_transform=None;self._active_gesture_id=None;event.accept();return
        super().mouseReleaseEvent(event)
    def _preview_selected_transform(self,transform):
        selected=set(self.selection.selected_ids)
        for item in self.items_by_id.values():
            if item.data(0) in selected or item.data(1) in selected:item.setTransform(transform)
    def _grid_snap_active(self):
        return self.snap is None or SnapMode.GRID in self.snap.enabled
    def _movement_features(self):
        values=[];selected=set(self.selection.selected_ids);service=PlaneSolidService()
        for obj in self.project.physical_world.objects if self.project else ():
            for index,brush in enumerate(obj.brushes):
                brush_id=(obj.properties.get("brush_ids") or ())[index] if index<len(obj.properties.get("brush_ids") or ()) else f"{obj.id}:{index}"
                if obj.id not in selected and brush_id not in selected:continue
                report=service.analyze(brush);metrics=report.metrics
                if metrics:values.append({"object_id":obj.id,"brush_id":brush_id,"vertices":metrics.vertices,"edges":metrics.edges})
        return tuple(values)
    def _movement_snapshot(self,delta=(0.0,0.0,0.0)):
        dx,dy,dz=delta;result={};selected=set(self.selection.selected_ids);service=PlaneSolidService()
        for obj in self.project.physical_world.objects if self.project else ():
            brushes=[]
            for index,brush in enumerate(obj.brushes):
                brush_id=(obj.properties.get("brush_ids") or ())[index] if index<len(obj.properties.get("brush_ids") or ()) else f"{obj.id}:{index}"
                if obj.id not in selected and brush_id not in selected:continue
                metrics=service.analyze(brush).metrics
                if metrics:brushes.append(tuple(value+(dx if axis in (0,3) else dy if axis in (1,4) else dz) for axis,value in enumerate(metrics.bounds)))
            if brushes:result[obj.id]=tuple(brushes)
        return result
    def _preview_technical_rotation(self,amount):
        entity=next((item for item in self.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()) if item.get("id")==self.selection.primary_id),None)
        if not entity or entity.get("kind")!="PLAYER_SPAWN":return
        ox,oy,oz=entity["origin"];yaw=radians(float(entity.get("angle",0))+amount)
        start,end=_project(((ox,oy,oz),(ox+cos(yaw)*28,oy+sin(yaw)*28,oz+36)),self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom)
        for item in self.scene_model.items():
            if item.data(42)==entity["id"]:item.setLine(*start,*end)
    def _commit_visual_transform(self,operation,values):
        if self.document is None:return
        ids=tuple(self.selection.selected_ids);semantic_ids={obj.id for obj in self.project.semantic_world.objects}
        technical_ids={item.get("id") for item in self.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",())}
        if len(ids)==1 and ids[0] in technical_ids:
            if operation not in {"ROTATE","TECHNICAL_ROTATE"}:raise ValueError("TECHNICAL_OPERATION_NOT_SUPPORTED")
            if len(values)>1 and values[1]!="Z":raise ValueError("TECHNICAL_ROTATION_REQUIRES_Z")
            from dmd.gui.commands import RotateTechnicalEntityCommand
            if not values[0]:return
            self.document.push(RotateTechnicalEntityCommand(self.project,ids[0],values[0],self.document.notify_content_changed))
            return
        if ids and all(value in semantic_ids for value in ids):
            all_points=[point for value in ids for point in self.project.semantic_world.get(value).footprint];pivot=values[3] if operation=="SCALE" and len(values)>3 else ((min(x for x,_ in all_points)+max(x for x,_ in all_points))/2,(min(y for _,y in all_points)+max(y for _,y in all_points))/2);service=TransformService();self.document.begin_macro(f"{operation.title()} {len(ids)} Profiles") if len(ids)>1 else None
            try:
                for object_id in ids:
                    source=self.project.semantic_world.get(object_id).footprint;points=service.rotated_footprint(source,values[0],pivot[:2]) if operation=="ROTATE" else service.scaled_footprint(source,values[0],values[1],pivot[:2]) if operation=="SCALE" else source;self.document.push(ReplaceFootprintCommand(self.project,object_id,points,operation,self.document.notify_content_changed,"brush-profile-transform"))
            finally:
                if len(ids)>1:self.document.end_macro()
            return
        groups={obj.id for obj in self.project.physical_world.objects};command=TransformPhysicalGroupsCommand(self.project,ids,operation,values,self.document.notify_content_changed) if ids and all(value in groups for value in ids) else TransformPhysicalBrushesCommand(self.project,ids,operation,values,self.document.notify_content_changed);self.document.push(command)
    def begin_profile_extrude(self,amount=128):
        ids=tuple(self.selection.selected_ids);semantic_ids={obj.id for obj in self.project.semantic_world.objects}
        start=self.mapFromGlobal(self.cursor().pos())
        if len(ids)==1 and ids[0] in semantic_ids:self._profile_extrude={"kind":"PROFILE","semantic_id":ids[0],"amount":float(amount),"axis":"Z","start_screen":start};self.interaction_status.emit(f"EXTRUDE · Z · {amount:+g}u · Enter/LMB confirm · Esc/RMB cancel");return self._profile_extrude
        if len(ids)==1 and self.edit_mode is BrushEditMode.FACE and self.selected_component and self.selected_component[0]==ids[0]:self._profile_extrude={"kind":"FACE","physical_id":ids[0],"face_index":self.selected_component[1],"amount":float(amount),"axis":"NORMAL","start_screen":start};self.interaction_status.emit(f"EXTRUDE · FACE NORMAL · {amount:+g}u · Enter/LMB confirm · Esc/RMB cancel");return self._profile_extrude
        raise ValueError("EXTRUDE_NOT_AVAILABLE")
    def begin_clip(self,split=False):
        if self.view_mode is SpatialView.FREE:raise ValueError("CLIP_REQUIRES_ORTHOGRAPHIC_VIEW")
        ids=tuple(self.selection.selected_ids);service=PhysicalEditingService()
        if len(ids)!=1:raise ValueError("CLIP_NO_SELECTION")
        service.find(self.project,ids[0]);self._clip_operation=ClipOperation(ids[0],self.view_mode.value,bool(split));self._clear_clip_preview();self.interaction_status.emit(f"{'SPLIT' if split else 'CLIP'} · PLACE POINT A · Esc/RMB cancel");return self._clip_operation
    def set_clip_keep(self,keep):
        if self._clip_operation is None or self._clip_operation.split:raise ValueError("CLIP_NOT_ACTIVE")
        self._clip_operation.keep=str(keep);self._render_clip_preview();self.interaction_status.emit(f"CLIP · {self._clip_operation.keep.replace('_',' ')}")
    def confirm_clip(self):
        operation=self._clip_operation
        if operation is None or operation.state is not ModalToolState.PREVIEW:raise ValueError("CLIP_PLANE_INCOMPLETE")
        proposal=operation.proposal(self.project)
        if not proposal.can_commit:raise ValueError(proposal.diagnostics[0].code if proposal.diagnostics else "BRUSH_SAFETY_REJECTED")
        command=SplitClipPlaneCommand(self.project,operation.brush_id,operation.plane,self.document.notify_content_changed) if operation.split else ClipPlaneBrushCommand(self.project,operation.brush_id,operation.plane,operation.keep,self.document.notify_content_changed);self.document.push(command);operation.state=ModalToolState.CONFIRMED;self._clip_operation=None;self._clear_clip_preview();self.selection.clear_component();self.selection.select(command.created.id);self.interaction_status.emit(f"{command.text()} · committed · one Undo step");return command
    def cancel_clip(self):
        if self._clip_operation:self._clip_operation.cancel()
        self._clip_operation=None;self._clear_clip_preview();self.interaction_status.emit("Clip/Split cancelled · Physical World unchanged")
    def _clear_clip_preview(self):
        for item in self._clip_items:
            if shiboken6.isValid(item):self.scene_model.removeItem(item)
        self._clip_items=[]
    def _render_clip_preview(self):
        self._clear_clip_preview();operation=self._clip_operation
        if operation is None:return
        if operation.points:
            point=operation.points[0];marker=QGraphicsEllipseItem(-5,-5,10,10);marker.setPos(QPointF(*point));marker.setBrush(QBrush(QColor("#ffee58")));marker.setZValue(1800);self.scene_model.addItem(marker);self._clip_items.append(marker)
        if len(operation.points)==2:
            a,b=operation.points;line=QGraphicsLineItem(a[0],a[1],b[0],b[1]);line.setPen(QPen(QColor("#ffee58"),3,Qt.PenStyle.DashLine));line.setZValue(1800);self.scene_model.addItem(line);self._clip_items.append(line)
            for proposal,color in ((operation.front,QColor(0,200,255,75)),(operation.back,QColor(255,80,120,75))):
                if not proposal or not proposal.can_commit:continue
                for brush in proposal.brushes:
                    metrics=PlaneSolidService().analyze(brush).metrics
                    if not metrics:continue
                    hull=_hull(_project(metrics.vertices,self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom));item=QGraphicsPolygonItem(QPolygonF([QPointF(*point) for point in hull]));item.setBrush(QBrush(color));item.setPen(QPen(color.lighter(),2));item.setAcceptedMouseButtons(Qt.MouseButton.NoButton);item.setZValue(1700);self.scene_model.addItem(item);self._clip_items.append(item)
    def confirm_profile_extrude(self,amount=None):
        if not self._profile_extrude:raise ValueError("EXTRUDE_NOT_AVAILABLE")
        if amount is not None:self._profile_extrude["amount"]=float(amount)
        state=self._profile_extrude;command=ExtrudeSemanticProfileCommand(self.project,state["semantic_id"],state["amount"],self.document.notify_content_changed,axis=state["axis"]) if state["kind"]=="PROFILE" else ExtrudeFaceCommand(self.project,state["physical_id"],state["face_index"],state["amount"],self.document.notify_content_changed,axis=None if state["axis"]=="NORMAL" else state["axis"]);self.document.push(command);self._profile_extrude=None
        if state["kind"]=="PROFILE":self.selection.select(command.created.id)
        self.interaction_status.emit("Extrusion committed · one Undo step");return command
    def begin_corner_radius(self,radius=16,segments=4):
        from dmd.project.corner_radius import BrushCornerRadiusService
        component=self.selection.selected_component
        if self.edit_mode is not BrushEditMode.EDGE or component is None or component.component_type!="EDGE":raise ValueError("CORNER_RADIUS_REQUIRES_EDGE_SELECTION")
        obj,index=PhysicalEditingService().find(self.project,component.brush_id);proposal=BrushCornerRadiusService().propose(obj.brushes[index],component.topology_index,radius,segments)
        if not proposal.can_commit:raise ValueError(proposal.diagnostics[0].code)
        self._radius_operation={"component":component,"radius":float(radius),"initial":float(radius),"segments":int(segments),"proposal":proposal,"start_x":self.mapFromGlobal(self.cursor().pos()).x()};self._render_corner_radius();return proposal
    def _update_corner_radius(self,radius):
        from dmd.project.corner_radius import BrushCornerRadiusService
        state=self._radius_operation;obj,index=PhysicalEditingService().find(self.project,state["component"].brush_id);proposal=BrushCornerRadiusService().propose(obj.brushes[index],state["component"].topology_index,radius,state["segments"])
        if not proposal.can_commit:self.interaction_status.emit(proposal.diagnostics[0].code);return
        state["radius"]=radius;state["proposal"]=proposal;self._render_corner_radius()
    def _render_corner_radius(self):
        for item in self._radius_items:
            if shiboken6.isValid(item):self.scene_model.removeItem(item)
        self._radius_items=[];state=self._radius_operation
        for brush in state["proposal"].brushes:
            metrics=PlaneSolidService().analyze(brush).metrics
            if not metrics:continue
            hull=_hull(_project(metrics.vertices,self.view_mode,self.navigation.state,self.viewport().width(),self.viewport().height(),self.free_zoom));item=QGraphicsPolygonItem(QPolygonF([QPointF(*point) for point in hull]));item.setBrush(QBrush(QColor(38,166,154,55)));item.setPen(QPen(QColor("#80cbc4"),3,Qt.PenStyle.DashLine));item.setAcceptedMouseButtons(Qt.MouseButton.NoButton);item.setZValue(1750);self.scene_model.addItem(item);self._radius_items.append(item)
        self.interaction_status.emit(f"CORNER RADIUS · {state['radius']:.2f}u · {state['segments']} SEGMENTS · Enter/LMB confirms · Esc/RMB cancels")
    def confirm_corner_radius(self):
        state=self._radius_operation;command=RadiusPhysicalEdgeCommand(self.project,state["component"],state["radius"],state["segments"],self.document.notify_content_changed);self.document.push(command);self._radius_operation=None;self._radius_items=[];self.selection.clear_component();self.interaction_status.emit("Corner Radius committed · one Undo step");return command
    def cancel_corner_radius(self):
        for item in self._radius_items:
            if shiboken6.isValid(item):self.scene_model.removeItem(item)
        self._radius_operation=None;self._radius_items=[];self.interaction_status.emit("Corner Radius cancelled · Physical World unchanged")
    def _cancel_modal_transform(self):
        if self._keyboard_transform and self._keyboard_transform["operation"]=="TECHNICAL_ROTATE":self._preview_technical_rotation(0)
        self._profile_extrude=None;self._keyboard_transform=None;self._handle_drag=None;self._object_drag=None;self._active_gesture_id=None;self._preview_selected_transform(QTransform())
        for item in self.items_by_id.values():item.setPos(0,0)
        self._refresh_transform_handles();self.interaction_status.emit("Transform cancelled · Physical World unchanged")
    def _world_scale_pivot(self,point):
        reports=[];service=PhysicalEditingService();solid=PlaneSolidService()
        for value in self.selection.selected_ids:
            try:obj,index=service.find(self.project,value);reports.append(solid.analyze(obj.brushes[index]))
            except ValueError:
                obj=next((item for item in self.project.physical_world.objects if item.id==value),None)
                if obj:reports.extend(solid.analyze(brush) for brush in obj.brushes)
        vertices=[vertex for report in reports if report.metrics for vertex in report.metrics.vertices];center=tuple((min(point[i] for point in vertices)+max(point[i] for point in vertices))/2 for i in range(3))
        if self.view_mode is SpatialView.TOP:return point.x(),-point.y(),center[2]
        if self.view_mode is SpatialView.BOTTOM:return point.x(),point.y(),center[2]
        if self.view_mode is SpatialView.FRONT:return point.x(),center[1],-point.y()
        if self.view_mode is SpatialView.BACK:return -point.x(),center[1],-point.y()
        if self.view_mode is SpatialView.LEFT:return center[0],point.x(),-point.y()
        if self.view_mode is SpatialView.RIGHT:return center[0],-point.x(),-point.y()
        return center
    def contextMenuEvent(self,event):
        if self._context_menu is not None:self._context_menu.close();self._context_menu=None;event.accept();return
        menu=QMenu(None);menu.setWindowFlags(Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint);has_selection=bool(self.selection.selected_ids);copy=menu.addAction("Copy\tCtrl+C");cut=menu.addAction("Cut\tCtrl+X");paste=menu.addAction("Paste\tCtrl+V");menu.addSeparator();duplicate=menu.addAction("Duplicate\tShift+D");delete=menu.addAction("Delete Physical Selection\tDelete");copy.setEnabled(has_selection);cut.setEnabled(has_selection);duplicate.setEnabled(has_selection);delete.setEnabled(has_selection);copy.triggered.connect(self.copy_requested.emit);cut.triggered.connect(self.cut_requested.emit);paste.triggered.connect(self.paste_requested.emit);duplicate.triggered.connect(self.duplicate_requested.emit);delete.triggered.connect(self.delete_requested.emit);menu.aboutToHide.connect(lambda:self._clear_context_menu(menu));self._context_menu=menu;menu.move(event.globalPos());menu.show();event.accept()
    def _clear_context_menu(self,menu):
        if self._context_menu is menu:self._context_menu=None
    def keyPressEvent(self,event):
        if self._authored_path is not None and event.key()==Qt.Key.Key_Escape:self.cancel_authored_path();event.accept();return
        if self._authored_path is not None and event.key() in {Qt.Key.Key_Return,Qt.Key.Key_Enter}:
            if not self._authored_path["provisional"]:self.finish_authored_path()
            elif self._authored_path["closed"] and not self._authored_path["close_locked"]:self.generate_authored_path_brush()
            else:self.accept_authored_path()
            event.accept();return
        if self._draw_proposal is not None and event.key()==Qt.Key.Key_Escape:self.cancel_draw_candidate();event.accept();return
        if self._draw_proposal is not None and event.key() in {Qt.Key.Key_Return,Qt.Key.Key_Enter}:
            try:self.accept_draw_candidate()
            except ValueError as error:self.interaction_status.emit(str(error))
            event.accept();return
        if self._svg_candidate is not None and event.key()==Qt.Key.Key_Escape:self.candidate_cancel_requested.emit();event.accept();return
        if self._svg_candidate is not None and event.key() in {Qt.Key.Key_Return,Qt.Key.Key_Enter}:self.candidate_accept_requested.emit();event.accept();return
        if self._radius_operation is not None:
            if event.key()==Qt.Key.Key_Escape:self.cancel_corner_radius();event.accept();return
            if event.key() in {Qt.Key.Key_Return,Qt.Key.Key_Enter}:self.confirm_corner_radius();event.accept();return
        if event.isAutoRepeat():event.accept();return
        if self.view_mode is SpatialView.PERSPECTIVE and event.modifiers()&Qt.KeyboardModifier.AltModifier and event.key() in {Qt.Key.Key_Left,Qt.Key.Key_Right}:
            self.navigation.rotate_perspective_quarter(1 if event.key()==Qt.Key.Key_Right else -1);self.regenerate();self.interaction_status.emit("Perspective orbit · "+("right" if event.key()==Qt.Key.Key_Right else "left")+" · 90°");event.accept();return
        technical=next((item for item in self.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()) if item.get("id")==self.selection.primary_id),None) if self.project else None
        if technical and event.key()==Qt.Key.Key_S:self.interaction_status.emit("PLAYER_SPAWN_SCALE_NOT_SUPPORTED" if technical.get("kind")=="PLAYER_SPAWN" else "TECHNICAL_OPERATION_NOT_SUPPORTED");event.accept();return
        if self._clip_operation is not None:
            if event.key()==Qt.Key.Key_Escape:self.cancel_clip();event.accept();return
            if event.key() in {Qt.Key.Key_Return,Qt.Key.Key_Enter}:
                try:self.confirm_clip()
                except ValueError as error:self.interaction_status.emit(f"Clip/Split blocked · {error}")
                event.accept();return
            keep_keys={Qt.Key.Key_F:"KEEP_FRONT",Qt.Key.Key_B:"KEEP_BACK",Qt.Key.Key_O:"KEEP_BOTH"}
            if event.key() in keep_keys and not self._clip_operation.split:
                try:self.set_clip_keep(keep_keys[event.key()])
                except ValueError as error:self.interaction_status.emit(str(error))
                event.accept();return
        axes={Qt.Key.Key_X:"X",Qt.Key.Key_Y:"Y",Qt.Key.Key_Z:"Z"}
        if self._profile_extrude is not None and event.key() in axes:
            self._profile_extrude["axis"]=axes[event.key()];self.interaction_status.emit(f"EXTRUDE · {self._profile_extrude['axis']} · {self._profile_extrude['amount']:+g}u");event.accept();return
        if self._profile_extrude is not None and event.key()==Qt.Key.Key_Escape:self._cancel_modal_transform();event.accept();return
        if self._profile_extrude is not None and event.key() in {Qt.Key.Key_Return,Qt.Key.Key_Enter}:self.confirm_profile_extrude();event.accept();return
        if self._keyboard_transform is not None and event.key() in axes:
            axis=axes[event.key()];operation=self._keyboard_transform["operation"]
            if operation=="TECHNICAL_ROTATE":
                if axis!="Z":self.interaction_status.emit("TECHNICAL_OPERATION_NOT_SUPPORTED");event.accept();return
                self._keyboard_transform["axis"]="Z";self.interaction_status.emit("ROTATE · Z · +15° · Enter confirms · Esc cancels");event.accept();return
            semantic_ids={obj.id for obj in self.project.semantic_world.objects};profiles=bool(self.selection.selected_ids and all(value in semantic_ids for value in self.selection.selected_ids))
            if profiles and ((operation=="ROTATE" and axis!="Z") or (operation in {"MOVE","SCALE"} and axis=="Z")):self.interaction_status.emit(f"Semantic profile remains planar · {operation} {axis} unavailable");event.accept();return
            self._keyboard_transform["axis"]=axis
            if operation=="ROTATE":self._keyboard_transform["values"]=(self._keyboard_transform["amount"],axis)
            elif operation=="SCALE":self._keyboard_transform["values"]=tuple(1.1 if value==axis else 1.0 for value in "XYZ")
            self.interaction_status.emit(f"{operation} · {axis} · {self._keyboard_transform['amount']:+g}{'°' if operation=='ROTATE' else 'u'}");event.accept();return
        if self._keyboard_transform is not None and event.key()==Qt.Key.Key_Escape:self._cancel_modal_transform();event.accept();return
        if self._keyboard_transform is not None and event.key() in {Qt.Key.Key_Return,Qt.Key.Key_Enter}:
            operation=self._keyboard_transform["operation"];values=self._keyboard_transform["values"];self._preview_selected_transform(QTransform());self._keyboard_transform=None
            if operation=="TECHNICAL_ROTATE":
                try:
                    from dmd.gui.commands import RotateTechnicalEntityCommand
                    self._commit_visual_transform(operation,values);self.interaction_status.emit("ROTATE · Z · committed · one Undo step")
                except ValueError as error:self.interaction_status.emit(str(error))
                event.accept();return
            if operation=="MOVE":self.interaction_status.emit("Move confirmed · no geometry change");event.accept();return
            try:self._commit_visual_transform(operation,values);self.interaction_status.emit("Physical transform committed · one Undo step")
            except ValueError as error:self.interaction_status.emit(f"Physical transform blocked · {error}")
            self._refresh_transform_handles();event.accept();return
        if event.key() in {Qt.Key.Key_G,Qt.Key.Key_R,Qt.Key.Key_S}:
            if not self.selection.selected_ids:self.interaction_status.emit("Transform requires a selection");event.accept();return
            if technical and event.key()==Qt.Key.Key_R:
                if technical.get("kind") not in {"PLAYER_SPAWN","LIGHT"} or technical.get("kind")=="LIGHT" and technical.get("light_type")!="PROJECTED":self.interaction_status.emit("TECHNICAL_OPERATION_NOT_SUPPORTED");event.accept();return
                self._keyboard_transform={"operation":"TECHNICAL_ROTATE","axis":"Z","amount":0.0,"values":(0.0,"Z"),"start_x":self.viewport().mapFromGlobal(self.cursor().pos()).x()};self.interaction_status.emit("ROTATE · Z · +0° · move mouse · Enter/LMB confirms · Esc/RMB cancels")
                event.accept();return
            if event.key()==Qt.Key.Key_G:self._keyboard_transform={"operation":"MOVE","axis":None,"amount":0.0,"values":None};self.interaction_status.emit("MOVE · FREE · drag selection · X/Y/Z constrain")
            else:
                operation="ROTATE" if event.key()==Qt.Key.Key_R else "SCALE";values=(15.0,"Z") if operation=="ROTATE" else (1.1,1.1,1.1);self._keyboard_transform={"operation":operation,"axis":"Z" if operation=="ROTATE" else None,"amount":15.0 if operation=="ROTATE" else .1,"values":values};rect=self._handle_rect if hasattr(self,"_handle_rect") else self.scene_model.itemsBoundingRect();center=rect.center();preview=QTransform().translate(center.x(),center.y()).rotate(15).translate(-center.x(),-center.y()) if operation=="ROTATE" else QTransform().translate(center.x(),center.y()).scale(1.1,1.1).translate(-center.x(),-center.y());self._preview_selected_transform(preview);self.interaction_status.emit(f"{operation} · {self._keyboard_transform['axis'] or 'UNIFORM'} · Enter confirms · Esc cancels")
            event.accept();return
        if event.key()==Qt.Key.Key_E:
            try:self.begin_profile_extrude()
            except ValueError as error:self.interaction_status.emit(str(error))
            event.accept();return
        if event.key()==Qt.Key.Key_Escape and self._create_drag is not None:
            self._create_drag=None
            for item in self._ghost_items:
                if shiboken6.isValid(item):self.scene_model.removeItem(item)
            self._ghost_items=[];self.interaction_status.emit("Brush creation cancelled");event.accept();return
        if event.key()==Qt.Key.Key_Escape and self.authoring_tool.startswith("TECHNICAL:"):self.authoring_tool="SELECT";self.setDragMode(QGraphicsView.DragMode.RubberBandDrag);self.interaction_status.emit("Technical placement cancelled · Project unchanged");event.accept();return
        if event.key()==Qt.Key.Key_Escape and self._handle_drag is not None:self._handle_drag=None;self._preview_selected_transform(QTransform());self._refresh_transform_handles();self.interaction_status.emit("Physical transform cancelled");event.accept();return
        if event.key()==Qt.Key.Key_Escape and (self.selection.selected_components or self.selection.selected_ids):self.selection.clear();self.interaction_status.emit("Selection cleared");event.accept();return
        if event.key() in {Qt.Key.Key_Delete,Qt.Key.Key_Backspace}:self.delete_requested.emit();event.accept();return
        arrows={Qt.Key.Key_Left:(-1,0),Qt.Key.Key_Right:(1,0),Qt.Key.Key_Up:(0,-1),Qt.Key.Key_Down:(0,1)}
        if event.key() in arrows and self.document is not None and self.selection.selected_ids and self.view_mode is not SpatialView.FREE:
            multiplier=10 if event.modifiers()&Qt.KeyboardModifier.ShiftModifier else 1;dx,dy=arrows[event.key()];delta=_world_delta(self.view_mode,dx*self.grid.value*multiplier,dy*self.grid.value*multiplier);ids=tuple(self.selection.selected_ids);groups={obj.id for obj in self.project.physical_world.objects};semantic={obj.id for obj in self.project.semantic_world.objects}
            try:
                if all(value in semantic for value in ids):
                    self.document.begin_macro(f"Nudge {len(ids)} Profiles") if len(ids)>1 else None
                    try:
                        gesture_id=self._new_gesture_id("brush-keyboard-nudge")
                        for object_id in ids:self.document.push(MoveVectorObjectCommand(self.project,object_id,delta[0],delta[1],self.document.notify_content_changed,gesture_id))
                    finally:
                        if len(ids)>1:self.document.end_macro()
                else:self.document.push(TransformPhysicalGroupsCommand(self.project,ids,"MOVE",delta,self.document.notify_content_changed) if all(value in groups for value in ids) else TransformPhysicalBrushesCommand(self.project,ids,"MOVE",delta,self.document.notify_content_changed))
                self.interaction_status.emit(f"Nudge · Δ {delta} · one Undo step")
            except ValueError as error:self.interaction_status.emit(f"Nudge blocked · {error}")
            event.accept();return
        direction=SpatialNavigationService.direction_for_key(event.key(),event.modifiers())
        if direction and self.navigation.press(direction,SpatialNavigationService.speed_multiplier(event.modifiers())):self.navigation_timer.start();self._apply_free_camera();event.accept();return
        super().keyPressEvent(event)
    def _technical_world_point(self,point):
        if self.view_mode is SpatialView.TOP:return point.x(),-point.y(),0.0
        if self.view_mode is SpatialView.BOTTOM:return point.x(),point.y(),0.0
        if self.view_mode is SpatialView.FRONT:return point.x(),0.0,-point.y()
        if self.view_mode is SpatialView.BACK:return -point.x(),0.0,-point.y()
        if self.view_mode is SpatialView.LEFT:return 0.0,point.x(),-point.y()
        if self.view_mode is SpatialView.RIGHT:return 0.0,-point.x(),-point.y()
        raise ValueError("TECHNICAL_PLACEMENT_REQUIRES_ORTHOGRAPHIC_VIEW")
    def _new_gesture_id(self,kind):
        self._gesture_sequence+=1;return f"{kind}:{self._gesture_sequence}"
    def wheelEvent(self,event):
        factor=1.2 if event.angleDelta().y()>0 else 1/1.2
        if self.view_mode is SpatialView.FREE:self.navigation.move("forward" if event.angleDelta().y()>0 else "backward",.12);self.regenerate()
        elif self.view_mode is SpatialView.PERSPECTIVE:self.navigation.dolly_perspective(.88 if event.angleDelta().y()>0 else 1.14);self.regenerate()
        else:
            before=self.mapToScene(event.position().toPoint());self.scale(factor,factor);after=self.mapToScene(event.position().toPoint());delta=after-before;self.translate(delta.x(),delta.y())
        event.accept()
    def keyReleaseEvent(self,event):
        if event.isAutoRepeat():event.accept();return
        direction=SpatialNavigationService.direction_for_key(event.key(),event.modifiers())
        if direction:self.navigation.release(direction);event.accept();return
        super().keyReleaseEvent(event)
    def focusOutEvent(self,event):self.navigation.clear_input();self.navigation_timer.stop();super().focusOutEvent(event)
    def _navigation_tick(self):
        if self.navigation.tick():self._apply_free_camera()
        if not self.navigation.held:self.navigation_timer.stop()
    def _apply_free_camera(self):
        if self.view_mode is SpatialView.FREE:self.regenerate()
    def reset_camera(self):self.navigation.reset_current();self.frame_project()
    def reset_all_views(self):self.navigation.reset_all();self.frame_project()
    def _scene_bounds(self,selection_only=False):
        if self.project is None:return None
        selected=set(self.selection.selected_ids);vertices=[];service=PhysicalEditingService();solid=PlaneSolidService()
        owners={obj.id:obj for obj in self.project.physical_world.objects}
        for ref in service.refs(self.project):
            obj,index=owners[ref.physical_object_id],ref.brush_index
            if selection_only and ref.id not in selected and obj.id not in selected:continue
            report=solid.analyze(obj.brushes[index])
            if report.metrics:vertices.extend(report.metrics.vertices)
        if not vertices:return None
        return tuple(min(point[index] for point in vertices) for index in range(3))+tuple(max(point[index] for point in vertices) for index in range(3))
    def _ensure_free_framed(self):
        if not self.navigation.free.framed and self.navigation.free.frame_bounds(self._scene_bounds()):self.regenerate()
    def frame_project(self):
        if self.view_mode is SpatialView.FREE:self.navigation.free.frame_bounds(self._scene_bounds());self.resetTransform();self.scene_model.setSceneRect(0,0,max(1,self.viewport().width()),max(1,self.viewport().height()));self.regenerate();return
        rect=self.scene_model.itemsBoundingRect()
        if rect.isValid() and not rect.isEmpty():
            framed=rect.adjusted(-32,-32,32,32);self.fitInView(framed,Qt.AspectRatioMode.KeepAspectRatio);visible=self.mapToScene(self.viewport().rect()).boundingRect();self.scene_model.setSceneRect(framed.adjusted(-visible.width(),-visible.height(),visible.width(),visible.height()))
    def frame_selection(self):
        if self.view_mode is SpatialView.FREE:
            if self.navigation.free.frame_bounds(self._scene_bounds(True)):self.regenerate()
            return
        rect=None
        for item in self.scene_model.selectedItems():rect=item.sceneBoundingRect() if rect is None else rect.united(item.sceneBoundingRect())
        if rect is not None:self.fitInView(rect.adjusted(-16,-16,16,16),Qt.AspectRatioMode.KeepAspectRatio)


def _project(vertices,mode,camera=None,width=1,height=1,zoom=1):
    if mode in {SpatialView.FREE,SpatialView.PERSPECTIVE}:return [(value[0],value[1]) for value in (project_point(point,camera,width,height) for point in vertices) if value is not None]
    if mode is SpatialView.TOP:return [(x,-y) for x,y,z in vertices]
    if mode is SpatialView.BOTTOM:return [(x,y) for x,y,z in vertices]
    if mode is SpatialView.FRONT:return [(x,-z) for x,y,z in vertices]
    if mode is SpatialView.BACK:return [(-x,-z) for x,y,z in vertices]
    if mode is SpatialView.LEFT:return [(y,-z) for x,y,z in vertices]
    if mode is SpatialView.RIGHT:return [(-y,-z) for x,y,z in vertices]
    return [(x-y,(x+y)*.35-z) for x,y,z in vertices]
def _hull(points):
    values=sorted(set((round(x,8),round(y,8)) for x,y in points))
    if len(values)<=2:return values
    def cross(o,a,b):return (a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0])
    lower=[]
    for p in values:
        while len(lower)>=2 and cross(lower[-2],lower[-1],p)<=0:lower.pop()
        lower.append(p)
    upper=[]
    for p in reversed(values):
        while len(upper)>=2 and cross(upper[-2],upper[-1],p)<=0:upper.pop()
        upper.append(p)
    return lower[:-1]+upper[:-1]
def _world_delta(mode,dx,dy):
    if mode is SpatialView.TOP:return dx,-dy,0
    if mode is SpatialView.BOTTOM:return dx,dy,0
    if mode is SpatialView.FRONT:return dx,0,-dy
    if mode is SpatialView.BACK:return -dx,0,-dy
    if mode is SpatialView.LEFT:return 0,dx,-dy
    if mode is SpatialView.RIGHT:return 0,-dx,-dy
    return dx,dy,0
def _axis_delta(delta,axis):
    index={"X":0,"Y":1,"Z":2}.get(str(axis).upper())
    if index is None:return tuple(delta)
    return tuple(value if position==index else 0 for position,value in enumerate(delta))
def _dominant_axis(delta):return "XYZ"[max(range(3),key=lambda index:abs(delta[index]))]
def _constrained_world_delta(mode,dx,dy,axis):
    constrained=_axis_delta(_world_delta(mode,dx,dy),axis)
    if any(abs(value)>1e-9 for value in constrained):return constrained
    index={"X":0,"Y":1,"Z":2}[str(axis).upper()];values=[0,0,0];values[index]=-dy;return tuple(values)
def _screen_delta(mode,delta):
    x,y,z=delta
    if mode is SpatialView.TOP:return x,-y
    if mode is SpatialView.BOTTOM:return x,y
    if mode is SpatialView.FRONT:return x,-z
    if mode is SpatialView.BACK:return -x,-z
    if mode is SpatialView.LEFT:return y,-z
    if mode is SpatialView.RIGHT:return -y,-z
    return x,y
def _world_scale(mode,sx,sy):
    if mode in {SpatialView.TOP,SpatialView.BOTTOM}:return sx,sy,1
    if mode in {SpatialView.FRONT,SpatialView.BACK}:return sx,1,sy
    if mode in {SpatialView.LEFT,SpatialView.RIGHT}:return 1,sx,sy
    return sx,sy,1

def _vertex_id(point):return ",".join(f"{value:.6g}" for value in point)

def _point_segment_distance(point,start,end):
    dx,dy=end[0]-start[0],end[1]-start[1];length=dx*dx+dy*dy
    if length<=1e-12:return hypot(point[0]-start[0],point[1]-start[1])
    ratio=max(0,min(1,((point[0]-start[0])*dx+(point[1]-start[1])*dy)/length));nearest=(start[0]+ratio*dx,start[1]+ratio*dy);return hypot(point[0]-nearest[0],point[1]-nearest[1])

def _view_depth(mode,point):
    if mode is SpatialView.TOP:return point[2]
    if mode is SpatialView.BOTTOM:return -point[2]
    if mode is SpatialView.FRONT:return point[1]
    if mode is SpatialView.BACK:return -point[1]
    if mode is SpatialView.LEFT:return -point[0]
    if mode is SpatialView.RIGHT:return point[0]
    return point[2]
def _resize_rect(old,handle,current,modifiers=Qt.KeyboardModifier.NoModifier):
    """Resolve side/corner handles with anchored, proportional and centered modes."""
    rect=QRectF(old);center=old.center();alt=bool(modifiers&Qt.KeyboardModifier.AltModifier);shift=bool(modifiers&Qt.KeyboardModifier.ShiftModifier)
    if "w" in handle:rect.setLeft(current.x());rect.setRight(2*center.x()-current.x()) if alt else None
    if "e" in handle:rect.setRight(current.x());rect.setLeft(2*center.x()-current.x()) if alt else None
    if "n" in handle:rect.setTop(current.y());rect.setBottom(2*center.y()-current.y()) if alt else None
    if "s" in handle:rect.setBottom(current.y());rect.setTop(2*center.y()-current.y()) if alt else None
    rect=rect.normalized();sx=max(rect.width()/max(old.width(),1e-9),1e-6);sy=max(rect.height()/max(old.height(),1e-9),1e-6)
    if shift:
        scale=max(sx,sy) if len(handle)==2 else sx if handle in {"e","w"} else sy;sx=sy=scale;width=old.width()*scale;height=old.height()*scale
        if alt:rect=QRectF(center.x()-width/2,center.y()-height/2,width,height)
        else:
            anchor_x=old.right() if "w" in handle else old.left() if "e" in handle else center.x();anchor_y=old.bottom() if "n" in handle else old.top() if "s" in handle else center.y();left=anchor_x-width if "w" in handle else anchor_x if "e" in handle else anchor_x-width/2;top=anchor_y-height if "n" in handle else anchor_y if "s" in handle else anchor_y-height/2;rect=QRectF(left,top,width,height)
    pivot=center if alt else QPointF(old.right() if "w" in handle else old.left() if "e" in handle else center.x(),old.bottom() if "n" in handle else old.top() if "s" in handle else center.y())
    return rect,pivot
