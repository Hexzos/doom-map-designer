import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

from PySide6.QtCore import QPointF,Qt
from PySide6.QtGui import QDropEvent,QMouseEvent
from PySide6.QtWidgets import QApplication

from dmd.gui.drop_router import DmdDropPayload,MIME_SVG_CANDIDATE,MIME_SVG_PRIMITIVE,MIME_TECHNICAL
from dmd.gui.main_window import MainWindow
from dmd.project.svg_brush_candidate import SvgBrushCandidate
from dmd.gui.workspaces.tools import SvgCandidatePreview,TechnicalPalette


def app():return QApplication.instance() or QApplication([])

def drop_event(payload):
    mime=payload.to_mime_data();event=QDropEvent(QPointF(40,40),Qt.DropAction.CopyAction,mime,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier);event._dmd_mime=mime;return event

def test_svg_primitive_drop_routes_typed_payload_through_real_viewport():
    app();window=MainWindow();view=window.workspace.views["SVG"];before=len(window.document.project.semantic_world.objects);event=drop_event(DmdDropPayload(MIME_SVG_PRIMITIVE,"primitive:RECTANGLE:0","REFERENCE",{"shape":"RECTANGLE","sides":0}));view.dropEvent(event);assert len(window.document.project.semantic_world.objects)==before+1;window.document.undo_stack.undo();assert len(window.document.project.semantic_world.objects)==before;window.close()

def test_technical_drop_routes_to_existing_command_path():
    app();window=MainWindow();window.workspace.set_workspace("BRUSH");view=window.workspace.views["BRUSH"];view.set_view_mode("TOP");before=len(window.document.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()));event=drop_event(DmdDropPayload(MIME_TECHNICAL,"technical:POINT_LIGHT","POINT_LIGHT",{}));view.dropEvent(event);after=len(window.document.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()));assert event.isAccepted() and after==before+1;window.document.undo_stack.undo();assert len(window.document.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()))==before;window.close()

def test_candidate_requires_authoritative_transient_identity():
    app();window=MainWindow();view=window.workspace.views["BRUSH"];view.set_view_mode("TOP");candidate=SvgBrushCandidate("test.svg",(((0,0),(64,0),(64,64),(0,64)),));view.set_svg_candidate(candidate);bad=drop_event(DmdDropPayload(MIME_SVG_CANDIDATE,"svg-candidate:other","SVG_CANDIDATE",{}));view.dropEvent(bad);assert not bad.isAccepted();good=drop_event(DmdDropPayload(MIME_SVG_CANDIDATE,candidate.candidate_id,"SVG_CANDIDATE",{}));view.dropEvent(good);assert good.isAccepted() and not window.document.project.physical_world.objects;window.close()


def test_real_source_widgets_start_qdrag_with_authoritative_payload(monkeypatch):
    app();captured=[]
    monkeypatch.setattr("dmd.gui.workspaces.tools.QDrag.exec",lambda drag,*_args:captured.append(drag.mimeData()))
    palette=TechnicalPalette();palette.setCurrentRow(1);palette.startDrag(Qt.DropAction.CopyAction);technical=DmdDropPayload.from_mime_data(captured[-1],MIME_TECHNICAL);assert technical.source_id=="technical:POINT_LIGHT" and technical.kind=="POINT_LIGHT"
    preview=SvgCandidatePreview();candidate=SvgBrushCandidate("test.svg",(((0,0),(64,0),(64,64),(0,64)),));preview.set_candidate(candidate,1);press=QMouseEvent(QMouseEvent.Type.MouseButtonPress,QPointF(4,4),QPointF(4,4),Qt.MouseButton.LeftButton,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier);move=QMouseEvent(QMouseEvent.Type.MouseMove,QPointF(100,4),QPointF(100,4),Qt.MouseButton.NoButton,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier);preview.mousePressEvent(press);preview.mouseMoveEvent(move);payload=DmdDropPayload.from_mime_data(captured[-1],MIME_SVG_CANDIDATE);assert payload.source_id==candidate.candidate_id and payload.data["source_path"]=="test.svg"
