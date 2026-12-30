"""Internal generation actions through the document's authoritative Undo boundary."""

from copy import deepcopy
from PySide6.QtCore import QObject, QThread

from dmd.core.generative.proposals import ProposalState, ProposalRequirements
from dmd.gui.commands.physical_commands import GeneratePhysicalGeometryCommand
from dmd.project.generative_preview import GenerationPreviewSession
from dmd.project.physical_commit import PhysicalCommitService


class GenerationController(QObject):
    """No public parameter panel; reusable binding for existing document/views."""

    def __init__(self, document, registry, grid, selection=None, views=(), reservations=None):
        super().__init__(document)
        self.document = document
        self.grid = grid
        self.selection = selection
        self.views = tuple(views)
        self.reservations = reservations or (lambda: None)
        self.session = GenerationPreviewSession(registry)
        self._accepted_ids = set()
        document.content_changed.connect(self._changed)
        document.project_changed.connect(self._replaced)
        grid.changed.connect(self._changed)

    def generate(self, generator_id, version, values, **request):
        self._assert_thread()
        try:
            return self.session.generate(self.document.project, generator_id, version, values,
                                         grid_step=self.grid.value,
                                         connector_reservations=self.reservations(), **request)
        finally:
            self._present()

    def regenerate_selected(self, selected_ids, values=None, seed=None):
        self._assert_thread()
        from dmd.project.generation_regeneration import regeneration_set
        if self.session.lifecycle.active is not None:
            self.cancel(self.session.lifecycle.active.id)
        ids, data = regeneration_set(self.document.project, selected_ids)
        self.session.registry.get(data["generator_id"], data["generator_version"])
        return self.generate(data["generator_id"], data["generator_version"],
                             data["parameters"] if values is None else values,
                             seed=data["seed"] if seed is None else seed,
                             scope=data["scope"], deck_id=data["deck_id"],
                             source_ids=tuple(s["semantic_id"] for s in data["sources"]),
                             requirements=ProposalRequirements(**data["requirements"]), replacement_ids=ids)

    def preview(self, proposal_id):
        self._assert_thread()
        frame = self.session.prepare_preview(proposal_id, self.document.project, grid_step=self.grid.value,
                                              connector_reservations=self.reservations())
        self._present()
        return frame

    def cancel(self, proposal_id):
        self._assert_thread()
        result = self.session.cancel(proposal_id)
        self._present()
        return result

    def accept(self, proposal_id):
        self._assert_thread()
        def prepare(project):
            # This callback executes AFTER entering the owner-thread edit
            # boundary, not when a UI request is created or queued.
            state = self.session.lifecycle.state(proposal_id)
            if state.state in {ProposalState.DISCARDED, ProposalState.STALE}:
                raise ValueError(f"GENERATION_ACCEPT_{state.state.value}")
            try:
                current = self.session._current(project, self.grid.value, self.reservations())
            except (ValueError, TypeError) as exc:
                self.session.lifecycle.unavailable(proposal_id, str(exc))
                raise
            assessment = self.session.lifecycle.refresh(proposal_id, current)
            if not assessment.ready_for_accept:
                raise ValueError(f"GENERATION_ACCEPT_{assessment.state.value}")
            generation = self.session.lifecycle.active
            service = PhysicalCommitService()
            proposal = service.propose_generation(project, generation, current, self.session.replacement_ids)
            staged = deepcopy(project)
            result = service.commit(staged, proposal)
            if staged == project or not result.brush_count:
                raise ValueError("GENERATION_ACCEPT_NO_CHANGE")
            # All service application/validation and snapshot copying can fail
            # here without modifying the live project or its Undo/Redo branch.
            command = GeneratePhysicalGeometryCommand.from_prepared(project, proposal, staged, result)
            if self.session.replacement_ids:
                command.setText("Regenerate Generated Geometry")
            return command

        try:
            command = self.document.push_prepared(prepare)
        except Exception:
            self._present()
            raise
        result = command.result
        self.session.cancel(proposal_id)
        self._accepted_ids.update(result.physical_ids)
        self._present()
        if self.selection is not None:
            self.selection.set_selection(result.physical_ids)
        return result

    def accept_face(self, component, face, source, request, step):
        self._assert_thread()
        def prepare(project):
            from dmd.project.faces import resolve
            if (self.grid.value != step or self.selection.selected_components != (component,)
                    or resolve(project,component) != face):
                raise ValueError("Face or grid changed. Preview again.")
            service = PhysicalCommitService()
            if source:
                prepared = service.prepare_anchor(project,source,face,**request,
                                                  grid=step,reservations=self.reservations())
            else:
                prepared = service.prepare_xyz(project,self.selection.selected_ids,face.selection,
                                               request,step,self.reservations())
            command = GeneratePhysicalGeometryCommand.from_prepared(project,*prepared)
            command.setText("Anchor copy" if source else "Move face")
            return command
        return self.document.push_prepared(prepare)

    def accept_profile(self, snapshot, request, step, ids):
        self._assert_thread()
        def prepare(project):
            if self.grid.value != step or tuple(self.selection.selected_ids) != ids:
                raise ValueError("Selection or grid changed. Preview again.")
            prepared = PhysicalCommitService().prepare_profile(project,snapshot,request,step,self.reservations())
            command = GeneratePhysicalGeometryCommand.from_prepared(project,*prepared)
            command.setText("Extrude profile")
            return command
        return self.document.push_prepared(prepare)

    def accept_xyz(self,snapshot,request,step):
        self._assert_thread()
        def prepare(project):
            if self.grid.value != step:
                raise ValueError("Grid changed. Preview again.")
            proposal,after,result = PhysicalCommitService().prepare_xyz(
                project,self.selection.selected_ids,snapshot,request,step,self.reservations())
            command = GeneratePhysicalGeometryCommand.from_prepared(project,proposal,after,result)
            command.setText("Transform manual brushes")
            return command
        return self.document.push_prepared(prepare)

    def present_xyz(self,source=None,target=None,pivot=None):
        from dmd.project.generative_preview import PreviewFrame, PreviewWireframe
        from dmd.project.generative_spatial import ProjectSpatialGeometry
        def wire(piece):
            metrics = ProjectSpatialGeometry()._metrics(piece.to_brush())
            return PreviewWireframe(piece.id,metrics.vertices,metrics.edges)
        frame = None if target is None else PreviewFrame(source.version,
            tuple(map(wire,target.pieces)),tuple(map(wire,source.pieces)),pivot)
        for view in self.views:
            view.set_generation_preview(frame)

    def _assert_thread(self):
        if QThread.currentThread() != self.document.thread():
            raise RuntimeError("DOCUMENT_EDIT_REQUIRES_OWNER_THREAD")

    def _changed(self, *_args):
        active = self.session.lifecycle.active
        if active is not None:
            self.session.status(active.id, self.document.project, grid_step=self.grid.value,
                                connector_reservations=self.reservations())
        if self.selection is not None and self.document.project is not None:
            present = {o.id for o in self.document.project.physical_world.objects}
            self.selection.set_selection(i for i in self.selection.selected_ids
                                         if i not in self._accepted_ids or i in present)
        self._present()

    def _replaced(self, *_args):
        if self.session.lifecycle.active is not None:
            self.session.cancel(self.session.lifecycle.active.id)
        self._accepted_ids.clear()
        self._present()

    def _present(self):
        frame = self.session.preview_frame
        for view in self.views:
            view.set_generation_preview(frame)
