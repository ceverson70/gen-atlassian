"""Resolve source-instance IDs to names for references the scheme APIs only
give us as bare IDs (issue types, custom fields). Without the name, the import
resolver has no way to match these against a different target instance later,
since IDs never carry over across instances.
"""


def load_issue_type_names(client):
    """{issue_type_id: name} for every issue type on the source instance."""
    return {it["id"]: it["name"] for it in client.get("/rest/api/3/issuetype")}


def load_field_names(client):
    """{field_id: name} for every field (system + custom) on the source instance."""
    return {f["id"]: f["name"] for f in client.get("/rest/api/3/field")}
