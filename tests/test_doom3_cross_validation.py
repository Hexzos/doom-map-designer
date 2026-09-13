from pathlib import Path
import sys

import pytest

PROJECT_ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT_ROOT/"src"))

from dmd.tools.doom3_cross_validation import D5_STATES, EFFECTS, RELATIONSHIPS, SEVERITIES, SOURCES, finding, validate_finding, validate_issue


def test_external_source_schema_and_provenance():
    required={"source_id","source_title","source_url","source_type","retrieval_date","relevant_topic","paraphrased_finding","reliability","consensus_strength"}
    assert len(SOURCES)>=10 and all(required<=set(item) for item in SOURCES)
    assert all(item["source_url"].startswith("https://") and item["reliability"] in {"HIGH","MEDIUM","LOW"} for item in SOURCES)


def test_cross_validation_enums_and_schema():
    item=finding("x","GRID","measured","documented",["S1"],"HIGH","MULTIPLE_SOURCES","SUPPORTS","STRENGTHEN","SAFE_TO_INFORM_D5")
    validate_finding(item)
    assert item["relationship"] in RELATIONSHIPS and item["confidence_effect"] in EFFECTS and item["d5_status"] in D5_STATES
    broken=dict(item,relationship="AGREES")
    with pytest.raises(ValueError):validate_finding(broken)


def test_possible_issue_severity_schema():
    issue={"category":"STACKED_ARCHITECTURE","D4_finding":"gap","external_evidence":"grid","reason_for_concern":"thickness","severity":"MEDIUM","recommended_review":"retain caution"}
    validate_issue(issue);assert issue["severity"] in SEVERITIES
    with pytest.raises(ValueError):validate_issue({**issue,"severity":"CRITICAL"})
