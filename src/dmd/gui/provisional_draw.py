"""Shared lifecycle state for viewport-local Draw authoring."""
from dataclasses import dataclass
from enum import Enum


class DrawPhase(str, Enum):
    IDLE = "IDLE"
    DRAGGING = "DRAGGING"
    PROVISIONAL = "PROVISIONAL"


@dataclass
class ProvisionalDrawController:
    """Interaction state only; each domain owns preview geometry and commit."""
    domain: str
    phase: DrawPhase = DrawPhase.IDLE
    working_plane: str | None = None
    start: tuple[float, float] | None = None
    current: tuple[float, float] | None = None

    def begin(self, point, working_plane):
        if self.phase is not DrawPhase.IDLE:
            raise ValueError("DRAW_OPERATION_ALREADY_ACTIVE")
        self.phase=DrawPhase.DRAGGING;self.working_plane=str(working_plane);self.start=tuple(map(float,point));self.current=self.start
    def update(self, point):
        if self.phase is not DrawPhase.DRAGGING:raise ValueError("DRAW_OPERATION_NOT_DRAGGING")
        self.current=tuple(map(float,point))
    def make_provisional(self, point=None):
        if point is not None:self.update(point)
        if self.phase is not DrawPhase.DRAGGING:raise ValueError("DRAW_OPERATION_NOT_DRAGGING")
        self.phase=DrawPhase.PROVISIONAL
    def clear(self):
        self.phase=DrawPhase.IDLE;self.working_plane=None;self.start=None;self.current=None
