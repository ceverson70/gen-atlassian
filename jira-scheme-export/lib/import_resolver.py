"""Load an export folder and resolve every referenced entity by name against
a DIFFERENT target Jira instance. Read-only - never creates or modifies
anything on the target. Output feeds a future creation step.
"""
import json
import os

from .resolve_entities import RESOLVERS as ENTITY_RESOLVERS
from .resolve_references import RESOLVERS as REFERENCE_RESOLVERS
from .resolve_schemes import RESOLVERS as SCHEME_RESOLVERS

SCHEME_FIELD_NAMES = [
    "workflow_scheme",
    "issue_type_scheme",
    "issue_type_screen_scheme",
    "field_configuration_scheme",
    "permission_scheme",
    "notification_scheme",
    "issue_security_scheme",
]


def _load_json(path):
    with open(path) as f:
        return json.load(f)


def _load_folder(run_dir, subdir):
    folder = os.path.join(run_dir, subdir)
    if not os.path.isdir(folder):
        return []
    return [
        _load_json(os.path.join(folder, fn)) for fn in sorted(os.listdir(folder)) if fn.endswith(".json")
    ]


def load_export(run_dir):
    """Load everything from an export run directory into a structured dict."""
    schemes = {name: _load_folder(run_dir, os.path.join("schemes", name)) for name in SCHEME_FIELD_NAMES}
    return {
        "projects": _load_json(os.path.join(run_dir, "projects.json")),
        "schemes": schemes,
        "workflows": _load_folder(run_dir, os.path.join("schemes", "workflow_scheme", "workflows")),
        "screen_schemes": _load_folder(
            run_dir, os.path.join("schemes", "issue_type_screen_scheme", "screen_schemes")
        ),
        "screens": _load_folder(run_dir, os.path.join("schemes", "issue_type_screen_scheme", "screens")),
        "field_configurations": _load_folder(
            run_dir, os.path.join("schemes", "field_configuration_scheme", "field_configurations")
        ),
    }


def collect_creatable_names(export):
    """Return {type_key: set(names)} for the 12 creatable entity types."""
    names = {k: set() for k in list(SCHEME_RESOLVERS) + list(ENTITY_RESOLVERS)}

    for p in export["projects"]:
        if p.get("name"):
            names["project"].add(p["name"])

    for field_name, items in export["schemes"].items():
        for item in items:
            if item.get("name"):
                names[field_name].add(item["name"])

    for wf in export["workflows"]:
        wf_name = (wf.get("id") or {}).get("name")
        if wf_name:
            names["workflow"].add(wf_name)

    for ss in export["screen_schemes"]:
        if ss.get("name"):
            names["screen_scheme"].add(ss["name"])

    for scr in export["screens"]:
        if scr.get("name"):
            names["screen"].add(scr["name"])

    for fc in export["field_configurations"]:
        if fc.get("name"):
            names["field_configuration"].add(fc["name"])

    return names


def collect_reference_names(export):
    """Return ({type_key: set(names)}, unresolvable_project_role_count).

    issue_type/status/custom_field are fully resolvable because the exporter
    annotates names alongside their source-instance IDs. group is best-effort
    (permission holder "parameter"/"value" is often already the group name).
    project_role holders are NOT resolvable - the export only captures a
    source-instance role ID, never its name - so those are counted separately
    and flagged rather than silently mismatched.
    """
    issue_types = set()
    for field_name in (
        "workflow_scheme",
        "issue_type_scheme",
        "issue_type_screen_scheme",
        "field_configuration_scheme",
    ):
        for item in export["schemes"].get(field_name, []):
            for name in (item.get("issueTypeNames") or {}).values():
                if name:
                    issue_types.add(name)
            for it in item.get("issueTypes") or []:
                if it.get("name"):
                    issue_types.add(it["name"])
            for mapping in item.get("issueTypeMappings") or []:
                if isinstance(mapping, dict) and mapping.get("issueTypeName"):
                    issue_types.add(mapping["issueTypeName"])

    statuses = set()
    for wf in export["workflows"]:
        for status in wf.get("statuses", []):
            if status.get("name"):
                statuses.add(status["name"])

    custom_fields = set()
    for fc in export["field_configurations"]:
        for field in fc.get("fields", []):
            if field.get("id", "").startswith("customfield_") and field.get("name"):
                custom_fields.add(field["name"])

    groups = set()
    unresolvable_project_roles = 0
    for ps in export["schemes"].get("permission_scheme", []):
        for perm in ps.get("permissions", []):
            holder = perm.get("holder", {})
            if holder.get("type") == "group":
                group_name = holder.get("parameter") or holder.get("value")
                if group_name:
                    groups.add(group_name)
            elif holder.get("type") == "projectRole":
                unresolvable_project_roles += 1

    return (
        {"issue_type": issue_types, "status": statuses, "custom_field": custom_fields, "group": groups},
        unresolvable_project_roles,
    )


def _resolve_many_from_full_list(client, names, list_path):
    """Fetch a small/medium "list everything" endpoint ONCE and match many names
    in memory, instead of one API call per name. issue_type/status/custom_field
    can have hundreds of names to check (a single field configuration commonly
    has 500+ fields) - calling find_X per name would be hundreds of HTTP round
    trips and risks tripping rate limits or transient connection resets.
    """
    items = client.get(list_path)
    by_name = {}
    for item in items:
        item_name = (item.get("name") or "").strip().lower()
        if item_name:
            by_name.setdefault(item_name, item)

    result = {}
    for name in names:
        item = by_name.get(name.strip().lower())
        result[name] = {"status": "matched", "id": item["id"]} if item else {"status": "missing"}
    return result


BATCHED_REFERENCE_LIST_PATHS = {
    "issue_type": "/rest/api/3/issuetype",
    "status": "/rest/api/3/status",
    "custom_field": "/rest/api/3/field",
}


def resolve_all(client, export):
    """Resolve every distinct name in the export against the target instance.
    Returns {"creatable": {...}, "references": {...}, "unresolvable_project_roles": N}.
    """
    creatable_names = collect_creatable_names(export)
    reference_names, unresolvable_project_roles = collect_reference_names(export)
    all_creatable_resolvers = {**SCHEME_RESOLVERS, **ENTITY_RESOLVERS}

    references = {}
    for type_key, names in reference_names.items():
        if type_key in BATCHED_REFERENCE_LIST_PATHS:
            references[type_key] = _resolve_many_from_full_list(
                client, sorted(names), BATCHED_REFERENCE_LIST_PATHS[type_key]
            )
        else:
            references[type_key] = {name: REFERENCE_RESOLVERS[type_key](client, name) for name in sorted(names)}

    return {
        "creatable": {
            type_key: {name: all_creatable_resolvers[type_key](client, name) for name in sorted(names)}
            for type_key, names in creatable_names.items()
        },
        "references": references,
        "unresolvable_project_roles": unresolvable_project_roles,
    }
