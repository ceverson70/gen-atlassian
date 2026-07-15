#!/usr/bin/env python3
"""
Dry-run resolver for importing exported Jira schemes into a DIFFERENT target
instance. Reports what already exists on the target (matched by name) vs
what would need to be created, and flags anything that can't be resolved at
all (missing references the tool won't auto-create).

This does NOT create or modify anything on the target instance yet - it's a
read-only report so you can see exactly what an import would do first.

Non-interactive flag (for scripting/testing):
  --export-dir output/<timestamp>   skip the export-folder picker
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lib.import_resolver import load_export, resolve_all
from lib.setup import get_client

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")


def list_export_runs():
    if not os.path.isdir(OUTPUT_DIR):
        return []
    return sorted(
        d
        for d in os.listdir(OUTPUT_DIR)
        if os.path.isdir(os.path.join(OUTPUT_DIR, d)) and not d.startswith("import-plan")
    )


def prompt_for_export_run():
    runs = list_export_runs()
    if not runs:
        raise SystemExit(f"No export runs found in {OUTPUT_DIR}. Run an export first.")
    print("\nWhich export do you want to import?")
    for i, r in enumerate(runs, 1):
        print(f"  {i}) {r}")
    choice = input("> ").strip()
    if choice.isdigit() and 1 <= int(choice) <= len(runs):
        return os.path.join(OUTPUT_DIR, runs[int(choice) - 1])
    raise SystemExit("Invalid choice.")


def print_report(report):
    print("\n=== Creatable entities (would create on target if missing) ===")
    for type_key, results in report["creatable"].items():
        if not results:
            continue
        print(f"\n  {type_key}:")
        for name, result in results.items():
            status = "MATCHED (would reuse)" if result["status"] == "matched" else "MISSING (would create)"
            print(f"    {name}: {status}")

    print("\n=== Non-creatable references (must already exist on target) ===")
    for type_key, results in report["references"].items():
        if not results:
            continue
        print(f"\n  {type_key}:")
        for name, result in results.items():
            status = "MATCHED" if result["status"] == "matched" else "MISSING - cannot proceed"
            print(f"    {name}: {status}")

    if report["unresolvable_project_roles"]:
        print(
            f"\nNOTE: {report['unresolvable_project_roles']} project-role permission holder(s) "
            "reference a role by ID only - this export doesn't capture the role's NAME, so these "
            "can't be matched against the target instance. Re-export after the exporter captures "
            "role names, or resolve these permission holders manually before importing."
        )

    missing_references = any(
        r["status"] != "matched" for results in report["references"].values() for r in results.values()
    )
    print("\n" + "=" * 60)
    if missing_references or report["unresolvable_project_roles"]:
        print("BLOCKED: one or more required references are missing (or unresolvable) on the target instance.")
    else:
        print("All required references exist on the target instance. Nothing was created - report only.")


def main(client=None, argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--export-dir", help="Path to a specific output/<timestamp> export folder")
    args = parser.parse_args(argv)

    if client is None:
        client = get_client()

    run_dir = args.export_dir or prompt_for_export_run()
    print(f"\nResolving export at {run_dir} against {client.host} ...")

    export = load_export(run_dir)
    report = resolve_all(client, export)

    print_report(report)

    target_slug = re.sub(r"[^a-zA-Z0-9]+", "-", client.host).strip("-").lower()
    plan_dir = os.path.join(run_dir, f"import-plan-{target_slug}")
    os.makedirs(plan_dir, exist_ok=True)
    plan_path = os.path.join(plan_dir, "resolution.json")
    with open(plan_path, "w") as f:
        json.dump(report, f, indent=2)
    print(f"\nWrote {plan_path}")


if __name__ == "__main__":
    main()
