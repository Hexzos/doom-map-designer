import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from dmd.gui.commands import CreatePhysicalProposalCommand
from dmd.gui.main_window import MainWindow
from dmd.project.model import DMDProject
from dmd.project.physical_editing import PlaneSolidService,PhysicalSafetyStatus
from dmd.project.svg_brush_candidate import COMPONENTS,SvgBrushCandidateService


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m15-8-6.ini"),QSettings.Format.IniFormat));value.workspace.set_workspace("BRUSH");value.workspace.views["BRUSH"].set_view_mode("Top");value.show();app.processEvents();yield value;value.close();app.processEvents()


def svg(tmp_path,points="0,0 128,0 128,96 0,96"):
    path=tmp_path/"candidate.svg";path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg"><polygon points="{points}"/></svg>',encoding="utf-8");return path


def test_loading_and_preview_never_mutate_project(tmp_path):
    project=DMDProject.new("Candidate");candidate=SvgBrushCandidateService().load(svg(tmp_path));proposal=SvgBrushCandidateService().propose(candidate)
    assert proposal.can_commit and len(project.physical_world.objects)==0
    assert candidate.source_footprints[0]==((0.0,0.0),(128.0,0.0),(128.0,96.0),(0.0,96.0))


def test_transform_conventions_preserve_source_and_clamp_scale(tmp_path):
    candidate=SvgBrushCandidateService().load(svg(tmp_path));source=candidate.source_footprints;candidate.offset=(32,-16);candidate.rotation=450;candidate.scale_delta=(-100,100);candidate.mirror_x=True
    assert candidate.scale_factor(-100)==.1 and candidate.scale_factor(100)==2
    assert candidate.transformed()!=source and candidate.source_footprints==source


@pytest.mark.parametrize("components",[{"WALLS"},{"FLOOR"},{"CEILING"},{"WALLS","FLOOR"},{"WALLS","CEILING"},{"FLOOR","CEILING"},set(COMPONENTS)])
def test_all_nonempty_hollow_component_combinations_are_safe(tmp_path,components):
    candidate=SvgBrushCandidateService().load(svg(tmp_path));candidate.construction="HOLLOW";candidate.components=frozenset(components);proposal=SvgBrushCandidateService().propose(candidate)
    assert proposal.can_commit
    assert all(PlaneSolidService().analyze(brush).status is PhysicalSafetyStatus.SAFE for brush in proposal.brushes)


def test_empty_hollow_and_collapsed_inset_are_explicitly_rejected(tmp_path):
    service=SvgBrushCandidateService();candidate=service.load(svg(tmp_path));candidate.construction="HOLLOW";candidate.components=frozenset();assert service.propose(candidate).diagnostics[0].code=="SVG_CANDIDATE_EMPTY_COMPONENT_SET"
    candidate.components=frozenset({"WALLS"});candidate.wall_thickness=80;assert service.propose(candidate).diagnostics[0].code=="SVG_CANDIDATE_INSET_COLLAPSED"


def test_accept_is_one_manual_physical_undo_transaction(tmp_path):
    project=DMDProject.new("Candidate");proposal=SvgBrushCandidateService().propose(SvgBrushCandidateService().load(svg(tmp_path)));command=CreatePhysicalProposalCommand(project,proposal,"Candidate",provenance="MANUAL_PHYSICAL")
    command.redo();assert len(project.physical_world.objects)==1;obj=project.physical_world.objects[0];assert obj.semantic_object_id is None and obj.properties["provenance"]=="MANUAL_PHYSICAL" and obj.properties["m14_16"]["generator"]=="SVG_BRUSH_CANDIDATE"
    command.undo();assert not project.physical_world.objects


def test_concave_svg_uses_safe_convex_decomposition(tmp_path):
    candidate=SvgBrushCandidateService().load(svg(tmp_path,"0,0 128,0 128,32 48,32 48,96 0,96"));proposal=SvgBrushCandidateService().propose(candidate)
    assert proposal.can_commit and len(proposal.brushes)>1


def test_create_panel_exposes_primitive_and_candidate_paths(window):
    panel=window.tools_panel
    assert panel.findChild(type(panel.svg_candidate_path),"svgCandidatePath") is panel.svg_candidate_path
    assert panel.findChild(type(panel.svg_candidate_construction),"svgCandidateConstruction") is panel.svg_candidate_construction
    assert panel.findChild(type(panel.svg_candidate_status),"svgCandidateStatus") is panel.svg_candidate_status
    assert panel.svg_candidate_options.isCheckable() and not panel.svg_candidate_options.isChecked()
    assert window.workspace.views["BRUSH"].acceptDrops()


def test_candidate_card_renders_draggable_extrusion_preview(window,tmp_path):
    candidate=SvgBrushCandidateService().load(svg(tmp_path));proposal=SvgBrushCandidateService().propose(candidate);window.tools_panel.svg_candidate_preview.set_candidate(candidate,len(proposal.brushes))
    assert window.tools_panel.svg_candidate_preview.pixmap() is not None and not window.tools_panel.svg_candidate_preview.pixmap().isNull()
