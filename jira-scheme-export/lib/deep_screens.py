"""Fetch full screen scheme -> screen -> tab -> field detail for a set of screen scheme IDs."""
from .projects import batch, DEFAULT_BATCH_SIZE


def fetch_screen_schemes_and_screens(client, screen_scheme_ids):
    """Fetch full screen scheme + screen + tab + field detail for a set of screen scheme IDs.

    Returns (screen_schemes_by_id, screens_by_id):
      - screen_schemes_by_id: {screen_scheme_id: screen_scheme_object} (as returned by the API)
      - screens_by_id: {screen_id: screen_object} where each screen_object has an added
        "tabs" key: a list of tab objects, each tab object has an added "fields" key
        (list of field objects from the tabs/{tabId}/fields endpoint)

    Dedupes screen_scheme_ids first. Collects all distinct screen IDs referenced across
    all fetched screen schemes' "screens" maps, then fetches each screen's name (batched)
    and its tabs/fields (one call per screen, one call per tab - these aren't batchable).
    """
    screen_scheme_ids = list(dict.fromkeys(screen_scheme_ids))

    screen_schemes_by_id = {}
    for chunk in batch(screen_scheme_ids, DEFAULT_BATCH_SIZE):
        for scheme in client.get_all_pages("/rest/api/3/screenscheme", {"id": chunk}):
            screen_schemes_by_id[scheme["id"]] = scheme

    screen_ids = []
    seen_screen_ids = set()
    for scheme in screen_schemes_by_id.values():
        for screen_id in scheme.get("screens", {}).values():
            if screen_id not in seen_screen_ids:
                seen_screen_ids.add(screen_id)
                screen_ids.append(screen_id)

    screens_by_id = {}
    for chunk in batch(screen_ids, DEFAULT_BATCH_SIZE):
        for screen in client.get_all_pages("/rest/api/3/screens", {"id": chunk}):
            screens_by_id[screen["id"]] = screen

    for screen_id, screen in screens_by_id.items():
        tabs = client.get(f"/rest/api/3/screens/{screen_id}/tabs")
        for tab in tabs:
            tab["fields"] = client.get(f"/rest/api/3/screens/{screen_id}/tabs/{tab['id']}/fields")
        screen["tabs"] = tabs

    return screen_schemes_by_id, screens_by_id
