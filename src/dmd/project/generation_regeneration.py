"""Resolve complete generated sets without deleting or mutating authoring data."""

from copy import deepcopy
from dataclasses import asdict

from dmd.core.generative.contracts import FrozenJSON


def installed_fingerprint(obj):
    record = asdict(obj)
    record["properties"].get("generation", {}).pop("installed_fingerprint", None)
    return FrozenJSON.capture(record).fingerprint


def regeneration_set(project, selected_ids):
    selected = set(selected_ids)
    objects = {o.id: o for o in project.physical_world.objects}
    if not selected or not selected.issubset(objects):
        raise ValueError("REGENERATION_SELECT_GENERATED_GROUP")
    records = [objects[i].properties.get("generation", {}) for i in sorted(selected)]
    identities = {r.get("proposal_id") for r in records}
    if len(identities) != 1 or None in identities:
        raise ValueError("REGENERATION_REQUIRES_ONE_COMPLETE_GENERATION")
    identity = next(iter(identities))
    group = sorted((o for o in objects.values() if o.properties.get("generation", {}).get("proposal_id") == identity), key=lambda o: o.id)
    first = group[0].properties["generation"]
    expected = first.get("set_physical_ids")
    if expected is None:
        raise ValueError("REGENERATION_LEGACY_RECEIPT_UNAVAILABLE")
    if sorted(expected) != [o.id for o in group]:
        raise ValueError("REGENERATION_SET_INCOMPLETE")
    for obj in group:
        props, data = obj.properties, obj.properties["generation"]
        if props.get("provenance") != "GENERATED_PHYSICAL" or props.get("physical_manual_divergence") or props.get("physical_group_transform_revision", 0):
            raise ValueError("REGENERATION_MANUAL_CONFLICT")
        if props.get("physical_locked"):
            raise ValueError("REGENERATION_LOCKED")
        if data.get("installed_fingerprint") != installed_fingerprint(obj):
            raise ValueError("REGENERATION_CONTENT_CONFLICT")
        for key in ("generator_id", "generator_version", "parameters", "seed", "sources", "scope", "deck_id", "set_physical_ids", "requirements"):
            if data.get(key) != first.get(key):
                raise ValueError("REGENERATION_INCONSISTENT_RECEIPT")
    sources = {o.id: o for o in project.semantic_world.objects}
    for ref in first["sources"]:
        source = sources.get(ref["semantic_id"])
        if source is None or source.deck_id != first["deck_id"] or source.source_id != ref["source_id"] or source.source_object_id != ref["source_object_id"]:
            raise ValueError("REGENERATION_SOURCE_UNAVAILABLE")
    return tuple(o.id for o in group), deepcopy(first)
