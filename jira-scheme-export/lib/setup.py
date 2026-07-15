"""
Credential resolution for the scheme exporter/importer.

Supports multiple saved instance profiles (keyed by host), since import needs
credentials for a DIFFERENT Jira instance than export used in the same session.

Order of precedence for a given host:
  1. JIRA_HOST / JIRA_USERNAME / JIRA_API_TOKEN env vars, if JIRA_HOST matches
     (or no specific host was requested) - matches other scripts in this repo.
  2. Saved profile for that host in ~/.config/jira-scheme-export/profiles.json
  3. Interactive first-run wizard, which validates the token live and offers to save it
"""
import json
import os
import stat
import sys

from .jira_client import JiraClient, JiraError

DEFAULT_HOST = "https://redhat.atlassian.net"
CONFIG_DIR = os.path.expanduser("~/.config/jira-scheme-export")
PROFILES_PATH = os.path.join(CONFIG_DIR, "profiles.json")
LEGACY_CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
TOKEN_URL = "https://id.atlassian.com/manage-profile/security/api-tokens"


def _normalize_host(host):
    host = host.strip()
    if not host.startswith("http"):
        host = f"https://{host}"
    return host.rstrip("/")


def _load_profiles():
    if not os.path.exists(PROFILES_PATH) and os.path.exists(LEGACY_CONFIG_PATH):
        with open(LEGACY_CONFIG_PATH) as f:
            legacy = json.load(f)
        profiles = {legacy["host"]: legacy}
        _save_profiles(profiles)
        return profiles
    if not os.path.exists(PROFILES_PATH):
        return {}
    with open(PROFILES_PATH) as f:
        return json.load(f)


def _save_profiles(profiles):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(PROFILES_PATH, "w") as f:
        json.dump(profiles, f, indent=2)
    os.chmod(PROFILES_PATH, stat.S_IRUSR | stat.S_IWUSR)


def list_saved_hosts():
    """Return the list of hosts with saved credential profiles."""
    return list(_load_profiles().keys())


def _from_env(host_hint):
    host = os.environ.get("JIRA_HOST")
    username = os.environ.get("JIRA_USERNAME")
    token = os.environ.get("JIRA_API_TOKEN")
    if not (username and token):
        return None
    effective_host = host or host_hint or DEFAULT_HOST
    if host_hint and host and _normalize_host(host) != _normalize_host(host_hint):
        return None
    return {"host": _normalize_host(effective_host), "username": username, "token": token}


def _from_saved_profile(host_hint):
    profiles = _load_profiles()
    if host_hint:
        return profiles.get(_normalize_host(host_hint))
    if len(profiles) == 1:
        return next(iter(profiles.values()))
    return None


def _validate(creds):
    client = JiraClient(creds["host"], creds["username"], creds["token"])
    me = client.get("/rest/api/3/myself")
    return client, me


def _run_wizard(host_hint=None):
    if not sys.stdin.isatty():
        raise SystemExit(
            "No valid Jira credentials found, and this isn't an interactive terminal "
            "to run the setup wizard in. Set JIRA_USERNAME and JIRA_API_TOKEN env vars, "
            f"or run this script directly in a terminal.\nGet a token at: {TOKEN_URL}"
        )
    print("No saved credentials for this instance. Let's set them up (one time only).\n")
    if host_hint:
        host = _normalize_host(host_hint)
        print(f"Jira site: {host}")
    else:
        host = _normalize_host(input(f"Jira site URL [{DEFAULT_HOST}]: ").strip() or DEFAULT_HOST)

    print("\nYou'll need an Atlassian API token tied to your account.")
    print(f"If you don't have one yet, create it here: {TOKEN_URL}")
    print("(Name it something like 'jira-scheme-export', copy it immediately - it's shown only once.)\n")

    while True:
        username = input("Your Atlassian account email: ").strip()
        token = input("API token: ").strip()
        creds = {"host": host, "username": username, "token": token}
        print("Validating credentials...")
        try:
            client, me = _validate(creds)
        except JiraError as e:
            print(f"  Could not authenticate ({e}). Let's try again.\n")
            continue
        print(f"  Success - authenticated as {me.get('displayName', username)} on {host}.\n")
        save = input("Save these credentials locally so you're not asked again? [Y/n]: ").strip().lower()
        if save in ("", "y", "yes"):
            profiles = _load_profiles()
            profiles[host] = creds
            _save_profiles(profiles)
            print(f"Saved to {PROFILES_PATH}\n")
        return client


def get_client(host_hint=None):
    """Return an authenticated JiraClient for the given host (or, if host_hint is
    None, the single saved profile if there's exactly one - matches pre-multi-instance
    behavior). Resolves via env -> saved profile -> wizard.
    """
    for source in (_from_env, _from_saved_profile):
        creds = source(host_hint)
        if creds:
            try:
                client, _ = _validate(creds)
                return client
            except JiraError as e:
                if e.status in (401, 403):
                    print(
                        f"Stored credentials for {creds['host']} were rejected (HTTP {e.status}) - "
                        f"your API token has likely expired or been revoked. Let's get a new one.\n"
                    )
                else:
                    print(f"Stored credentials failed ({e}); falling back.\n")
    return _run_wizard(host_hint)
