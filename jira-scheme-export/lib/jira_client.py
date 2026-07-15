"""Minimal Jira Cloud REST API v3 client (Basic Auth, stdlib only)."""
import base64
import json
import urllib.error
import urllib.parse
import urllib.request


class JiraError(RuntimeError):
    def __init__(self, status, url, body):
        super().__init__(f"HTTP {status} for {url}: {body[:300]}")
        self.status = status
        self.url = url
        self.body = body


class JiraClient:
    def __init__(self, host, username, token):
        self.host = host.rstrip("/")
        creds = base64.b64encode(f"{username}:{token}".encode()).decode()
        self._headers = {
            "Authorization": f"Basic {creds}",
            "Accept": "application/json",
        }

    def get(self, path, params=None):
        url = f"{self.host}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params, doseq=True)
        req = urllib.request.Request(url, headers=self._headers)
        try:
            with urllib.request.urlopen(req) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            raise JiraError(e.code, url, e.read().decode(errors="replace")) from None

    def get_all_pages(self, path, params=None, values_key="values"):
        """Paginate a startAt/maxResults endpoint, returning the combined values list."""
        start_at = 0
        max_results = 50
        results = []
        while True:
            page_params = dict(params or {})
            page_params["startAt"] = start_at
            page_params["maxResults"] = max_results
            data = self.get(path, page_params)
            values = data.get(values_key, [])
            results.extend(values)
            total = data.get("total")
            is_last = data.get("isLast")
            if is_last is True:
                break
            if not values:
                break
            if total is not None and start_at + len(values) >= total:
                break
            start_at += len(values)
        return results
