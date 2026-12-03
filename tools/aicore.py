#!/usr/bin/env python3
"""Command-line replacement for SAP AI Launchpad (talks to the SAP AI Core REST API).

Python 3.8+, standard library only. Reads credentials from the AI Core service key JSON;
nothing is stored or sent anywhere except your AI Core tenant.

  python3 aicore.py --key aicore-key.json <command> [options]
  (or set AICORE_KEY=/path/to/aicore-key.json once)

Commands
  overview                         repos, applications, configurations, deployments at a glance
  repos                            Git repositories connected to AI Core
  apps                             applications + sync status
  app-status <app>                 sync details of one application (per template)
  sync <app>                       ask AI Core to re-read the Git repo now
  create-app <name> <path>         connect a folder of the repo (e.g. create-app nemotron-app Nemotron)
  scenarios                        scenarios + executables (templates AI Core knows)
  configs                          configurations
  create-config <name> <scenario> <executable> [-p key=value ...]
  deployments                      deployments + status
  deploy <config-name-or-id>       start a deployment from a configuration
  status <deployment-id>           full status details of a deployment
  logs <deployment-id>             container logs of a deployment
  stop <deployment-id>             stop a deployment
  delete <deployment-id>           delete a (stopped) deployment
  test-tabpfn <deployment-id>      send the sample TabPFN request
  chat <deployment-id> "question"  ask a Nemotron deployment
  quota                            deployment/application/... quotas and current usage
  probe-plans [plans...]           test which resource plans actually get a machine (tiny TabPFN deployments)
  raw GET|POST|PATCH|DELETE <path> [json]   any other API call, e.g. raw GET /v2/lm/scenarios
"""
import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

REPO_URL = "https://github.com/mariadcoleman/aicore-pipelines"  # lowercase: must match the registered repo exactly


# --------------------------------------------------------------------------- connection
class AICore:
    def __init__(self, key_path, resource_group):
        with open(key_path, encoding="utf-8") as f:
            key = json.load(f)
        key = key.get("credentials", key)
        self.client_id = key["clientid"]
        self.client_secret = key["clientsecret"]
        self.auth_url = key["url"].rstrip("/")
        self.api_url = key["serviceurls"]["AI_API_URL"].rstrip("/")
        self.rg = resource_group
        self._token = None

    def token(self):
        if not self._token:
            basic = base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()
            req = urllib.request.Request(
                f"{self.auth_url}/oauth/token",
                data=b"grant_type=client_credentials",
                headers={"Authorization": f"Basic {basic}",
                         "Content-Type": "application/x-www-form-urlencoded"},
                method="POST")
            with urllib.request.urlopen(req, timeout=60) as r:
                self._token = json.load(r)["access_token"]
        return self._token

    def call(self, method, path, body=None, base=None, rg=True, timeout=120, fatal=True):
        url = (base or self.api_url) + path
        headers = {"Authorization": f"Bearer {self.token()}", "Accept": "application/json"}
        if rg:
            headers["AI-Resource-Group"] = self.rg
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                text = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", "replace")
            if not fatal:
                return {"_http_error": e.code, "_body": text}
            sys.exit(f"HTTP {e.code} from {method} {path}\n{text}")
        return json.loads(text) if text.strip() else {}

    def get(self, path, **kw):
        return self.call("GET", path, **kw)


# --------------------------------------------------------------------------- helpers
def table(rows, cols):
    if not rows:
        print("  (none)")
        return
    widths = [max(len(c), *(len(str(r.get(c, "") or "")) for r in rows)) for c in cols]
    print("  " + "  ".join(c.upper().ljust(w) for c, w in zip(cols, widths)))
    for r in rows:
        print("  " + "  ".join(str(r.get(c, "") or "").ljust(w) for c, w in zip(cols, widths)))


def resources(resp):
    return resp.get("resources", []) if isinstance(resp, dict) else []


def pretty(obj):
    print(json.dumps(obj, indent=2))


def find_config_id(ai, name_or_id):
    for c in resources(ai.get("/v2/lm/configurations")):
        if name_or_id in (c.get("id"), c.get("name")):
            return c["id"]
    sys.exit(f"No configuration named or with id '{name_or_id}'. Run: configs")


def deployment_url(ai, dep_id):
    d = ai.get(f"/v2/lm/deployments/{dep_id}")
    url = d.get("deploymentUrl")
    if not url:
        sys.exit(f"Deployment {dep_id} has no URL yet (status {d.get('status')}). Run: status {dep_id}")
    return url


# --------------------------------------------------------------------------- commands
def cmd_repos(ai, a):
    table(resources(ai.get("/v2/admin/repositories")), ["name", "url", "status"])


def cmd_apps(ai, a):
    apps = resources(ai.get("/v2/admin/applications"))
    for app in apps:
        st = ai.get(f"/v2/admin/applications/{urllib.parse.quote(app['applicationName'])}/status")
        app["sync"] = st.get("syncStatus")
        app["health"] = st.get("healthStatus")
    table(apps, ["applicationName", "path", "revision", "sync", "health"])


def cmd_app_status(ai, a):
    pretty(ai.get(f"/v2/admin/applications/{urllib.parse.quote(a.app)}/status"))


def cmd_sync(ai, a):
    pretty(ai.call("POST", f"/v2/admin/applications/{urllib.parse.quote(a.app)}/refresh"))
    print("Sync requested. Check in ~1 min with: app-status", a.app)


def cmd_create_app(ai, a):
    pretty(ai.call("POST", "/v2/admin/applications", {
        "applicationName": a.name, "repositoryUrl": a.repo_url, "path": a.path, "revision": "HEAD"}))


def cmd_scenarios(ai, a):
    for s in resources(ai.get("/v2/lm/scenarios")):
        print(f"- {s['id']}  ({s.get('name', '')})")
        for e in resources(ai.get(f"/v2/lm/scenarios/{s['id']}/executables")):
            params = ", ".join(f"{p['name']}={p.get('default', '')}" for p in e.get("parameters", []) or [])
            print(f"    executable {e['id']}  version {e.get('versionId', '')}"
                  + (f"  params: {params}" if params else ""))


def cmd_configs(ai, a):
    rows = resources(ai.get("/v2/lm/configurations"))
    for r in rows:
        r["params"] = ", ".join(f"{p['key']}={p['value']}" for p in r.get("parameterBindings", []) or [])
    table(rows, ["name", "id", "scenarioId", "executableId", "params", "createdAt"])


def cmd_create_config(ai, a):
    bindings = []
    for p in a.param or []:
        k, _, v = p.partition("=")
        bindings.append({"key": k, "value": v})
    pretty(ai.call("POST", "/v2/lm/configurations", {
        "name": a.name, "scenarioId": a.scenario, "executableId": a.executable,
        "parameterBindings": bindings, "inputArtifactBindings": []}))


def cmd_deployments(ai, a):
    rows = resources(ai.get("/v2/lm/deployments"))
    table(rows, ["id", "configurationName", "status", "targetStatus", "createdAt", "deploymentUrl"])


def cmd_deploy(ai, a):
    pretty(ai.call("POST", "/v2/lm/deployments", {"configurationId": find_config_id(ai, a.config)}))
    print("Check progress with: deployments   (then: status <id> / logs <id>)")


def cmd_status(ai, a):
    d = ai.get(f"/v2/lm/deployments/{a.id}")
    if "statusDetails" not in d:
        d.update(ai.get(f"/v2/lm/deployments/{a.id}?$select=statusDetails") or {})
    pretty(d)


def cmd_logs(ai, a):
    resp = ai.get(f"/v2/lm/deployments/{a.id}/logs?$top={a.top}")
    lines = (resp.get("data") or {}).get("result") or []
    if not lines:
        print("(no log lines: the container has not started, or wrote nothing)")
        return
    for line in lines:
        print(line.get("timestamp", ""), line.get("msg", ""))


def cmd_stop(ai, a):
    pretty(ai.call("PATCH", f"/v2/lm/deployments/{a.id}", {"targetStatus": "STOPPED"}))


def cmd_delete(ai, a):
    pretty(ai.call("DELETE", f"/v2/lm/deployments/{a.id}"))


def cmd_test_tabpfn(ai, a):
    body = {"task": "classification", "columns": ["amount", "region", "days_late"],
            "train": {"X": [[100, "EU", 0], [5000, "US", 30], [120, "EU", 2], [7000, "US", 45],
                            [90, "APJ", 1], [6500, "APJ", 60]],
                      "y": ["ok", "risk", "ok", "risk", "ok", "risk"]},
            "X": [[110, "EU", 1], [7200, "US", 40]]}
    pretty(ai.call("POST", "/v1/predict", body, base=deployment_url(ai, a.id)))


def cmd_chat(ai, a):
    body = {"model": "nemotron-bolt", "messages": [{"role": "user", "content": a.question}],
            "max_tokens": 512, "temperature": 1.0, "top_p": 0.95,
            "chat_template_kwargs": {"enable_thinking": a.think}}
    resp = ai.call("POST", "/v1/chat/completions", body, base=deployment_url(ai, a.id), timeout=600)
    msg = resp["choices"][0]["message"]
    if msg.get("reasoning_content"):
        print("[reasoning]\n" + msg["reasoning_content"] + "\n[answer]")
    print(msg.get("content"))


QUOTA_KINDS = ["deployments", "executables", "applications", "repositories", "resourceGroups",
               "dockerRegistrySecrets"]


def cmd_quota(ai, a):
    for kind in QUOTA_KINDS:
        resp = ai.call("GET", f"/v2/admin/resourceQuota/{kind}", rg=(kind != "resourceGroups"), fatal=False)
        print(f"== {kind}")
        if "_http_error" in resp:
            print(f"  (HTTP {resp['_http_error']}: {resp['_body'][:200]})")
        else:
            pretty(resp)


DEFAULT_PROBE_PLANS = ["starter", "basic", "basic.8x", "infer.s", "infer.m", "infer.l"]


def _wait_status(ai, dep_id, wanted, timeout_s):
    end = time.time() + timeout_s
    status = None
    while time.time() < end:
        status = ai.get(f"/v2/lm/deployments/{dep_id}").get("status")
        if status in wanted:
            return status
        time.sleep(20)
    return status


def _remove_deployment(ai, dep_id):
    ai.call("PATCH", f"/v2/lm/deployments/{dep_id}", {"targetStatus": "STOPPED"}, fatal=False)
    _wait_status(ai, dep_id, {"STOPPED", "DEAD"}, 300)
    ai.call("DELETE", f"/v2/lm/deployments/{dep_id}", fatal=False)


def cmd_probe_plans(ai, a):
    plans = a.plans or DEFAULT_PROBE_PLANS
    existing = {c["name"]: c["id"] for c in resources(ai.get("/v2/lm/configurations"))}
    print(f"Probing {len(plans)} plan(s), one at a time, up to {a.minutes} min each. "
          "Each probe deploys the small TabPFN image, then stops and deletes it.\n")
    results = []
    for plan in plans:
        name = f"probe-{plan.replace('.', '-')}"
        cfg = existing.get(name)
        if not cfg:
            resp = ai.call("POST", "/v2/lm/configurations", {
                "name": name, "scenarioId": "tabpfn", "executableId": "tabpfn-serving-flex",
                "parameterBindings": [{"key": "resourcePlan", "value": plan}],
                "inputArtifactBindings": []}, fatal=False)
            if "_http_error" in resp:
                results.append((plan, f"config rejected: HTTP {resp['_http_error']} {resp['_body'][:150]}"))
                print(f"{plan:10} config rejected: {resp['_body'][:150]}")
                continue
            cfg = resp["id"]
        resp = ai.call("POST", "/v2/lm/deployments", {"configurationId": cfg}, fatal=False)
        if "_http_error" in resp:
            results.append((plan, f"deployment rejected: HTTP {resp['_http_error']} {resp['_body'][:150]}"))
            print(f"{plan:10} deployment rejected: {resp['_body'][:150]}")
            continue
        dep = resp["id"]
        print(f"{plan:10} deployment {dep} created, waiting...", flush=True)
        status = _wait_status(ai, dep, {"RUNNING", "DEAD"}, a.minutes * 60)
        verdict = {"RUNNING": "AVAILABLE (got a machine and started)",
                   "DEAD": "FAILED (see status/logs; may be plan not permitted)"}.get(
            status, f"NOT SCHEDULED within {a.minutes} min (status {status}): likely no capacity/entitlement")
        results.append((plan, verdict))
        print(f"{plan:10} {verdict}", flush=True)
        if a.keep and status == "RUNNING":
            print(f"           kept running: {dep}")
        else:
            _remove_deployment(ai, dep)
    print("\nSummary:")
    for plan, verdict in results:
        print(f"  {plan:10} {verdict}")


def cmd_raw(ai, a):
    body = json.loads(a.json) if a.json else None
    pretty(ai.call(a.method.upper(), a.path, body))


def cmd_overview(ai, a):
    print("Git repositories:"); cmd_repos(ai, a)
    print("\nApplications:"); cmd_apps(ai, a)
    print("\nConfigurations:"); cmd_configs(ai, a)
    print("\nDeployments:"); cmd_deployments(ai, a)


# --------------------------------------------------------------------------- CLI
def main():
    p = argparse.ArgumentParser(description="SAP AI Core from the command line (AI Launchpad replacement).")
    p.add_argument("--key", default=os.environ.get("AICORE_KEY"),
                   help="service key JSON file (or set AICORE_KEY)")
    p.add_argument("--rg", default=os.environ.get("AICORE_RESOURCE_GROUP", "default"),
                   help="resource group (default: default)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("overview").set_defaults(f=cmd_overview)
    sub.add_parser("repos").set_defaults(f=cmd_repos)
    sub.add_parser("apps").set_defaults(f=cmd_apps)
    s = sub.add_parser("app-status"); s.add_argument("app"); s.set_defaults(f=cmd_app_status)
    s = sub.add_parser("sync"); s.add_argument("app"); s.set_defaults(f=cmd_sync)
    s = sub.add_parser("create-app"); s.add_argument("name"); s.add_argument("path")
    s.add_argument("--repo-url", default=REPO_URL); s.set_defaults(f=cmd_create_app)
    sub.add_parser("scenarios").set_defaults(f=cmd_scenarios)
    sub.add_parser("configs").set_defaults(f=cmd_configs)
    s = sub.add_parser("create-config"); s.add_argument("name"); s.add_argument("scenario")
    s.add_argument("executable"); s.add_argument("-p", "--param", action="append", metavar="KEY=VALUE")
    s.set_defaults(f=cmd_create_config)
    sub.add_parser("deployments").set_defaults(f=cmd_deployments)
    s = sub.add_parser("deploy"); s.add_argument("config"); s.set_defaults(f=cmd_deploy)
    for name, fn in [("status", cmd_status), ("stop", cmd_stop), ("delete", cmd_delete),
                     ("test-tabpfn", cmd_test_tabpfn)]:
        s = sub.add_parser(name); s.add_argument("id"); s.set_defaults(f=fn)
    s = sub.add_parser("logs"); s.add_argument("id"); s.add_argument("--top", type=int, default=500)
    s.set_defaults(f=cmd_logs)
    s = sub.add_parser("chat"); s.add_argument("id"); s.add_argument("question")
    s.add_argument("--think", action="store_true"); s.set_defaults(f=cmd_chat)
    sub.add_parser("quota").set_defaults(f=cmd_quota)
    s = sub.add_parser("probe-plans"); s.add_argument("plans", nargs="*")
    s.add_argument("--minutes", type=float, default=12, help="how long to wait per plan (default 12)")
    s.add_argument("--keep", action="store_true", help="leave successful probe deployments running")
    s.set_defaults(f=cmd_probe_plans)
    s = sub.add_parser("raw"); s.add_argument("method"); s.add_argument("path"); s.add_argument("json", nargs="?")
    s.set_defaults(f=cmd_raw)

    a = p.parse_args()
    if not a.key:
        sys.exit("Give the service key file with --key aicore-key.json (or set AICORE_KEY).")
    a.f(AICore(a.key, a.rg), a)


if __name__ == "__main__":
    main()
