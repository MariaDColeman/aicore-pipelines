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

customer-specific deployments (one resource group per customer, see TabPFN/CUSTOMERS.md):
  resource-groups                  list resource groups
  create-rg <id> [--customer X]    create a resource group (lowercase letters, digits, hyphens)
  object-stores                    list object store secrets in --rg
  create-object-store --bucket B --region R [--prefix P] [--endpoint E] [--name default]
                                   register an S3 bucket in --rg (keys read from AWS_ACCESS_KEY_ID /
                                   AWS_SECRET_ACCESS_KEY env vars, never from the command line)
  upload <local-file> <remote-path>  upload a file into --rg's "default" object store
  artifacts                        list registered artifacts in --rg
  register-artifact <name> <url> --scenario S [--kind model|dataset]
  onboard-customer <rg> <folder> [--model nemotron|tabpfn] [--inline]
                                   upload the customer's files, register, configure, deploy (default: nemotron)
                                   --inline: no object store needed, profile goes into the configuration
  classify <id> ["text"]           Nemotron customer deployment: classify a text (no text: show health/profile)
  compare "text" RG:ID RG:ID ...   same text to several customers' deployments, side by side
  test-customer <id>               TabPFN customer deployment: score two sample rows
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


def _pairs(items, value_key):
    out = []
    for p in items or []:
        k, _, v = p.partition("=")
        out.append({"key": k, value_key: v})
    return out


def cmd_create_config(ai, a):
    pretty(ai.call("POST", "/v2/lm/configurations", {
        "name": a.name, "scenarioId": a.scenario, "executableId": a.executable,
        "parameterBindings": _pairs(a.param, "value"),
        "inputArtifactBindings": _pairs(a.artifact, "artifactId")}))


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


# --------------------------------------------------------------------------- customer-specific
CUSTOMER_LABEL = "ext.ai.sap.com/customer"


def cmd_resource_groups(ai, a):
    rows = resources(ai.get("/v2/admin/resourceGroups", rg=False))
    for r in rows:
        r["labels"] = ",".join(f"{l['key'].split('/')[-1]}={l['value']}" for l in r.get("labels") or [])
    table(rows, ["resourceGroupId", "status", "labels", "createdAt"])


def create_rg(ai, rg_id, customer=None, wait_minutes=10):
    existing = ai.call("GET", f"/v2/admin/resourceGroups/{rg_id}", rg=False, fatal=False)
    if "_http_error" in existing:
        body = {"resourceGroupId": rg_id}
        if customer:
            body["labels"] = [{"key": CUSTOMER_LABEL, "value": customer}]
        ai.call("POST", "/v2/admin/resourceGroups", body, rg=False)
        print(f"Resource group {rg_id} requested.")
    deadline = time.time() + wait_minutes * 60
    while True:
        st = ai.get(f"/v2/admin/resourceGroups/{rg_id}", rg=False).get("status")
        if st == "PROVISIONED":
            print(f"Resource group {rg_id}: PROVISIONED")
            return
        if time.time() > deadline:
            sys.exit(f"Resource group {rg_id} still {st} after {wait_minutes} min; check later with resource-groups")
        print(f"  {rg_id}: {st} ...")
        time.sleep(15)


def cmd_create_rg(ai, a):
    create_rg(ai, a.id, a.customer)


def cmd_object_stores(ai, a):
    table(resources(ai.get("/v2/admin/objectStoreSecrets")), ["name", "metadata"])


def cmd_create_object_store(ai, a):
    key_id, secret = os.environ.get("AWS_ACCESS_KEY_ID"), os.environ.get("AWS_SECRET_ACCESS_KEY")
    if not key_id or not secret:
        sys.exit("Set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY in the environment first (not as arguments).")
    body = {"name": a.name, "type": "S3", "bucket": a.bucket, "region": a.region,
            "endpoint": a.endpoint or f"s3.{a.region}.amazonaws.com", "pathPrefix": a.prefix or "",
            "data": {"AWS_ACCESS_KEY_ID": key_id, "AWS_SECRET_ACCESS_KEY": secret}}
    pretty(ai.call("POST", "/v2/admin/objectStoreSecrets", body))


def upload_file(ai, local, remote):
    """PUT into the resource group's "default" object store via AI Core (max ~100 MB). Returns ai:// URL."""
    with open(local, "rb") as f:
        data = f.read()
    req = urllib.request.Request(
        f"{ai.api_url}/v2/lm/dataset/files/{remote.lstrip('/')}?overwrite=true", data=data, method="PUT",
        headers={"Authorization": f"Bearer {ai.token()}", "AI-Resource-Group": ai.rg,
                 "Content-Type": "application/octet-stream"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            resp = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        sys.exit(f"Upload of {local} failed: HTTP {e.code}\n{e.read().decode('utf-8', 'replace')}\n"
                 "(Needs an object store secret named 'default' in this resource group: object-stores)")
    print(f"  uploaded {local} -> {resp.get('url', remote)}")
    return resp.get("url") or f"ai://default/{remote.lstrip('/')}"


def cmd_upload(ai, a):
    upload_file(ai, a.local, a.remote)


def cmd_artifacts(ai, a):
    table(resources(ai.get("/v2/lm/artifacts")), ["name", "id", "kind", "scenarioId", "url", "createdAt"])


def register_artifact(ai, name, url, scenario, kind="dataset", description=""):
    resp = ai.call("POST", "/v2/lm/artifacts", {"name": name, "kind": kind, "url": url,
                                                 "scenarioId": scenario, "description": description})
    print(f"  artifact {name} -> {resp.get('id')}")
    return resp["id"]


def cmd_register_artifact(ai, a):
    register_artifact(ai, a.name, a.url, a.scenario, a.kind)


MODELS = {  # what onboard-customer deploys for each --model
    "nemotron": {"scenario": "nemotron", "executable": "nemotron-serving-customer", "input": "customerProfile",
                 "files": ["profile.json", "adapter.gguf"], "required": "profile.json"},
    "tabpfn": {"scenario": "tabpfn", "executable": "tabpfn-serving-customer", "input": "customerContext",
               "files": ["context.csv", "meta.json"], "required": "context.csv"},
}


def cmd_onboard_customer(ai, a):
    """Resource group -> upload customer files -> artifact -> configuration -> deployment, for one customer."""
    rg, folder, m = a.rg_id, a.folder, MODELS[a.model]
    if not os.path.isfile(os.path.join(folder, m["required"])):
        sys.exit(f"{folder} has no {m['required']}")
    create_rg(ai, rg, a.customer or rg)
    ai.rg = rg  # everything below happens inside the customer's resource group
    stamp = time.strftime("%Y%m%d-%H%M%S")
    if a.inline:  # no object store: profile goes into the configuration itself
        if a.model != "nemotron":
            sys.exit("--inline only works with --model nemotron")
        with open(os.path.join(folder, "profile.json"), "rb") as f:
            profile = json.dumps(json.load(f), separators=(",", ":")).encode()
        cfg = ai.call("POST", "/v2/lm/configurations", {
            "name": f"{rg}-nemotron-inline-{stamp}", "scenarioId": "nemotron",
            "executableId": "nemotron-serving-customer-inline",
            "parameterBindings": [{"key": "resourcePlan", "value": a.plan},
                                  {"key": "profileBase64", "value": base64.b64encode(profile).decode()}],
            "inputArtifactBindings": []})
        print(f"  configuration -> {cfg['id']}")
        dep = ai.call("POST", "/v2/lm/deployments", {"configurationId": cfg["id"]})
        print(f"  deployment -> {dep['id']}\n\nWatch it: python3 tools/aicore.py --rg {rg} status {dep['id']}\n"
              f"Then:     python3 tools/aicore.py --rg {rg} classify {dep['id']} \"some supplier note\"")
        return
    stores = [s["name"] for s in resources(ai.get("/v2/admin/objectStoreSecrets"))]
    if "default" not in stores:
        sys.exit(f"Resource group {rg} has no object store named 'default'. Create it first:\n"
                 f"  python3 tools/aicore.py --rg {rg} create-object-store --bucket <bucket> --region us-gov-west-1 "
                 f"--prefix customers/{rg}\nor skip the object store with --inline (Nemotron only, no LoRA adapter)")
    remote = f"{a.model}-customer/{stamp}"
    for f in m["files"]:
        if os.path.isfile(os.path.join(folder, f)):
            upload_file(ai, os.path.join(folder, f), f"{remote}/{f}")
    art = register_artifact(ai, f"{rg}-{a.model}-{stamp}", f"ai://default/{remote}", m["scenario"],
                            "model" if a.model == "nemotron" else "dataset",
                            f"{a.model} customer files for {rg}, uploaded {stamp}")
    cfg = ai.call("POST", "/v2/lm/configurations", {
        "name": f"{rg}-{a.model}-{stamp}", "scenarioId": m["scenario"], "executableId": m["executable"],
        "parameterBindings": [{"key": "resourcePlan", "value": a.plan}],
        "inputArtifactBindings": [{"key": m["input"], "artifactId": art}]})
    print(f"  configuration -> {cfg['id']}")
    dep = ai.call("POST", "/v2/lm/deployments", {"configurationId": cfg["id"]})
    test = "classify" if a.model == "nemotron" else "test-customer"
    print(f"  deployment -> {dep['id']}\n\nWatch it: python3 tools/aicore.py --rg {rg} status {dep['id']}\n"
          f"Then:     python3 tools/aicore.py --rg {rg} {test} {dep['id']}" + (' "some supplier note"' if test == "classify" else ""))


def cmd_classify(ai, a):
    base = deployment_url(ai, a.id)
    if not a.text:
        pretty(ai.call("GET", "/v1/health", base=base))
        return
    pretty(ai.call("POST", "/v1/classify", {"text": a.text}, base=base, timeout=600))


def cmd_compare(ai, a):
    """Send the same text to several customers' deployments: --rg is ignored, each target is RG:DEPLOYMENT_ID."""
    for target in a.targets:
        rg, _, dep = target.partition(":")
        ai.rg = rg
        t = time.time()
        r = ai.call("POST", "/v1/classify", {"text": a.text}, base=deployment_url(ai, dep), timeout=600, fatal=False)
        print(f"  {rg:<20} {r.get('label', r)}   ({time.time() - t:.0f}s)")


def cmd_test_customer(ai, a):
    base = deployment_url(ai, a.id)
    pretty(ai.call("GET", "/v1/health", base=base))
    body = {"columns": ["amount", "region", "days_late"],
            "X": [[7200, "US", 2], [300, "EU", 40]]}
    print("Rows: [7200, US, 2 days late]  and  [300, EU, 40 days late]")
    pretty(ai.call("POST", "/v1/predict", body, base=base))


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
    s.add_argument("-a", "--artifact", action="append", metavar="INPUT=ARTIFACT_ID")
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
    sub.add_parser("resource-groups").set_defaults(f=cmd_resource_groups)
    s = sub.add_parser("create-rg"); s.add_argument("id"); s.add_argument("--customer")
    s.set_defaults(f=cmd_create_rg)
    sub.add_parser("object-stores").set_defaults(f=cmd_object_stores)
    s = sub.add_parser("create-object-store"); s.add_argument("--name", default="default")
    s.add_argument("--bucket", required=True); s.add_argument("--region", required=True)
    s.add_argument("--prefix"); s.add_argument("--endpoint"); s.set_defaults(f=cmd_create_object_store)
    s = sub.add_parser("upload"); s.add_argument("local"); s.add_argument("remote"); s.set_defaults(f=cmd_upload)
    sub.add_parser("artifacts").set_defaults(f=cmd_artifacts)
    s = sub.add_parser("register-artifact"); s.add_argument("name"); s.add_argument("url")
    s.add_argument("--scenario", required=True); s.add_argument("--kind", default="dataset")
    s.set_defaults(f=cmd_register_artifact)
    s = sub.add_parser("onboard-customer"); s.add_argument("rg_id"); s.add_argument("folder")
    s.add_argument("--model", choices=sorted(MODELS), default="nemotron")
    s.add_argument("--customer"); s.add_argument("--plan", default="starter")
    s.add_argument("--inline", action="store_true", help="Nemotron: put the profile in the configuration (no bucket)")
    s.set_defaults(f=cmd_onboard_customer)
    s = sub.add_parser("classify"); s.add_argument("id"); s.add_argument("text", nargs="?")
    s.set_defaults(f=cmd_classify)
    s = sub.add_parser("compare"); s.add_argument("text"); s.add_argument("targets", nargs="+", metavar="RG:DEPLOYMENT_ID")
    s.set_defaults(f=cmd_compare)
    s = sub.add_parser("test-customer"); s.add_argument("id"); s.set_defaults(f=cmd_test_customer)
    s = sub.add_parser("raw"); s.add_argument("method"); s.add_argument("path"); s.add_argument("json", nargs="?")
    s.set_defaults(f=cmd_raw)

    a = p.parse_args()
    if not a.key:
        sys.exit("Give the service key file with --key aicore-key.json (or set AICORE_KEY).")
    a.f(AICore(a.key, a.rg), a)


if __name__ == "__main__":
    main()
