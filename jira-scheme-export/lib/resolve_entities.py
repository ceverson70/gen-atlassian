"""Resolve "deep entity" objects on a target Jira instance by exact name.

IDs never match across Jira Cloud instances, so when importing scheme
configuration onto a different target instance we must look up each
referenced deep entity (workflow, screen, screen scheme, field
configuration) by name to discover whether an equivalent already exists
there. All lookups use `find_by_name` (lib/name_match.py), which falls back
to an unfiltered full-list scan if a server-side fuzzy filter doesn't
produce an exact match, since a false "missing" here means creating an
unwanted duplicate on the target instance.
"""
from .name_match import find_by_name


def find_workflow(client, name):
    """Look up a workflow on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.
    """

    def get_name(item):
        return (item.get("id") or {}).get("name")

    item = find_by_name(
        client,
        "/rest/api/3/workflow/search",
        name,
        get_name,
        filter_param="workflowName",
    )
    return {"status": "matched", "id": item["id"]["entityId"]} if item else {"status": "missing"}


def find_screen(client, name):
    """Look up a screen on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.
    """
    item = find_by_name(
        client, "/rest/api/3/screens", name, lambda s: s.get("name"), filter_param="queryString"
    )
    return {"status": "matched", "id": item["id"]} if item else {"status": "missing"}


def find_screen_scheme(client, name):
    """Look up a screen scheme on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.
    """
    item = find_by_name(
        client, "/rest/api/3/screenscheme", name, lambda s: s.get("name"), filter_param="queryString"
    )
    return {"status": "matched", "id": item["id"]} if item else {"status": "missing"}


def find_field_configuration(client, name):
    """Look up a field configuration on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.
    """
    item = find_by_name(
        client, "/rest/api/3/fieldconfiguration", name, lambda fc: fc.get("name"), filter_param="query"
    )
    return {"status": "matched", "id": item["id"]} if item else {"status": "missing"}


RESOLVERS = {
    "workflow": find_workflow,
    "screen": find_screen,
    "screen_scheme": find_screen_scheme,
    "field_configuration": find_field_configuration,
}
