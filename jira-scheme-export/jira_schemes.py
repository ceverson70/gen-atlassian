#!/usr/bin/env python3
"""
Front door for the Jira scheme export/import tool.

Asks what you want to do (export or import) and which Jira instance to use
for that operation, then hands off to the corresponding flow. Export and
import can target completely different instances in the same run - each
operation picks its own instance.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lib.setup import get_client, list_saved_hosts


def prompt_mode():
    while True:
        choice = input("Import or export? [export/import]: ").strip().lower()
        if choice in ("export", "e"):
            return "export"
        if choice in ("import", "i"):
            return "import"
        print("  Please type 'export' or 'import'.")


def prompt_instance():
    hosts = list_saved_hosts()
    if not hosts:
        return get_client()

    print("\nWhich Jira instance?")
    for i, host in enumerate(hosts, 1):
        print(f"  {i}) {host}")
    print(f"  {len(hosts) + 1}) A new instance")
    choice = input("> ").strip()

    if choice.isdigit() and 1 <= int(choice) <= len(hosts):
        return get_client(host_hint=hosts[int(choice) - 1])
    return get_client()


def main():
    mode = prompt_mode()
    print(f"\nWhich instance is this {mode.upper()} for?")
    client = prompt_instance()

    if mode == "export":
        import export_schemes

        export_schemes.main(client=client, argv=[])
    else:
        import import_schemes

        import_schemes.main(client=client, argv=[])


if __name__ == "__main__":
    main()
