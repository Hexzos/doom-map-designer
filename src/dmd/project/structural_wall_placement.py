"""Wall-relative input adapter to unchanged StructuralElements 1.0.0.

The wall is only a placement reference. Generation uses the full physical
inventory and the additive pipeline, never structural replacement.
"""
from math import isfinite
from dmd.core.generative.contracts import SemanticScope
from dmd.project.generative_context import capture_context
from dmd.project.structural_replacement import structural_target
from dmd.project.wall_shaping import selected_wall, check_wall_patch
from dmd.project.structural_elements import StructuralElements, component_boxes


def wall_element_parameters(project, selection, *, grid_step, orientation='HORIZONTAL',
                            length=64., section=16., projection=16., along=32., elevation=32.):
    if orientation not in ('HORIZONTAL','VERTICAL'):
        raise ValueError('Choose Horizontal or Vertical wall placement.')
    values=(length,section,projection,along,elevation)
    if any(type(v) not in (int,float) or not isfinite(v) for v in values) or min(length,section,projection)<=0 or min(along,elevation)<0:
        raise ValueError('Wall dimensions must be positive; offsets must be finite and nonnegative.')
    group,_,_=structural_target(project,selection)
    owner=project.semantic_world.get(group.semantic_object_id)
    context=capture_context(project,scope=SemanticScope.SELECTED,deck_id=owner.deck_id,
        grid_step=grid_step,source_ids=(owner.id,),structural_selection=selection)
    wall=selected_wall(context);face=wall[2]
    normal_min=face.plane if face.sign==1 else face.plane-projection
    u=face.u_min+along;z=face.z_min+elevation
    x,y=(normal_min,u) if face.axis==0 else (u,normal_min)
    anchor=f"WALL_{'X' if face.axis==0 else 'Y'}_{'MIN' if face.sign==1 else 'MAX'}"
    if orientation=='HORIZONTAL':
        result=dict(element='BEAM',axis='Y' if face.axis==0 else 'X',width=length,depth=projection,height=section)
    else:
        result=dict(element='PILLAR',axis='X',width=projection if face.axis==0 else section,
                    depth=section if face.axis==0 else projection,height=length)
    result.update(x=x,y=y,z=z,anchor=anchor)
    normalized=StructuralElements().validate_parameters(result)
    if normalized.parameters is None:
        raise ValueError('; '.join(d.message for d in normalized.diagnostics))
    box = component_boxes(normalized.parameters)[0]
    try:
        check_wall_patch(wall, box)
    except ValueError:
        # Only additive placement may extend onto coplanar siblings.
        from .architectural_surfaces import resolve_surface
        resolve_surface(context).check_contact(box)
    return result
