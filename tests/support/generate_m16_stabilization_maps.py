"""Two bounded engine acceptance fixtures; dmap/r_showPortals remain manual."""
from pathlib import Path
from dmd.core.geometry import create_box_brush
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.project import DMDProject, PhysicalObject, SemanticObject, BrushAuthoringService, TechnicalEntityService, VisportalValidator, PortalSealValidator


def build(invalid=False):
    project=DMDProject.new('M16 Visportal '+('invalid' if invalid else 'sealed'))
    project.semantic_world.objects.append(SemanticObject('room','Room','ROOM',None,footprint=((0,0),(256,0),(256,256),(0,256)),height=144,thickness=16))
    boxes=((0,0,0,256,256,16),(0,0,128,256,256,144),(0,0,16,16,256,128),(240,0,16,256,256,128),(16,0,16,240,16,128),(16,240,16,240,256,128),
           (124,16,16,132,80,128),(124,176,16,132,240,128),(124,80,16,132,176,24),(124,80,104,132,176,128))
    project.physical_world.objects.append(PhysicalObject('shell','Sealed shell and divider','BRUSH_GROUP',tuple(create_box_brush(*b,'textures/common/caulk') for b in boxes),properties={'brush_ids':[f'brush:shell:{i}' for i in range(len(boxes))]}))
    bounds=(127.75,87 if invalid else 79,23,128.25,185 if invalid else 177,105)
    seal=PortalSealValidator().validate(project,bounds,0,16)
    assert seal.valid is not invalid
    # The invalid fixture deliberately bypasses project seal validation ONLY in
    # this offline generator, so the engine can demonstrate the known defect.
    proposal=VisportalValidator().create(bounds,16,project=None if invalid else project,advanced=True)
    physical=BrushAuthoringService().physical_object(proposal,'Visportal',provenance='TECHNICAL_VISPORTAL')
    service=TechnicalEntityService();entity=service.visportal(project,bounds,physical.id)
    physical.properties.update(technical_owner_id=entity['id'],technical_role='VISPORTAL_SURFACE')
    project.physical_world.objects.append(physical)
    service.all(project).extend((entity,service.player_spawn(project,(64,128,32)),service.point_light(project,(64,128,96),name='light_left'),service.point_light(project,(192,128,96),name='light_right')))
    return project


if __name__=='__main__':
    from tempfile import mkdtemp
    output = Path(mkdtemp(prefix='dmd-portal-fixtures-'))
    for invalid in (False,True):
        path=output/('visportal_invalid.map' if invalid else 'visportal_sealed.map')
        Doom3MapExporter().export_project(build(invalid).as_map_project(),path,include_player_start=False,include_light=False)
        print(path)
