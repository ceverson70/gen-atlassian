"""Resolve user-supplied project keys/names/CSV into confirmed project records."""
import csv
import os

from .jira_client import JiraError

WORKFLOW_BATCH_SIZE = 100
DEFAULT_BATCH_SIZE = 50


def parse_project_input(raw):
    """Turn raw user input into a list of tokens (keys/names/ids) to resolve.

    Accepts a path to a CSV file (column named 'project' or 'key', or the
    first column if no header matches), or a space-separated list of tokens.
    """
    raw = raw.strip()
    if raw and os.path.isfile(raw) and raw.lower().endswith(".csv"):
        tokens = []
        with open(raw, newline="") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames:
                col = next(
                    (c for c in reader.fieldnames if c.strip().lower() in ("project", "key", "project_key")),
                    reader.fieldnames[0],
                )
                for row in reader:
                    value = (row.get(col) or "").strip()
                    if value:
                        tokens.append(value)
        return tokens
    return [t for t in raw.split() if t]


def _search_by_name(client, token):
    data = client.get("/rest/api/3/project/search", {"query": token})
    matches = data.get("values", [])
    exact = [m for m in matches if m.get("name", "").lower() == token.lower()]
    return exact or matches


def resolve_project(client, token):
    """Resolve a single key/id/name to {id, key, name}. Prompts if ambiguous."""
    try:
        p = client.get(f"/rest/api/3/project/{token}")
        return {"id": p["id"], "key": p["key"], "name": p["name"]}
    except JiraError as e:
        if e.status != 404:
            raise

    matches = _search_by_name(client, token)
    if not matches:
        raise ValueError(f"No project found matching '{token}'")
    if len(matches) == 1:
        p = matches[0]
        return {"id": p["id"], "key": p["key"], "name": p["name"]}

    print(f"\nMultiple projects match '{token}':")
    for i, p in enumerate(matches, 1):
        print(f"  {i}) {p['key']} - {p['name']}")
    while True:
        choice = input(f"Pick 1-{len(matches)}: ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(matches):
            p = matches[int(choice) - 1]
            return {"id": p["id"], "key": p["key"], "name": p["name"]}


def resolve_projects(client, tokens, auto_confirm=False):
    """Resolve all tokens and confirm the list with the user before returning."""
    resolved = []
    for token in tokens:
        resolved.append(resolve_project(client, token))

    print("\nResolved projects:")
    for p in resolved:
        print(f"  {p['key']} (id={p['id']}) - {p['name']}")

    if not auto_confirm:
        answer = input("\nProceed with these projects? [Y/n]: ").strip().lower()
        if answer not in ("", "y", "yes"):
            raise SystemExit("Aborted by user.")

    return resolved


def batch(items, size):
    for i in range(0, len(items), size):
        yield items[i : i + size]
