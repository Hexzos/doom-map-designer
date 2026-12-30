"""Read-only architectural reference catalog; independent of Qt and DMDProject.

This validates traceability, not the truth of artistic interpretations or engine
validity. Existing MAP measurements retain their parser's limitations.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath

from dmd.tools.doom3_study import parse_map

SCHEMA_VERSION = 1
SOURCE_TYPES = {"DMD", "MAP", "IMAGE", "DOCUMENT"}
STATES = {"OBSERVED", "INFERRED", "UNKNOWN"}
MAPPINGS = {"SEMANTIC_ENTITY", "PHYSICAL_BRUSH", "VISUAL_CONCEPT", "EXTERNAL_MODEL", "UNSUPPORTED"}
REQUIRED = {"schema_version", "reference_id", "title", "source", "source_type", "provenance",
            "license_status", "architectural_category", "visual_style", "geometry_features",
            "decorative_features", "spatial_relationships", "dmd_mapping", "confidence", "evidence", "limitations"}


def local_path(root: Path, value: str) -> Path:
    if not isinstance(value, str) or not value or "\\" in value or ":" in value:
        raise ValueError("portable relative path required")
    p = Path(value)
    if p.is_absolute() or PureWindowsPath(value).is_absolute() or ".." in p.parts:
        raise ValueError("portable relative path required")
    resolved = (root / p).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ValueError("path escapes repository")
    if not resolved.is_file():
        raise ValueError("local reference missing")
    return resolved


def source_data(path: Path, kind: str, relative: str):
    if kind == "DMD":
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data,dict):
            raise ValueError('DMD object required')
        return data
    if kind == "MAP":
        return asdict(parse_map(path, relative))
    return None


def pointer(data, location: str):
    if not isinstance(location, str) or not location.startswith("/"):
        raise ValueError("JSON pointer required")
    for part in location[1:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        data = data[int(part)] if isinstance(data, list) else data[part]
    return data


def load_catalog(path: Path) -> list:
    records = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise ValueError("catalog must be a list")
    return sorted(records, key=lambda r: str(r.get("reference_id", "")) if isinstance(r, dict) else "")


def validate_catalog(records: list, root: Path, taxonomy: dict) -> tuple[str, ...]:
    """Stable errors, no mutations; source hashes and observed values rechecked."""
    errors = []
    seen = set()
    categories = {item for values in taxonomy["categories"].values() for item in values}
    styles = set(taxonomy["visual_styles"])
    for index, r in enumerate(records):
        label = str(r.get("reference_id", index)) if isinstance(r, dict) else str(index)
        def error(code): errors.append(f"{label}: {code}")
        if not isinstance(r, dict):
            error("RECORD_OBJECT_REQUIRED"); continue
        missing = REQUIRED - r.keys()
        if missing:
            error("MISSING_FIELDS " + ",".join(sorted(missing))); continue
        if any(not isinstance(r[k],str) for k in ('license_status','architectural_category','source_type','confidence')):
            error('INVALID_SCALAR_TYPE'); continue
        if not isinstance(r['reference_id'], str) or not r['reference_id'].strip():
            error('INVALID_ID'); continue
        if label in seen: error("DUPLICATE_ID")
        seen.add(label)
        if type(r['schema_version']) is not int or r['schema_version'] != SCHEMA_VERSION: error('SCHEMA_VERSION')
        for field in ('title', 'provenance'):
            if not isinstance(r[field], str) or not r[field].strip(): error('EXPLICIT_' + field.upper() + '_REQUIRED')
        if r['license_status'] not in ('UNKNOWN', 'OWNER_AUTHORED', 'PROJECT_MIT'): error('LICENSE_STATUS')
        if r['architectural_category'] not in categories: error('CATEGORY')
        if r['source_type'] not in SOURCE_TYPES: error('SOURCE_TYPE'); continue
        if r['confidence'] not in ('HIGH', 'MEDIUM', 'LOW', 'UNKNOWN'): error('CONFIDENCE')
        if not isinstance(r['limitations'], list) or not r['limitations'] or not all(isinstance(x,str) and x for x in r['limitations']): error('LIMITATIONS')
        if not isinstance(r['source'],dict): error('SOURCE_OBJECT'); continue
        try:
            path = local_path(root, r['source']['path'])
            if hashlib.sha256(path.read_bytes()).hexdigest() != r['source'].get('sha256'): error('SOURCE_HASH')
            data = source_data(path, r['source_type'], r['source']['path'])
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            error('SOURCE_UNAVAILABLE_OR_INVALID'); continue
        evidence = {}
        if not isinstance(r['evidence'],list): error('EVIDENCE_LIST'); continue
        for e in r['evidence']:
            if not isinstance(e,dict) or not isinstance(e.get('id'),str): error('EVIDENCE_OBJECT'); continue
            if e['id'] in evidence: error('DUPLICATE_EVIDENCE')
            evidence[e['id']] = e
            try:
                if e.get('kind') == 'SOURCE_VALUE':
                    if data is None or pointer(data,e['pointer']) != e['value']: error('EVIDENCE_VALUE_MISMATCH')
                elif e.get('kind') == 'VISUAL':
                    if r['source_type'] != 'IMAGE' or not isinstance(e.get('description'),str) or not e['description']: error('VISUAL_EVIDENCE')
                else: error('EVIDENCE_KIND')
            except (ValueError, KeyError, TypeError, IndexError): error('EVIDENCE_POINTER')
        for field in ('visual_style','geometry_features','decorative_features','spatial_relationships'):
            claims = r[field]
            if not isinstance(claims,list): error('CLAIMS_LIST ' + field); continue
            for claim in claims:
                if not isinstance(claim,dict): error('CLAIM_OBJECT'); continue
                state = claim.get('status'); refs = claim.get('evidence')
                if not isinstance(state,str) or state not in STATES: error('CLAIM_STATUS'); continue
                if not isinstance(refs,list) or not all(isinstance(x,str) for x in refs): error('CLAIM_EVIDENCE'); continue
                if state == 'UNKNOWN':
                    if claim.get('value') is not None or refs: error('UNKNOWN_MUST_BE_NULL')
                    continue
                if not refs or any(x not in evidence for x in refs): error('CLAIM_EVIDENCE'); continue
                items = [evidence[x] for x in refs]
                if state == 'OBSERVED' and not any(e.get('value') == claim.get('value') for e in items):
                    # Visual observations cannot certify geometry; textual descriptions are reviewable only.
                    if r['source_type'] != 'IMAGE' or field == 'geometry_features': error('OBSERVATION_NOT_BACKED')
                if state == 'INFERRED' and not claim.get('reason'): error('INFERENCE_REASON')
                if field == 'visual_style' and (not isinstance(claim.get('value'),str) or claim['value'] not in styles): error('VISUAL_STYLE')
                if 'dimension' in claim and type(claim['dimension']) is not bool: error('DIMENSION_FLAG')
                if claim.get('dimension'):
                    if r['source_type'] not in ('MAP','DMD') or state != 'OBSERVED' or claim.get('units') != 'doom_units': error('DIMENSION_WITHOUT_SCALE')
                    if type(claim.get('value')) not in (int,float) or not math.isfinite(claim['value']): error('DIMENSION_NUMBER')
                    if r['source_type'] == 'DMD' and (data.get('coordinate_system',{}).get('units_per_doom_unit') != 1): error('DIMENSION_WITHOUT_SCALE')
                if field == 'spatial_relationships':
                    if r['source_type'] != 'DMD' or state != 'OBSERVED': error('RELATION_NOT_AUTHORED'); continue
                    value = claim.get('value')
                    ids = {o['id'] for o in data.get('semantic_world',{}).get('objects',[])}
                    if not isinstance(value,dict) or value.get('source_id') not in ids or value.get('target_id') not in ids: error('RELATION_ENDPOINT')
        mapping = r['dmd_mapping']
        if not isinstance(mapping,dict) or not isinstance(mapping.get('kind'),str) or mapping['kind'] not in MAPPINGS: error('DMD_MAPPING'); continue
        if mapping['kind'] == 'SEMANTIC_ENTITY':
            try:
                obj = pointer(data,mapping['pointer'])
                if r['source_type'] != 'DMD' or obj not in data.get('semantic_world',{}).get('objects',[]) or obj['kind'] != mapping['semantic_kind'] or obj['id'] != mapping['semantic_id']: error('DMD_MAPPING')
            except (ValueError,KeyError,TypeError,IndexError): error('DMD_MAPPING')
        if mapping['kind'] == 'PHYSICAL_BRUSH' and (r['source_type'] != 'MAP' or not data['brushes']): error('DMD_MAPPING')
        if mapping.get('geometry_certified') is not False: error('GEOMETRY_CERTIFICATION_UNSUPPORTED')
    return tuple(sorted(set(errors)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path.cwd())
    args = parser.parse_args()
    base = args.root / 'docs/references/m18_1_2'
    errors = validate_catalog(load_catalog(base/'catalog.json'),args.root,json.loads((base/'taxonomy.json').read_text()))
    print(json.dumps({'errors':errors,'status':'FAIL' if errors else 'PASS'},indent=2))
    return bool(errors)


if __name__ == '__main__':
    raise SystemExit(main())
