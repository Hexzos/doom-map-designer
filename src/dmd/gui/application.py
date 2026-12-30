import argparse
import json
import logging
import sys

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from dmd.gui.runtime import configure_logging,is_frozen


def create_application(argv=None):
    from dmd.project.model import APPLICATION_VERSION
    QCoreApplication.setOrganizationName("DoomMapDesigner");QCoreApplication.setApplicationName("DMD");QCoreApplication.setApplicationVersion(APPLICATION_VERSION)
    return QApplication.instance() or QApplication(argv if argv is not None else sys.argv)


def _parser():
    parser=argparse.ArgumentParser(prog="DMD")
    parser.add_argument("project",nargs="?");parser.add_argument("--smoke-test",action="store_true")
    parser.add_argument("--smoke-output");parser.add_argument("--save-as");parser.add_argument("--diagnostic",action="store_true")
    parser.add_argument("--m16-smoke",action="store_true",help="Run the bounded M16 packaged acceptance probe")
    parser.add_argument("--m17-smoke",action="store_true",help="Run bounded M17 executable acceptance")
    parser.add_argument("--orbital-smoke",action="store_true")
    parser.add_argument("--m19-smoke",action="store_true",help="Run isolated face acceptance")
    return parser


def run_smoke_test(window,args):
    from dmd.gui.commands import RenameObjectCommand
    from dmd.gui.primitives import PrimitiveShape
    # Exercise the packaged empty-project H3 gate before opening a fixture.
    empty=window.document.project
    native=window.create_semantic_shape("REFERENCE",PrimitiveShape.RECTANGLE)
    native_ok=(not empty.sources and not empty.imports and not empty.decks and native.source_id is None and
               native.properties.get("geometry_origin")=="AUTHORED" and
               native.properties.get("authoring_source")=="PROJECT_NATIVE")
    window.document.undo_stack.undo()
    result={"application":"PASS","application_version":QCoreApplication.applicationVersion(),"main_window":"PASS","frozen":is_frozen(),
            "docks":"PASS" if {"Project","Inspector","Problems","Output","History"}.issubset(window.docks) else "FAIL",
            "workspaces":"PASS" if tuple(window.workspace.views)==("SVG","ASSEMBLY","BRUSH","3D") else "FAIL",
            "native_empty_project_create":"PASS" if native_ok else "FAIL"}
    if args.project:
        project=window.open_project(args.project)
        result.update({"project_open":"PASS" if project else "FAIL","format_version":project.format_version,
            "project_id":project.identity.id,"object_ids":[item.id for item in project.semantic_world.objects],
            "source_ids":[item.id for item in project.sources],"semantic_count":len(project.semantic_world.objects),
            "physical_count":len(project.physical_world.objects),"extensions":project.extensions})
        obj=project.semantic_world.objects[0];original=obj.name;window.selection.select(obj.id);selected=window.selection.primary_id==obj.id
        window.document.push(RenameObjectCommand(project,obj.id,"Packaged Smoke Edit",window.document.notify_content_changed))
        dirty=window.document.dirty;window.document.undo_stack.undo();undo=obj.name==original;window.document.undo_stack.redo();redo=obj.name=="Packaged Smoke Edit"
        for grid in (16,8,4,16):window.grid.set_value(grid)
        before=[item.id for item in project.semantic_world.objects]
        for workspace in ("SVG","ASSEMBLY","BRUSH","3D","SVG"):window.workspace.set_workspace(workspace)
        result.update({"selection":"PASS" if selected else "FAIL","dirty":"PASS" if dirty else "FAIL",
            "undo":"PASS" if undo else "FAIL","redo":"PASS" if redo else "FAIL","history":"PASS" if window.document.undo_stack.count()==1 else "FAIL",
            "grid":"PASS" if window.grid.value==16 else "FAIL","workspace_stability":"PASS" if before==[item.id for item in project.semantic_world.objects] else "FAIL"})
        if args.save_as:
            window.save_as(args.save_as);result["save_as"]="PASS";result["saved_clean"]="PASS" if not window.document.dirty else "FAIL"
    from dmd.core.geometry_budget import last_batch
    if last_batch:result["geometry_batch"]=dict(last_batch)
    result["status"]="FAIL" if any(value=="FAIL" for value in result.values()) else "PASS"
    payload=json.dumps(result,indent=2,sort_keys=True)+"\n"
    if args.smoke_output:
        from pathlib import Path
        Path(args.smoke_output).write_text(payload,encoding="utf-8")
    else:print(payload,end="")
    return 0 if result["status"]=="PASS" else 1


def main(argv=None):
    arguments=list(sys.argv[1:] if argv is None else argv)
    args=_parser().parse_args(arguments);configure_logging(args.diagnostic)
    app=create_application([sys.argv[0]])
    from dmd.gui.main_window import MainWindow
    try:
        if (args.orbital_smoke or args.m16_smoke or args.m17_smoke or args.m19_smoke or args.smoke_test) and args.smoke_output:
            from pathlib import Path
            from PySide6.QtCore import QSettings
            settings_path=Path(args.smoke_output).resolve().with_suffix('.ini')
            window=MainWindow(QSettings(str(settings_path),QSettings.Format.IniFormat))
        else:window=MainWindow()
        if args.orbital_smoke:
            if not args.smoke_output:raise ValueError("Supply a new --smoke-output path")
            from dmd.gui.orbital_acceptance import exercise
            return exercise(window,Path(args.smoke_output))
        if args.m19_smoke:
            from dmd.gui.face_acceptance import run
            return run(window,args)
        if args.m17_smoke:
            from dmd.gui.generative_acceptance import run_m17_smoke
            return run_m17_smoke(window,args)
        if args.m16_smoke:
            from dmd.gui.packaged_acceptance import run_m16_smoke
            return run_m16_smoke(window,args)
        if args.smoke_test:return run_smoke_test(window,args)
        window.show()
        if args.project and args.project.lower().endswith(".dmd"):window.open_project(args.project)
        return app.exec()
    except Exception as exc:
        logging.getLogger(__name__).exception("DMD startup failure")
        if args.diagnostic:raise
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.critical(None,"Doom Map Designer",f"DMD could not start.\n\n{exc}")
        return 1
