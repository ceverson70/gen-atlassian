"""Resolve "reference" objects (issue types, statuses, groups, project roles,
custom fields) on a target Jira Cloud instance by exact (case-insensitive)
name, since IDs never match across instances.

Each resolver takes (client, name) and returns:
    {"status": "matched", "id": <target_id>}
or
    {"status": "missing"}
"""
from .name_match import find_by_name


def find_issue_type(client, name):
    """Look up an issue type on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.
    """
    issue_types = client.get("/rest/api/3/issuetype")
    needle = name.strip().lower()
    for issue_type in issue_types:
        if issue_type.get("name", "").strip().lower() == needle:
            return {"status": "matched", "id": issue_type["id"]}
    return {"status": "missing"}


def find_status(client, name):
    """Look up a status on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.
    """
    statuses = client.get("/rest/api/3/status")
    needle = name.strip().lower()
    for status in statuses:
        if status.get("name", "").strip().lower() == needle:
            return {"status": "matched", "id": status["id"]}
    return {"status": "missing"}


def find_group(client, name):
    """Look up a group on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.
    """
    groups = client.get_all_pages(
        "/rest/api/3/group/bulk", {"groupName": [name]}
    )
    needle = name.strip().lower()
    for group in groups:
        if group.get("name", "").strip().lower() == needle:
            return {"status": "matched", "id": group["groupId"]}
    return {"status": "missing"}


def find_project_role(client, name):
    """Look up a project role on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.
    """
    roles = client.get("/rest/api/3/role")
    needle = name.strip().lower()
    for role in roles:
        if role.get("name", "").strip().lower() == needle:
            return {"status": "matched", "id": role["id"]}
    return {"status": "missing"}


def find_custom_field(client, name):
    """Look up a custom field on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.
    """
    # `query` is a fuzzy substring filter - fall back to the full field list
    # (all types, not just "custom") before concluding "missing", same
    # reasoning as lib/resolve_schemes.py and lib/resolve_entities.py.
    item = find_by_name(
        client,
        "/rest/api/3/field/search",
        name,
        lambda f: f.get("name"),
        filter_param="query",
        extra_params={"type": ["custom"]},
    )
    if item is None:
        item = find_by_name(client, "/rest/api/3/field/search", name, lambda f: f.get("name"))
    return {"status": "matched", "id": item["id"]} if item else {"status": "missing"}


RESOLVERS = {
    "issue_type": find_issue_type,
    "status": find_status,
    "group": find_group,
    "project_role": find_project_role,
    "custom_field": find_custom_field,
}
