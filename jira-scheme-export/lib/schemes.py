"""Fetch each scheme type for a set of resolved projects.

Each fetch_* function takes (client, projects) where projects is a list of
{id, key, name} dicts, and returns {project_key: <scheme data or None>}.
"""
from .projects import batch, DEFAULT_BATCH_SIZE, WORKFLOW_BATCH_SIZE


def _by_project_key(projects):
    return {p["id"]: p["key"] for p in projects}


def fetch_workflow_scheme(client, projects):
    id_to_key = _by_project_key(projects)
    result = {}
    for chunk in batch(projects, WORKFLOW_BATCH_SIZE):
        ids = [p["id"] for p in chunk]
        data = client.get("/rest/api/3/workflowscheme/project", {"projectId": ids})
        for assoc in data.get("values", []):
            scheme = assoc["workflowScheme"]
            for pid in assoc.get("projectIds", []):
                if pid in id_to_key:
                    result[id_to_key[pid]] = scheme
    for p in projects:
        result.setdefault(p["key"], None)
    return result


def _fetch_project_scheme_container(client, path, projects, scheme_field):
    """Shared logic for issue type / issue type screen / field config schemes."""
    id_to_key = _by_project_key(projects)
    result = {}
    schemes_by_id = {}
    for chunk in batch(projects, DEFAULT_BATCH_SIZE):
        ids = [p["id"] for p in chunk]
        values = client.get_all_pages(path, {"projectId": ids})
        for assoc in values:
            scheme = assoc.get(scheme_field)
            for pid in assoc.get("projectIds", []):
                pid = str(pid)
                if pid in id_to_key:
                    result[id_to_key[pid]] = scheme
                    if scheme:
                        schemes_by_id[scheme["id"]] = scheme
    for p in projects:
        result.setdefault(p["key"], None)
    return result, schemes_by_id


def fetch_issue_type_scheme(client, projects):
    result, schemes_by_id = _fetch_project_scheme_container(
        client, "/rest/api/3/issuetypescheme/project", projects, "issueTypeScheme"
    )
    mappings = {}
    for chunk in batch(list(schemes_by_id.keys()), DEFAULT_BATCH_SIZE):
        for m in client.get_all_pages("/rest/api/3/issuetypescheme/mapping", {"issueTypeSchemeId": chunk}):
            mappings.setdefault(m["issueTypeSchemeId"], []).append(m["issueTypeId"])
    for scheme_id, scheme in schemes_by_id.items():
        scheme["issueTypeIds"] = mappings.get(scheme_id, [])
    return result


def fetch_issue_type_screen_scheme(client, projects):
    result, schemes_by_id = _fetch_project_scheme_container(
        client, "/rest/api/3/issuetypescreenscheme/project", projects, "issueTypeScreenScheme"
    )
    mappings = {}
    for chunk in batch(list(schemes_by_id.keys()), DEFAULT_BATCH_SIZE):
        for m in client.get_all_pages(
            "/rest/api/3/issuetypescreenscheme/mapping", {"issueTypeScreenSchemeId": chunk}
        ):
            mappings.setdefault(m["issueTypeScreenSchemeId"], []).append(
                {"issueTypeId": m.get("issueTypeId"), "screenSchemeId": m.get("screenSchemeId")}
            )
    for scheme_id, scheme in schemes_by_id.items():
        scheme["issueTypeMappings"] = mappings.get(scheme_id, [])
    return result


def fetch_field_configuration_scheme(client, projects):
    result, schemes_by_id = _fetch_project_scheme_container(
        client, "/rest/api/3/fieldconfigurationscheme/project", projects, "fieldConfigurationScheme"
    )
    mappings = {}
    for chunk in batch(list(schemes_by_id.keys()), DEFAULT_BATCH_SIZE):
        for m in client.get_all_pages(
            "/rest/api/3/fieldconfigurationscheme/mapping", {"fieldConfigurationSchemeId": chunk}
        ):
            mappings.setdefault(m["fieldConfigurationSchemeId"], []).append(
                {"issueTypeId": m.get("issueTypeId"), "fieldConfigurationId": m.get("fieldConfigurationId")}
            )
    for scheme_id, scheme in schemes_by_id.items():
        scheme["issueTypeMappings"] = mappings.get(scheme_id, [])
    return result


def _fetch_per_project(client, path_template, projects, params=None):
    from .jira_client import JiraError

    result = {}
    for p in projects:
        try:
            result[p["key"]] = client.get(path_template.format(projectKeyOrId=p["key"]), params)
        except JiraError as e:
            if e.status == 404:
                result[p["key"]] = None
            else:
                raise
    return result


def fetch_permission_scheme(client, projects):
    return _fetch_per_project(
        client, "/rest/api/3/project/{projectKeyOrId}/permissionscheme", projects, {"expand": "all"}
    )


def fetch_notification_scheme(client, projects):
    return _fetch_per_project(
        client, "/rest/api/3/project/{projectKeyOrId}/notificationscheme", projects, {"expand": "all"}
    )


def fetch_issue_security_scheme(client, projects):
    return _fetch_per_project(client, "/rest/api/3/project/{projectKeyOrId}/issuesecuritylevelscheme", projects)


SCHEME_TYPES = {
    "1": ("Workflow scheme", "workflow_scheme", fetch_workflow_scheme),
    "2": ("Issue type scheme", "issue_type_scheme", fetch_issue_type_scheme),
    "3": ("Issue type screen scheme", "issue_type_screen_scheme", fetch_issue_type_screen_scheme),
    "4": ("Field configuration scheme", "field_configuration_scheme", fetch_field_configuration_scheme),
    "5": ("Permission scheme", "permission_scheme", fetch_permission_scheme),
    "6": ("Notification scheme", "notification_scheme", fetch_notification_scheme),
    "7": ("Issue security level scheme", "issue_security_scheme", fetch_issue_security_scheme),
}

NAME_ALIASES = {
    "workflow": "1",
    "issuetype": "2",
    "issue_type": "2",
    "issuetypescreen": "3",
    "issue_type_screen": "3",
    "fieldconfig": "4",
    "field_configuration": "4",
    "permission": "5",
    "notification": "6",
    "issuesecurity": "7",
    "issue_security": "7",
}
