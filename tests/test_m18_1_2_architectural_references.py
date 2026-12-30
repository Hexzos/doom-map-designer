"""Synthetic negative records stay in tests, never in the reference catalog."""
from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys

import pytest

from dmd.tools.architectural_references import load_catalog, validate_catalog, pointer, source_data
from dmd.tools.doom3_study import parse_map

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/'docs/references/m18_1_2'
TAXONOMY = json.loads((BASE/'taxonomy.json').read_text())


def catalog(): return deepcopy(load_catalog(BASE/'catalog.json'))


def test_real_catalog_valid_repeatable():
    records = catalog(); before = deepcopy(records)
    assert validate_catalog(records,ROOT,TAXONOMY) == ()
    assert validate_catalog(list(reversed(records)),ROOT,TAXONOMY) == ()
    assert records == before
    assert len(records) == 6


@pytest.mark.parametrize('mutation,code',[
    (lambda r:r.pop('title'),'MISSING_FIELDS'),
    (lambda r:r.update(schema_version=2),'SCHEMA_VERSION'),
    (lambda r:r.update(schema_version=True),'SCHEMA_VERSION'),
    (lambda r:r.update(architectural_category='Spaceship'),'CATEGORY'),
    (lambda r:r.update(source_type='UNKNOWN_FORMAT'),'SOURCE_TYPE'),
    (lambda r:r.update(provenance=''),'EXPLICIT_PROVENANCE'),
    (lambda r:r['source'].update(path='missing.map'),'SOURCE_UNAVAILABLE'),
    (lambda r:r['source'].update(path='C:/private.map'),'SOURCE_UNAVAILABLE'),
    (lambda r:r['source'].update(path='../private.map'),'SOURCE_UNAVAILABLE'),
    (lambda r:r['source'].update(sha256='0'*64),'SOURCE_HASH'),
    (lambda r:r.update(architectural_category=[]),'INVALID_SCALAR_TYPE'),
    (lambda r:r.update(evidence={}), 'EVIDENCE_LIST'),
    (lambda r:r['dmd_mapping'].update(geometry_certified=True),'GEOMETRY_CERTIFICATION'),
    (lambda r:r['visual_style'][0].update(value='Industrial'),'UNKNOWN_MUST_BE_NULL'),
    (lambda r:r['geometry_features'].append({'status':'INFERRED','value':'pillar','evidence':[],'reason':'guess'}),'CLAIM_EVIDENCE'),
    (lambda r:r['geometry_features'].append({'status':'INFERRED','value':'pillar','evidence':['kind']}),'INFERENCE_REASON'),
    (lambda r:r['dmd_mapping'].update(semantic_kind='LIGHT'),'DMD_MAPPING'),
    (lambda r:r['dmd_mapping'].update(pointer='/decks/0',semantic_kind='DECK',semantic_id='deck_1'),'DMD_MAPPING'),
    (lambda r:r['evidence'][0].update(value='invented'),'EVIDENCE_VALUE_MISMATCH'),
    (lambda r:r['geometry_features'].append({'status':'OBSERVED','value':999,'evidence':['height'],'dimension':True,'units':'meters'}),'DIMENSION_WITHOUT_SCALE'),
])
def test_negative_records(mutation,code):
    r=next(x for x in catalog() if x['reference_id']=='dmd.reference.room-a')
    mutation(r)
    errors=validate_catalog([r],ROOT,TAXONOMY)
    assert any(code in e for e in errors),errors
    assert errors == validate_catalog([r],ROOT,TAXONOMY)


def test_duplicate_and_stable_loading():
    records=catalog()
    assert [r['reference_id'] for r in records] == sorted(r['reference_id'] for r in records)
    assert any('DUPLICATE_ID' in e for e in validate_catalog(records+records,ROOT,TAXONOMY))


def test_relationship_must_have_real_endpoints():
    r=next(x for x in catalog() if x['reference_id']=='dmd.reference.opening-intent')
    r['spatial_relationships'][0]['value']['target_id']='absent'
    assert any('RELATION_ENDPOINT' in e for e in validate_catalog([r],ROOT,TAXONOMY))


def test_image_cannot_certify_dimensions():
    r=next(x for x in catalog() if x['reference_id']=='dmd.reference.room-a')
    # Source bytes do not need image decoding: this is an adversarial data record.
    r['source_type']='IMAGE';r['dmd_mapping']={'kind':'VISUAL_CONCEPT','geometry_certified':False}
    r['evidence']=[{'id':'visual','kind':'VISUAL','description':'Synthetic test only'}]
    r['geometry_features']=[{'status':'OBSERVED','value':128,'dimension':True,'units':'doom_units','evidence':['visual']}]
    assert any('DIMENSION_WITHOUT_SCALE' in e for e in validate_catalog([r],ROOT,TAXONOMY))


@pytest.mark.parametrize('grid',[8,16])
def test_real_map_measurements(grid):
    relative=f'tests/reference_maps/doomedit_grid{grid}_reference.map'
    parsed=parse_map(ROOT/relative,relative)
    assert not parsed.diagnostics and parsed.unsupported_count == 0
    assert len(parsed.brushes) == parsed.primitive_count == 64
    assert all(b.plane_count == 6 and b.size_x == grid and b.size_y == grid and b.size_z == 16 for b in parsed.brushes)
    result=source_data(ROOT/relative,'MAP',relative)
    assert result == asdict(parsed)
    assert pointer(result,'/brushes/0/size_x') == grid


def test_catalog_imports_and_validates_without_qt_or_project():
    code='''
import sys, importlib.abc
class Block(importlib.abc.MetaPathFinder):
 def find_spec(self,fullname,path=None,target=None):
  if fullname.startswith(('PySide6','dmd.project')): raise ImportError(fullname)
sys.meta_path.insert(0,Block())
from dmd.tools.architectural_references import main
raise SystemExit(main())
'''
    result=subprocess.run([sys.executable,'-c',code],cwd=ROOT,capture_output=True,text=True)
    assert result.returncode == 0,result.stderr
