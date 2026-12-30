from copy import deepcopy
import re
from PySide6.QtWidgets import QCheckBox,QDialog,QComboBox,QLabel,QVBoxLayout,QPushButton
from .commands.project_commands import SvgAuthoringPropertyCommand
from .commands.physical_commands import GeneratePhysicalGeometryCommand
from dmd.project.boundary_connections import BoundaryConnectionService
from dmd.project.xyz import revision

LABELS={'ROOM':'Room · architectural space','CORRIDOR':'Corridor · circulation',
        'SOLID':'Solid · filled volume','VOID':'Void · cut region','REFERENCE':'Reference · guide only'}


def suggest(o):
    if not o.properties.get('geometry_closed',True) or len(set(o.footprint))<3:
        return None,'Incompatible with rooms · close contour'
    if o.properties.get('semantic_resolved') and o.kind in LABELS:
        return o.kind,'Confirmed · '+o.kind
    words=set(re.findall('[A-Z]+',o.name.upper().replace('Ó','O')))
    found=[k for k,tags in [('ROOM',{'ROOM','SALA','HABITACION'}),('CORRIDOR',{'CORRIDOR','HALLWAY','PASILLO'}),
                             ('SOLID',{'SOLID'}),('VOID',{'VOID'})] if words & tags]
    if len(found)==1:
        return found[0],'Suggested by name · '+found[0]
    spans=[max(v)-min(v) for v in zip(*o.footprint)]
    if found or max(spans)>=2*min(spans):
        return None,'Ambiguous · check names and proportions'
    return None,'Unclassified · select a role'


def classify(p,choices,hollow=False,seal=False):
    q=deepcopy(p)
    for key,kind in choices.items():
        o=q.semantic_world.get(key)
        if o.generated_object_ids or o.properties.get('locked') or o.properties.get('protected'):
            raise ValueError(o.name+' · built or protected')
        if o.kind!=kind and any(key in (r.get('source_id'),r.get('target_id')) and
                                r.get('kind')!='BOUNDARY_CONNECTION_DIAGNOSTIC' for r in q.semantic_world.relationships):
            raise ValueError(o.name+' · review existing connection first')
        SvgAuthoringPropertyCommand(q,key,'kind',kind).redo()
        if seal and kind in ('ROOM','CORRIDOR') and o.properties.get('material') in (None,'','_emptyname'):
            o.properties['material']='textures/common/caulk'
        if hollow and kind in ('ROOM','CORRIDOR') and o.construction!='HOLLOW':
            SvgAuthoringPropertyCommand(q,key,'construction','HOLLOW').redo()
    BoundaryConnectionService().refresh_project(q)
    return q


class SemanticReview(QDialog):
    design=True
    def __init__(self,w):
        super().__init__(w)
        self.setWindowTitle('Object Type')
        box=QVBoxLayout(self)
        p=w.document.project
        initial=revision(p)
        ids=tuple(w.selection.selected_ids)
        objs=[o for o in p.semantic_world.objects if o.id in ids]
        def label(text):
            lab=QLabel(text)
            lab.setWordWrap(True)
            box.addWidget(lab)
            return lab
        label(f'{len(objs)} SVG shapes · one Undo')
        self.mode=QComboBox()
        self.mode.addItem('Review suggestions',None)
        for kind,text in LABELS.items():
            self.mode.addItem(text,kind)
        box.addWidget(self.mode)
        self.fields={}
        for o in objs:
            role,reason=suggest(o)
            label(o.name+' · '+reason)
            field=QComboBox()
            field.addItem('Choose type…',None)
            for k,t in LABELS.items():
                field.addItem(t,k)
            if role:field.setCurrentIndex(field.findData(role))
            box.addWidget(field)
            self.fields[o.id]=field
        self.mode.activated.connect(lambda i:[field.setCurrentIndex(i) for field in self.fields.values()])
        self.hollow=QCheckBox('Set Rooms and Corridors to Hollow')
        box.addWidget(self.hollow)
        self.seal=QCheckBox('Use caulk for missing shell materials')
        box.addWidget(self.seal)
        self.status=label('Review each type. Geometry and scale stay unchanged.' if objs else 'Select SVG shapes first.')
        def apply():
            def prepare(current):
                if current is not p or revision(p)!=initial or ids!=tuple(w.selection.selected_ids):
                    raise ValueError('Selection changed. Reopen Object Type.')
                roles={k:v.currentData() for k,v in self.fields.items()}
                if not all(roles.values()):raise ValueError('Choose a type for every shape.')
                after=classify(p,roles,self.hollow.isChecked(),self.seal.isChecked())
                cmd=GeneratePhysicalGeometryCommand.from_prepared(p,None,after,None,w.document.notify_content_changed)
                cmd.setText('Assign SVG types')
                return cmd
            try:w.document.push_prepared(prepare)
            except (ValueError,RuntimeError) as exc:
                self.status.setText(str(exc))
                return
            self.accept()
        self.accept_button=QPushButton('Accept',clicked=apply)
        self.accept_button.setEnabled(bool(objs) and len(objs)==len(ids))
        box.addWidget(self.accept_button)
        box.addWidget(QPushButton('Cancel',clicked=self.reject))
