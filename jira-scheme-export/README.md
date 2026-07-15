# Jira Project Scheme Export/Import

Exports a project's Jira schemes (workflow, issue type, issue type screen,
field configuration, permission, notification, issue security level) to
JSON, and can check whether that configuration already exists (by name) on
a different target Jira instance before importing it there.

## Requirements

Python 3 (stdlib only, no packages to install).

## Setup

You need a personal Atlassian API token. If you don't have one:
https://id.atlassian.com/manage-profile/security/api-tokens

Note: an Atlassian API token is tied to your *account*, not a specific
site — the same email+token works against any Jira Cloud instance your
account can access (e.g. both a prod and a stage site).

You don't need to do anything else ahead of time — just run a script.
First run against a given instance:
- If `JIRA_HOST` / `JIRA_USERNAME` / `JIRA_API_TOKEN` are already set as env vars (and `JIRA_HOST` matches, if you gave one), they're used automatically.
- Otherwise you'll be walked through entering the site, email, and token. It's validated live and, if you agree, saved to `~/.config/jira-scheme-export/profiles.json` (keyed by host) so you're not asked again for that instance. Multiple instances can have saved profiles at once - useful since export and import usually target different instances.

## Usage

**Recommended: the front door** picks import or export, then which saved (or new) instance to use for that operation:

```
python3 jira_schemes.py
```

**Export directly:**

```
python3 export_schemes.py
```

You'll be asked for:
1. Project key(s)/name(s) separated by spaces (e.g. `RHELTEST` or `RHELTEST OTHERPROJ`), or a path to a CSV file with a `project`/`key` column.
2. Which schemes you need (pick numbers, or `all`).

Output lands in `output/<timestamp>/`:

```
output/<timestamp>/
  projects.json                        # each project + which scheme (id, name, file) it uses per type
  schemes/
    workflow_scheme/
      <id>-<name-slug>.json            # the scheme itself: issue type -> workflow NAME mapping
      workflows/<name-slug>.json       # the actual workflows (statuses, transitions) it points at
    issue_type_scheme/
      <id>-<name-slug>.json
    issue_type_screen_scheme/
      <id>-<name-slug>.json            # issue type -> screen scheme ID mapping
      screen_schemes/<id>-<name-slug>.json   # the actual screen schemes (operation -> screen ID map)
      screens/<id>-<name-slug>.json          # the actual screens (tabs + fields)
    field_configuration_scheme/
      <id>-<name-slug>.json            # issue type -> field configuration ID mapping
      field_configurations/<id>-<name-slug>.json  # the actual field configs (real field list)
    permission_scheme/<id>-<name-slug>.json
    notification_scheme/<id>-<name-slug>.json
    issue_security_scheme/<id>-<name-slug>.json
```

**A "scheme" is only a mapping, not the real content.** A workflow scheme maps issue types to workflow *names* — it doesn't contain the workflow itself (statuses, transitions). Same idea for issue type screen schemes (map issue types to a screen scheme ID) and field configuration schemes (map issue types to a field configuration ID). One scheme commonly references *multiple* distinct workflows/screen schemes/field configurations, so each of those three scheme types has its deep entities nested directly beneath it (e.g. `schemes/workflow_scheme/workflows/`) — both the scheme and what it references are kept, since they're distinct and both needed.

Schemes and their deep entities are deduplicated by ID — if two exported projects share the same permission scheme, or two scheme containers reference the same workflow, it's written to disk once. Every file also carries a back-reference list (`_usedByProjects` on scheme files, `_referencedBy...` on deep entity files) so opening any single file tells you what uses it, without cross-referencing `projects.json`.

Non-interactive (for scripting):

```
python3 export_schemes.py --projects RHELTEST --schemes all --yes
python3 export_schemes.py --projects-csv projects.csv --schemes workflow,permission
```

**Import (dry-run only, for now):**

```
python3 import_schemes.py --export-dir output/<timestamp>
```

Picks (or is given) an export folder and a target instance, then checks every entity referenced in that export against the target **by name** (IDs never match across instances) and reports:
- **Creatable entities** (project, workflow, screen, screen scheme, field configuration, and all 7 scheme containers) — `MATCHED (would reuse)` or `MISSING (would create)`.
- **Non-creatable references** (issue types, statuses, groups, custom fields) — `MATCHED` or `MISSING - cannot proceed`, since the tool won't guess or silently stub these out.

This is **read-only** — it doesn't create or change anything on the target instance yet. It writes a `resolution.json` report under `output/<timestamp>/import-plan-<target-host>/` for a future creation step to consume.

**Known limitation:** permission scheme holders of type `projectRole` are only captured by ID in the export (no name), so those can't be matched against a target instance yet — the report flags how many of these show up as unresolvable rather than guessing.

## Notes

- All of these APIs require *Administer Jira* — you must be a Jira admin to use this, on whichever instance you're pointed at.
- Ambiguous project names show a numbered list to pick from rather than guessing.
- Name matching always falls back to an unfiltered full list before reporting "missing" — several Jira list endpoints only offer fuzzy/partial server-side filtering, which isn't safe to trust as a complete match on its own.
- **Actually creating things on the target instance (the next step after the dry-run report) is not built yet — export and the dry-run resolver only.**
- Testing status on `lib/resolve_schemes.py`: two bugs (unreliable fuzzy filter, missing whitespace-strip) were found and fixed via live runs against stage. A third bug (the three global scheme-list endpoints return flat objects, not the nested shape their project-scoped counterparts return) was found the same way, but the fix has so far **only been verified with an offline mock**, not re-confirmed against a live instance.
