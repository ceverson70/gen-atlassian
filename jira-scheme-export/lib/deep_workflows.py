"""Fetch full workflow definitions (statuses, transitions) by workflow name.

Workflow schemes reference workflows by NAME (not ID) via issueTypeMappings,
so once we know the set of workflow names referenced by a workflow scheme,
we look up the full workflow definitions here.
"""
from .projects import batch

WORKFLOW_NAME_BATCH_SIZE = 50


def fetch_workflows(client, workflow_names):
    """Fetch full workflow definitions (statuses, transitions) for a set of workflow names.

    Returns {workflow_name: workflow_object}. Deduplicates the input names first.
    Batches requests since workflowName can be a large list (batch size 50).
    """
    names = list(dict.fromkeys(workflow_names))
    result = {}
    for chunk in batch(names, WORKFLOW_NAME_BATCH_SIZE):
        values = client.get_all_pages(
            "/rest/api/3/workflow/search",
            {"workflowName": chunk, "expand": "transitions,statuses"},
        )
        for value in values:
            name = value.get("id", {}).get("name")
            if name is not None:
                result[name] = value
    return result
