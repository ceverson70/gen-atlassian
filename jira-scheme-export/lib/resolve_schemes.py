"""Resolve creatable scheme/container objects on a target Jira instance by exact name.

Since object IDs never match across Jira Cloud instances, the import flow needs to
check whether a same-named object already exists on the target instance before
attempting to create one. Each `find_X` function below uses `find_by_name`
(lib/name_match.py), which tries a fast server-side filter where one exists but
always falls back to an unfiltered full-list scan before concluding "missing" -
some of these filters (queryString on issue type schemes/issue type screen
schemes in particular) are documented as excluding results you'd expect a
superset filter to include, and a false "missing" here means creating an
unwanted duplicate.
"""
from .name_match import find_by_name


def find_project(client, name):
    """Look up a project on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.
    """
    item = find_by_name(
        client, "/rest/api/3/project/search", name, lambda p: p.get("name"), filter_param="query"
    )
    return {"status": "matched", "id": item["id"]} if item else {"status": "missing"}


def find_workflow_scheme(client, name):
    """Look up a workflow scheme on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.
    """
    item = find_by_name(client, "/rest/api/3/workflowscheme", name, lambda ws: ws.get("name"))
    return {"status": "matched", "id": item["id"]} if item else {"status": "missing"}


def find_issue_type_scheme(client, name):
    """Look up an issue type scheme on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.

    Note: GET /rest/api/3/issuetypescheme (this global list) returns FLAT
    IssueTypeScheme items ({id, name, description}) - unlike the project-scoped
    GET /rest/api/3/issuetypescheme/project, whose items nest the scheme under
    an "issueTypeScheme" key. Easy to conflate; confirmed via the OpenAPI schema
    (PageBeanIssueTypeScheme vs PageBeanIssueTypeSchemeProjects) after a false
    "missing" on a scheme that demonstrably existed.
    """
    item = find_by_name(
        client, "/rest/api/3/issuetypescheme", name, lambda item: item.get("name"), filter_param="queryString"
    )
    return {"status": "matched", "id": item["id"]} if item else {"status": "missing"}


def find_issue_type_screen_scheme(client, name):
    """Look up an issue type screen scheme on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.

    Note: same flat-shape gotcha as find_issue_type_scheme above - this global
    list returns flat IssueTypeScreenScheme items, not nested.
    """
    item = find_by_name(
        client,
        "/rest/api/3/issuetypescreenscheme",
        name,
        lambda item: item.get("name"),
        filter_param="queryString",
    )
    return {"status": "matched", "id": item["id"]} if item else {"status": "missing"}


def find_field_configuration_scheme(client, name):
    """Look up a field configuration scheme on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.

    Note: same flat-shape gotcha as find_issue_type_scheme above - this global
    list returns flat FieldConfigurationScheme items, not nested. No queryString
    filter exists on this endpoint either, so it's always a full unfiltered list.
    """
    item = find_by_name(client, "/rest/api/3/fieldconfigurationscheme", name, lambda item: item.get("name"))
    return {"status": "matched", "id": item["id"]} if item else {"status": "missing"}


def find_permission_scheme(client, name):
    """Look up a permission scheme on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.
    """
    data = client.get("/rest/api/3/permissionscheme")
    item = _exact_match_list(data.get("permissionSchemes", []), name)
    return {"status": "matched", "id": item["id"]} if item else {"status": "missing"}


def find_notification_scheme(client, name):
    """Look up a notification scheme on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.
    """
    item = find_by_name(client, "/rest/api/3/notificationscheme", name, lambda ns: ns.get("name"))
    return {"status": "matched", "id": item["id"]} if item else {"status": "missing"}


def find_issue_security_scheme(client, name):
    """Look up an issue security scheme on the target instance by exact (case-insensitive) name.

    Returns {"status": "matched", "id": <id>} or {"status": "missing"}.
    """
    data = client.get("/rest/api/3/issuesecurityschemes")
    item = _exact_match_list(data.get("issueSecuritySchemes", []), name)
    return {"status": "matched", "id": item["id"]} if item else {"status": "missing"}


def _exact_match_list(items, name):
    needle = name.strip().lower()
    for item in items:
        if item.get("name", "").strip().lower() == needle:
            return item
    return None


RESOLVERS = {
    "project": find_project,
    "workflow_scheme": find_workflow_scheme,
    "issue_type_scheme": find_issue_type_scheme,
    "issue_type_screen_scheme": find_issue_type_screen_scheme,
    "field_configuration_scheme": find_field_configuration_scheme,
    "permission_scheme": find_permission_scheme,
    "notification_scheme": find_notification_scheme,
    "issue_security_scheme": find_issue_security_scheme,
}
