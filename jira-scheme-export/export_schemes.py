#!/usr/bin/env python3
"""
Export Jira project schemes (workflow, issue type, issue type screen,
field configuration, permission, notification, issue security level).

Run with no arguments for an interactive walkthrough (asks for projects,
then which schemes to export). Credentials are picked up automatically
from JIRA_HOST/JIRA_USERNAME/JIRA_API_TOKEN env vars, a saved local
config, or a guided one-time setup wizard.

Non-interactive flags (for scripting/testing):
  --projects "RHELTEST OTHERPROJ"
  --projects-csv path/to/file.csv
  --schemes workflow,permission,notification   (or "all")
  --yes           skip the project confirmation prompt
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lib.projects import parse_project_input, resolve_projects
from lib.reference_names import load_field_names, load_issue_type_names
from lib.schemes import SCHEME_TYPES, NAME_ALIASES
from lib.setup import get_client

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")


def prompt_for_projects():
    raw = input(
        "\nWhich project(s)? Enter key(s)/name(s) separated by spaces, "
        "or a path to a CSV file:\n> "
    )
    return parse_project_input(raw)


def prompt_for_schemes():
    print("\nWhich schemes do you need?")
    for num, (label, _, _) in SCHEME_TYPES.items():
        print(f"  {num}) {label}")
    print("  all) All of the above")
    raw = input("> ").strip().lower()
    return parse_scheme_selection(raw)


def slugify(name):
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", (name or "").strip()).strip("-").lower()
    return slug


def _entity_filename(key, name):
    slug = slugify(name)
    return f"{key}-{slug}.json" if slug else f"{key}.json"


def _write_entity(run_dir, subdir, filename, obj):
    type_dir = os.path.join(run_dir, subdir)
    os.makedirs(type_dir, exist_ok=True)
    with open(os.path.join(type_dir, filename), "w") as f:
        json.dump(obj, f, indent=2)


def _add_ref(refs, key, ref):
    """Append ref to refs[key], deduplicated by ref['id'] (multiple issue types often
    map to the same target, which would otherwise add the same back-reference repeatedly).
    """
    bucket = refs.setdefault(key, {})
    bucket[ref["id"]] = ref


def annotate_issue_type_names(field_name, data, issue_type_names):
    """Scheme APIs only give us issue type IDs, which won't mean anything on a
    different Jira instance. Add the source-instance issue type NAME alongside
    each ID reference so a future import can match by name instead.
    """

    def name_for(issue_type_id):
        if issue_type_id == "default":
            return None
        return issue_type_names.get(issue_type_id)

    if field_name == "workflow_scheme":
        mappings = data.get("issueTypeMappings", {})
        data["issueTypeNames"] = {tid: name_for(tid) for tid in mappings}
    elif field_name in ("issue_type_screen_scheme", "field_configuration_scheme"):
        for mapping in data.get("issueTypeMappings", []):
            mapping["issueTypeName"] = name_for(mapping.get("issueTypeId"))
    elif field_name == "issue_type_scheme":
        data["issueTypes"] = [
            {"id": tid, "name": issue_type_names.get(tid)} for tid in data.get("issueTypeIds", [])
        ]
    return data


def fetch_and_write_deep_entities(client, run_dir, scheme_records):
    """Follow references from scheme containers down to the actual workflows,
    screen schemes/screens, and field configurations they point at, writing each
    as its own deduped, cross-referenced file. Returns {subdir: count_written}.
    """
    deep_counts = {}

    workflow_scheme_records = scheme_records.get("workflow_scheme") or {}
    if workflow_scheme_records:
        from lib.deep_workflows import fetch_workflows

        name_refs = {}
        for scheme_id, record in workflow_scheme_records.items():
            scheme_ref = {"id": scheme_id, "name": record["data"].get("name")}
            wf_names = set(record["data"].get("issueTypeMappings", {}).values())
            default_wf = record["data"].get("defaultWorkflow")
            if default_wf:
                wf_names.add(default_wf)
            for wf_name in wf_names:
                _add_ref(name_refs, wf_name, scheme_ref)

        if name_refs:
            print("  Workflows (behind workflow scheme)...")
            workflows_by_name = fetch_workflows(client, list(name_refs.keys()))
            for wf_name, wf_obj in workflows_by_name.items():
                out = dict(wf_obj)
                out["_referencedByWorkflowSchemes"] = list(name_refs.get(wf_name, {}).values())
                filename = f"{slugify(wf_name) or 'workflow'}.json"
                _write_entity(run_dir, os.path.join("schemes", "workflow_scheme", "workflows"), filename, out)
            deep_counts["schemes/workflow_scheme/workflows"] = len(workflows_by_name)

    screen_scheme_container_records = scheme_records.get("issue_type_screen_scheme") or {}
    if screen_scheme_container_records:
        from lib.deep_screens import fetch_screen_schemes_and_screens

        # Screen scheme/screen IDs come back as ints from their own endpoints but as
        # strings from the mapping endpoints - normalize everything to str for lookups.
        screen_scheme_refs = {}
        for scheme_id, record in screen_scheme_container_records.items():
            owner_ref = {"id": scheme_id, "name": record["data"].get("name")}
            for mapping in record["data"].get("issueTypeMappings", []):
                ss_id = mapping.get("screenSchemeId")
                if ss_id is not None:
                    _add_ref(screen_scheme_refs, str(ss_id), owner_ref)

        if screen_scheme_refs:
            print("  Screen schemes + screens (behind issue type screen scheme)...")
            screen_schemes_by_id, screens_by_id = fetch_screen_schemes_and_screens(
                client, list(screen_scheme_refs.keys())
            )

            screen_refs = {}
            for ss_id, screen_scheme in screen_schemes_by_id.items():
                ss_ref = {"id": str(ss_id), "name": screen_scheme.get("name")}
                for screen_id in screen_scheme.get("screens", {}).values():
                    _add_ref(screen_refs, str(screen_id), ss_ref)

            for ss_id, screen_scheme in screen_schemes_by_id.items():
                out = dict(screen_scheme)
                out["_referencedByIssueTypeScreenSchemes"] = list(screen_scheme_refs.get(str(ss_id), {}).values())
                _write_entity(
                    run_dir,
                    os.path.join("schemes", "issue_type_screen_scheme", "screen_schemes"),
                    _entity_filename(ss_id, screen_scheme.get("name")),
                    out,
                )

            for screen_id, screen in screens_by_id.items():
                out = dict(screen)
                out["_referencedByScreenSchemes"] = list(screen_refs.get(str(screen_id), {}).values())
                _write_entity(
                    run_dir,
                    os.path.join("schemes", "issue_type_screen_scheme", "screens"),
                    _entity_filename(screen_id, screen.get("name")),
                    out,
                )

            deep_counts["schemes/issue_type_screen_scheme/screen_schemes"] = len(screen_schemes_by_id)
            deep_counts["schemes/issue_type_screen_scheme/screens"] = len(screens_by_id)

    field_config_scheme_records = scheme_records.get("field_configuration_scheme") or {}
    if field_config_scheme_records:
        from lib.deep_field_configs import fetch_field_configurations

        fc_refs = {}
        for scheme_id, record in field_config_scheme_records.items():
            owner_ref = {"id": scheme_id, "name": record["data"].get("name")}
            for mapping in record["data"].get("issueTypeMappings", []):
                fc_id = mapping.get("fieldConfigurationId")
                if fc_id is not None:
                    _add_ref(fc_refs, str(fc_id), owner_ref)

        if fc_refs:
            print("  Field configurations (behind field configuration scheme)...")
            field_names = load_field_names(client)
            fcs_by_id = fetch_field_configurations(client, list(fc_refs.keys()))
            for fc_id, fc in fcs_by_id.items():
                out = dict(fc)
                for field_item in out.get("fields", []):
                    field_item["name"] = field_names.get(field_item.get("id"))
                out["_referencedByFieldConfigurationSchemes"] = list(fc_refs.get(fc_id, {}).values())
                _write_entity(
                    run_dir,
                    os.path.join("schemes", "field_configuration_scheme", "field_configurations"),
                    _entity_filename(fc_id, fc.get("name")),
                    out,
                )
            deep_counts["schemes/field_configuration_scheme/field_configurations"] = len(fcs_by_id)

    return deep_counts


def parse_scheme_selection(raw):
    raw = raw.strip().lower()
    if raw in ("", "all"):
        return list(SCHEME_TYPES.keys())
    tokens = [t.strip() for t in raw.replace(",", " ").split() if t.strip()]
    selected = []
    for t in tokens:
        if t in SCHEME_TYPES:
            selected.append(t)
        elif t in NAME_ALIASES:
            selected.append(NAME_ALIASES[t])
        else:
            print(f"  (ignoring unrecognized scheme '{t}')")
    return selected or list(SCHEME_TYPES.keys())


def main(client=None, argv=None):
    """Run the export flow. `client` lets a caller (e.g. jira_schemes.py) supply an
    already-authenticated client instead of prompting again; `argv` lets a caller
    pass an explicit (possibly empty) argument list instead of parsing sys.argv.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--projects", help="Space-separated project keys/names")
    parser.add_argument("--projects-csv", help="Path to a CSV of project keys/names")
    parser.add_argument("--schemes", help="Comma-separated scheme names, or 'all'")
    parser.add_argument("--yes", action="store_true", help="Skip the project confirmation prompt")
    args = parser.parse_args(argv)

    if client is None:
        client = get_client()

    if args.projects_csv:
        tokens = parse_project_input(args.projects_csv)
    elif args.projects:
        tokens = parse_project_input(args.projects)
    else:
        tokens = prompt_for_projects()

    if not tokens:
        print("No projects given. Exiting.")
        return

    projects = resolve_projects(client, tokens, auto_confirm=args.yes)

    if args.schemes:
        selected = parse_scheme_selection(args.schemes)
    else:
        selected = prompt_for_schemes()

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = os.path.join(OUTPUT_DIR, timestamp)
    os.makedirs(run_dir, exist_ok=True)

    # project_schemes[project_key][field_name] = {"id": ..., "name": ..., "file": ...} or None
    project_schemes = {p["key"]: {} for p in projects}
    project_by_key = {p["key"]: p for p in projects}
    # scheme_records[field_name][scheme_id] = {"data": ..., "projects": [project refs]}
    scheme_records = {}

    print("\nFetching schemes...")
    for num in selected:
        label, field_name, fetch_fn = SCHEME_TYPES[num]
        print(f"  {label}...")
        data_by_project = fetch_fn(client, projects)
        records = scheme_records.setdefault(field_name, {})

        for key, data in data_by_project.items():
            if data is None:
                project_schemes[key][field_name] = None
                continue

            raw_id = data.get("id")
            if raw_id is not None:
                scheme_id = str(raw_id)
            else:
                import hashlib, json as _json
                _slug = slugify(data.get("name", "")) or "unnamed"
                _hash = hashlib.sha1(_json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()[:8]
                scheme_id = f"default-{_slug}-{_hash}"
            record = records.setdefault(scheme_id, {"data": data, "projects": []})
            record["projects"].append(
                {"id": project_by_key[key]["id"], "key": key, "name": project_by_key[key]["name"]}
            )
            project_schemes[key][field_name] = {"id": scheme_id, "name": data.get("name")}

    # Write scheme files, each annotated with the projects that use it, and fill in
    # the filename on each project's reference so projects.json points at the right file.
    issue_type_annotated_types = {
        "workflow_scheme",
        "issue_type_scheme",
        "issue_type_screen_scheme",
        "field_configuration_scheme",
    }
    issue_type_names = None
    if issue_type_annotated_types & set(scheme_records):
        issue_type_names = load_issue_type_names(client)

    for field_name, records in scheme_records.items():
        if not records:
            continue
        for scheme_id, record in records.items():
            filename = _entity_filename(scheme_id, record["data"].get("name"))
            out = dict(record["data"])
            if field_name in issue_type_annotated_types:
                out = annotate_issue_type_names(field_name, out, issue_type_names)
            out["_usedByProjects"] = record["projects"]
            _write_entity(run_dir, os.path.join("schemes", field_name), filename, out)
            for proj_ref in record["projects"]:
                project_schemes[proj_ref["key"]][field_name]["file"] = f"schemes/{field_name}/{filename}"

    print("\nFetching referenced workflows/screens/field configurations...")
    deep_counts = fetch_and_write_deep_entities(client, run_dir, scheme_records)

    projects_manifest = [
        {**p, "schemes": project_schemes[p["key"]]} for p in projects
    ]
    with open(os.path.join(run_dir, "projects.json"), "w") as f:
        json.dump(projects_manifest, f, indent=2)

    print(f"\nWrote {run_dir}/projects.json")
    for field_name, records in scheme_records.items():
        if records:
            print(f"Wrote {len(records)} unique file(s) to {run_dir}/schemes/{field_name}/")
    for subdir, count in deep_counts.items():
        print(f"Wrote {count} unique file(s) to {run_dir}/{subdir}/")

    print("\nSummary:")
    for p in projects:
        print(f"\n{p['key']} - {p['name']}")
        for num in selected:
            label, field_name, _ = SCHEME_TYPES[num]
            scheme_ref = project_schemes[p["key"]].get(field_name)
            if scheme_ref is None:
                print(f"  {label}: (none)")
            else:
                print(f"  {label}: {scheme_ref['name']} (id={scheme_ref['id']})")


if __name__ == "__main__":
    main()
