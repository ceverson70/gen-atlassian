"""Shared exact-name-matching helpers for the resolve_* modules.

Several Jira Cloud "list" endpoints only offer fuzzy/substring server-side
filtering (queryString/query params), and at least two were confirmed - via
an offline mock reproduction plus a check against Atlassian's own docs - to
be unsafe to trust as a superset filter (list endpoints for issue type
schemes/issue type screen schemes are documented as excluding anything not
tied to a classic project, and fuzzy matching in general isn't guaranteed to
surface every exact match). A false "missing" here would make the import
tool CREATE A DUPLICATE of something that already exists, so every lookup
falls back to an unfiltered full-list scan before ever concluding "missing".
"""


def exact_match(items, name, get_name):
    needle = name.strip().lower()
    for item in items:
        item_name = (get_name(item) or "").strip().lower()
        if item_name == needle:
            return item
    return None


def find_by_name(client, path, name, get_name, filter_param=None, extra_params=None, values_key="values"):
    """List-and-filter with a safe fallback.

    If `filter_param` is given, try a server-side filtered call first (fast
    path for large instances). If that doesn't produce an exact match -
    including if the filter returns nothing at all - fall back to an
    unfiltered full list before concluding the item doesn't exist.

    Returns the matched raw item, or None.
    """
    base_params = dict(extra_params or {})

    if filter_param:
        filtered_params = dict(base_params)
        filtered_params[filter_param] = name
        match = exact_match(client.get_all_pages(path, filtered_params, values_key), name, get_name)
        if match is not None:
            return match

    return exact_match(client.get_all_pages(path, base_params, values_key), name, get_name)
